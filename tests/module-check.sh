#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
source lib/module-install.sh
d=$(mktemp -d);trap 'rm -rf "$d"' EXIT
n=0;pass(){ n=$((n+1));echo "PASS $n $*"; }
mkdir -p "$d/etc/systemd/system" "$d/usr/local/bin" "$d/etc" "$d/opt"
if module_markers "$d" socat; then exit 1; fi;pass 'fresh socat'
if module_markers "$d" ddns; then exit 1; fi;pass 'fresh ddns'
touch "$d/usr/local/bin/boos";module_markers "$d" socat;pass 'existing boos'
rm "$d/usr/local/bin/boos";touch "$d/etc/systemd/system/bens-socat-123.service";module_markers "$d" socat;pass 'old unit'
mkdir "$d/etc/bens-hkt-ddns";module_markers "$d" ddns;pass 'old DDNS'
rmdir "$d/etc/bens-hkt-ddns";ln -s /missing "$d/usr/local/bin/boos-ddns";module_markers "$d" ddns;pass 'broken link'
# Do not execute actual installation: noninteractive gate blocks prior to network.
if module_install socat </dev/null; then exit 1; fi;pass 'noninteractive Socat installation blocked'
if module_install ddns "$d" </dev/null;then exit 1;fi;pass 'noninteractive DDNS install blocked'
# Test actual DDNS phase ordering with a fake upstream installer.
mkdir -p "$d/vendor/ddns"
cat > "$d/vendor/ddns/install.sh" <<'MOCK'
printf '%s\n' "$1" >> "$DDNS_TEST_LOG"
if [[ $1 == --dry-run && $DDNS_FAIL == 1 ]]; then exit 19; fi
MOCK
export DDNS_TEST_LOG="$d/phases" DDNS_FAIL=0
module_ddns_install "$d" </dev/null
[[ $(cat "$DDNS_TEST_LOG") == $'--dry-run\n--install' ]];pass 'DDNS preflight precedes install without input'
: > "$DDNS_TEST_LOG"; DDNS_FAIL=1
rc=0; module_ddns_install "$d" </dev/null || rc=$?
[[ $rc == 19 && $(cat "$DDNS_TEST_LOG") == --dry-run ]];pass 'failed DDNS preflight never installs'
# Check bundled installer integrity and phase ordering; no real install.
(
 source lib/bridge.sh
 bundle=$PWD
 phases=()
 bash(){ phases+=("$*"); [[ ${FAIL_PHASE:-} != "${2:-}" ]]; }
 module_socat_install "$bundle"
 [[ ${#phases[@]} == 4 && "${phases[1]}" == *--verify-archive && "${phases[2]}" == *--dry-run && "${phases[3]}" == *--install ]]
 phases=();FAIL_PHASE=--verify-archive
 if module_socat_install "$bundle"; then exit 1; fi
 [[ ${#phases[@]} == 2 ]]
 phases=();FAIL_PHASE=
 mkdir -p "$d/vendor/socat"; printf tampered > "$d/vendor/socat/install-dual.sh"
 if module_socat_install "$d"; then exit 1; fi
 [[ ${#phases[@]} == 0 ]]
);pass 'bundled Socat integrity and archive preflight before install'
(
 bundle=$PWD
 upgrades=0
 module_socat_locked_install(){ upgrades=$((upgrades+1)); }
 module_socat_version(){ echo "$CURRENT"; }
 CURRENT=1.2.1; module_socat_update "$bundle"; [[ $upgrades == 1 ]]
 CURRENT=1.2.3; module_socat_update "$bundle"; [[ $upgrades == 1 ]]
 CURRENT=1.3.0; module_socat_update "$bundle"; [[ $upgrades == 1 ]]
 CURRENT=unknown; if module_socat_update "$bundle";then exit 1;fi; [[ $upgrades == 1 ]]
);pass 'only older numeric Socat versions trigger bundled update'
# A verified Toolkit shim must not trip the upstream Socat PATH guard.
mkdir -p "$d/usr/local/sbin"
shim="$d/usr/local/sbin/boos"
printf '%s\n' '#!/bin/bash' 'exec /usr/local/bin/boos-toolkit "$@"' > "$shim"
chmod +x "$shim"
(
 source lib/bridge.sh
 bridge_path_secure(){ [[ -x "$1" ]]; } # fixture lives under unprivileged /tmp
 PATH="$d/usr/local/sbin:$d/usr/local/bin:$PATH"
 original=$PATH
 module_socat_path "$shim"
 [[ $PATH == "$d/usr/local/bin:"* && $PATH != *"$d/usr/local/sbin"* ]]
 # Unknown same-name commands are never concealed.
 echo custom > "$shim"; PATH=$original
 module_socat_path "$shim"
 [[ $PATH == "$original" ]]
);pass 'Socat child PATH hides only verified Toolkit shim'
# Test explicit selection routing with mock executors only, no actual installs.
events=(); installed=0; markers=0; fail=0
bridge_plan(){ [[ $installed == 1 ]] && { BRIDGE_CMD=(mock "$3");return 0; };return 3; }
bridge_exec(){ events+=("open:$2"); }
bridge_dispatch(){ events+=("open:$3"); }
module_markers(){ [[ $markers == 1 ]]; }
module_install(){ events+=("install:$1"); return "$fail"; }
module_open "$d" socat </dev/null
[[ "${events[*]}" == 'install:socat open:socat' ]];pass 'fresh Socat selection installs and opens without input'
events=();module_open "$d" ddns </dev/null
[[ "${events[*]}" == 'install:ddns open:ddns' ]];pass 'fresh DDNS selection requests install and opens without input'
events=();installed=1;module_open "$d" socat </dev/null
[[ "${events[*]}" == 'open:socat' ]];pass 'existing tools open with no reinstallation'
events=();installed=0;markers=1
if module_open "$d" socat </dev/null;then exit 1;fi
[[ ${#events[@]} == 0 ]];pass 'old configuration blocks auto install'
if module_open "$d" ddns </dev/null;then exit 1;fi
[[ ${#events[@]} == 0 ]];pass 'old DDNS markers block install'
markers=0
if module_open "$d" ddns status </dev/null;then exit 1;fi
[[ ${#events[@]} == 0 ]];pass 'DDNS status never triggers install'
if module_open "$d" socat --list </dev/null;then exit 1;fi
[[ ${#events[@]} == 0 ]];pass 'list does not trigger install'
if module_open "$d" unknown </dev/null;then exit 1;fi
[[ ${#events[@]} == 0 ]];pass 'unknown module blocked'
fail=17;rc=0;module_open "$d" socat </dev/null || rc=$?
[[ $rc == 17 && "${events[*]}" == 'install:socat' ]];pass 'failed installer does not open tool'
echo "MODULE TOTAL $n"
