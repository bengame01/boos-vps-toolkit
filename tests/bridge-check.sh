#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
bundle=$PWD
source lib/bridge.sh
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
mkdir -p "$root"/usr/local/{bin,sbin} "$root"/etc/{bens-socat-dual,boos-ddns-manager} "$root"/etc/systemd/system
cp lib/socat-launcher.reference "$root/usr/local/bin/boos"
cp lib/ddns-launcher.reference "$root/usr/local/bin/boos-ddns"
printf '#!/bin/bash\nexit 9\n' > "$root/usr/local/sbin/socat-manager-dual"
chmod 755 "$root"/usr/local/bin/* "$root"/usr/local/sbin/*
printf 'fixture-index' > "$root/etc/bens-socat-dual/relay-ids.v1"
printf 'fixture-config-not-a-token' > "$root/etc/boos-ddns-manager/config.json"
printf 'fixture-timer' > "$root/etc/systemd/system/boos-ddns-manager.timer"
mkdir -p "$root/opt/boos-ddns-manager"
cp vendor/ddns/{ddns.py,upgrade.py,boos-ddns.sh,VERSION} "$root/opt/boos-ddns-manager/"
n=0; pass(){ n=$((n+1)); echo "BRIDGE PASS $n $*"; }
hash_tree(){ (cd "$root"; find . -type f -print0 | sort -z | xargs -0 sha256sum); }
before=$(hash_tree)
# Actual security check cannot accept temp tree (unprivileged, /tmp writable).
if bridge_path_secure "$root/usr/local/bin/boos"; then echo 'unexpected trust of temp directory'; exit 1; fi
pass 'real security gate blocks temporary tree'
# Explicit test-only replacement for privilege and executor checks. No actual
# installed command, DNS request, SSH or service restart is executed.
bridge_path_secure(){ [[ -f $1 && -x $1 && ! -L $1 ]]; }
bridge_readable_secure(){ [[ -f $1 && -r $1 && ! -L $1 ]]; }
bridge_exec(){ ACTUAL=("$@"); return "${MOCK_RC:-0}"; }
bridge_dispatch "$root" "$bundle" socat
[[ ${#ACTUAL[@]} == 2 && ${ACTUAL[0]} == "$root/usr/local/bin/boos" && ${ACTUAL[1]} == socat ]]
pass 'Socat invokes exact original path, no upgrade suppression'
bridge_dispatch "$root" "$bundle" socat --no-auto-update
[[ ${ACTUAL[2]} == --no-auto-update ]]; pass 'explicit Socat skip forwarded'
bridge_dispatch "$root" "$bundle" socat --list
[[ ${ACTUAL[2]} == --list ]]; pass 'Socat list forwarded'
bridge_dispatch "$root" "$bundle" ddns
[[ ${#ACTUAL[@]} == 1 && ${ACTUAL[0]} == "$root/usr/local/bin/boos-ddns" ]]; pass 'DDNS original path no upgrade suppression'
bridge_dispatch "$root" "$bundle" ddns status
[[ ${ACTUAL[1]} == status ]]; pass 'DDNS status forwarded'
for account in ubuntu admin; do
  bridge_dispatch "$root" "$bundle" ssh "$account"
  [[ ${ACTUAL[0]} == /bin/bash && ${ACTUAL[1]} == "$bundle/vendor/ssh/install.sh" && ${ACTUAL[2]} == "$account" ]]
  pass "SSH pinned installer route $account (mock executor)"
done
for bad in root 'ubuntu; touch BAD' ''; do
  if bridge_dispatch "$root" "$bundle" ssh "$bad" 2>/dev/null; then exit 1; fi
  pass 'SSH invalid account blocked'
done
if bridge_dispatch "$root" "$bundle" ddns update; then exit 1; fi; pass 'DDNS direct mutation blocked'
if bridge_dispatch "$root" "$bundle" socat --install; then exit 1; fi; pass 'unknown Socat flag blocked'
MOCK_RC=17
rc=0; bridge_dispatch "$root" "$bundle" socat || rc=$?
[[ $rc == 17 ]]; unset MOCK_RC; pass 'original exit code retained'
[[ $(hash_tree) == "$before" ]]; pass 'fixture config, IDs, timer and launchers unchanged'
printf '\n# custom\n' >> "$root/usr/local/bin/boos"
if bridge_dispatch "$root" "$bundle" socat 2>/dev/null; then exit 1; fi; pass 'custom Socat launcher blocked'
cp lib/socat-launcher.reference "$root/usr/local/bin/boos"
rm "$root/usr/local/bin/boos-ddns"
ln -s "$bundle/lib/ddns-launcher.reference" "$root/usr/local/bin/boos-ddns"
if bridge_dispatch "$root" "$bundle" ddns 2>/dev/null; then exit 1; fi; pass 'DDNS symlink blocked'
mkdir -p "$root/vendor/ssh"; printf 'modified' > "$root/vendor/ssh/install.sh"
if bridge_dispatch "$root" "$root" ssh admin 2>/dev/null; then exit 1; fi; pass 'SSH modified payload blocked'
if bash toolkit-menu --manage socat </dev/null; then exit 1; fi; pass 'noninteractive actual management blocked'
rm "$root/usr/local/bin/boos-ddns"
cp lib/ddns-launcher.reference "$root/usr/local/bin/boos-ddns";chmod 755 "$root/usr/local/bin/boos-ddns"
printf '\n# changed' >> "$root/opt/boos-ddns-manager/ddns.py"
if bridge_dispatch "$root" "$bundle" ddns 2>/dev/null;then exit 1;fi;pass 'modified DDNS core blocked'
cp vendor/ddns/ddns.py "$root/opt/boos-ddns-manager/ddns.py"
rm "$root/opt/boos-ddns-manager/upgrade.py"
ln -s "$bundle/vendor/ddns/upgrade.py" "$root/opt/boos-ddns-manager/upgrade.py"
if bridge_dispatch "$root" "$bundle" ddns 2>/dev/null;then exit 1;fi;pass 'symlink DDNS upgrader blocked'
echo "BRIDGE TOTAL $n"
