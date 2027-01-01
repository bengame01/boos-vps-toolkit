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
printf 'YES\n' | module_confirm;pass 'YES accepted'
for answer in NO INSTALL yes ' YES' 'YES ' '';do
 if printf '%s\n' "$answer" | module_confirm >/dev/null;then exit 1;fi
 pass "non-YES input cancels: [$answer]"
done
if module_confirm </dev/null >/dev/null;then exit 1;fi;pass 'EOF cancels'
echo "MODULE TOTAL $n"
