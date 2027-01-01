#!/bin/bash
set -euo pipefail
local_copy=$(cd -- "$1" && pwd -P)
pkg=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
cd "$local_copy"
export PYTHONDONTWRITEBYTECODE=1
n=0
pass(){ n=$((n+1)); echo "PASS NET-03 integration $n: $*"; }
bash -n toolkit-menu; pass "menu syntax"
out=$(bash toolkit-menu); grep -q 'net 四大電訊商' <<< "$out"; if grep -q '^17 ' <<< "$out"; then exit 1; fi; pass "named entry; no conflicting number 17"
out=$(bash toolkit-menu net); grep -q 'v1.0.0-dev.3' <<< "$out"; pass "named menu dispatch"
[[ $(bash toolkit-menu net --version) == 1.0.0-dev.3 ]]; pass "net alias"
[[ $(bash toolkit-menu network-optimizer --version) == 1.0.0-dev.3 ]]; pass "full alias"
out=$(bash toolkit-menu net session "$pkg/examples/CMCC.json"); grep -q '"network_packets_sent": 0' <<< "$out"; pass "dry run sends zero packets"
if bash toolkit-menu net session "$pkg/examples/CMCC.json" --execute >/dev/null 2>&1; then exit 1; fi; pass "execution requires authorization"
out=$(bash toolkit-menu network-assessment); grep -q 'UNIVERSAL' <<< "$out"; pass "legacy assessment preserved"
if bash toolkit-menu socat --install >/dev/null 2>&1; then exit 1; fi; pass "other argument guard unchanged"
python3 -B -c 'import updater; updater.verify(updater.BASE)'; pass "updater verification accepts local overlay"
# Standalone checkout does not invoke automatic downloads; explicit no-auto-update.
bash boos --no-auto-update net --version | grep -q '1.0.0-dev.3'; pass "boos launcher no-update route"
out=$(bash toolkit-menu net rollback-test); grep -q '"os_writes": 0' <<< "$out"; pass "NET-03 rollback simulation dispatch"
# Integrity rejection in temporary duplicate; original local copy untouched.
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
cp -a "$local_copy/." "$tmp/"
printf '\n# tamper fixture\n' >> "$tmp/vendor/network-optimizer-net03/net03.py"
if bash "$tmp/toolkit-menu" net --version > /dev/null 2>&1; then exit 1; fi; pass "tampered module blocked"
echo "NET-03 INTEGRATION TOTAL $n"
