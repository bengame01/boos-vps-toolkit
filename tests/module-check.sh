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
[[ "${events[*]}" == 'install:ddns open:ddns' ]];pass 'fresh DDNS selection installs and opens without input'
events=();installed=1;module_open "$d" socat </dev/null
[[ "${events[*]}" == 'open:socat' ]];pass 'existing tools open with no reinstallation'
events=();installed=0;markers=1
if module_open "$d" ddns </dev/null;then exit 1;fi
[[ ${#events[@]} == 0 ]];pass 'old configuration blocks auto install'
markers=0
if module_open "$d" socat --list </dev/null;then exit 1;fi
[[ ${#events[@]} == 0 ]];pass 'list does not trigger install'
if module_open "$d" unknown </dev/null;then exit 1;fi
[[ ${#events[@]} == 0 ]];pass 'unknown module blocked'
fail=17;rc=0;module_open "$d" socat </dev/null || rc=$?
[[ $rc == 17 && "${events[*]}" == 'install:socat' ]];pass 'failed installer does not open tool'
echo "MODULE TOTAL $n"
