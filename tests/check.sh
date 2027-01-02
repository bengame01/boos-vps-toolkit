#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
n=0
pass(){ n=$((n+1)); printf 'PASS %02d %s\n' "$n" "$1"; }
for f in toolkit-menu install.sh preview.sh tests/check.sh; do bash -n "$f"; pass "syntax $f"; done
[[ "$(bash toolkit-menu --version)" == 1.0.5 ]]; pass 'version'
for i in $(seq 1 19); do bash toolkit-menu "$i" >/dev/null; pass "menu $i read-only entry returns"; done
bash toolkit-menu | grep -q '16 已有 VPS'; pass 'non-interactive menu exits'
if bash toolkit-menu '$(touch BAD)' >/dev/null 2>&1; then exit 1; fi
[[ ! -e BAD ]]; pass 'invalid input rejected'
if bash toolkit-menu socat --install >/dev/null 2>&1; then exit 1; fi; pass 'extra arguments rejected'
if bash install.sh --invalid >/dev/null 2>&1; then exit 1; fi; pass 'invalid installation flag blocked'
if [[ $EUID != 0 ]]; then if bash install.sh --install >/dev/null 2>&1; then exit 1; fi; pass 'non-root install blocked'; fi
out=$(bash install.sh --dry-run); [[ "$out" == *'未安裝任何檔案'* ]]; pass 'explicit dry-run'
if [[ $(uname -m) == x86_64 ]] && grep -q '^ID=debian' /etc/os-release && grep -q '^VERSION_ID="13"' /etc/os-release; then
  [[ "$out" == *'系統：debian 13 | 架構：AMD64'* && "$out" != *'平台符合整合目標'* ]]; pass 'Debian 13 AMD64 recognized without redundant status'
fi
bash --noprofile --norc -ic 'if source ./preview.sh >/dev/null; then exit 1; fi; ! declare -F boos && ! alias boos >/dev/null 2>&1 && [[ -z ${_BOOS_PREVIEW_SCRIPT+x} ]]' </dev/null 2>/dev/null; pass 'retired preview creates no function or alias'
bash --noprofile --norc -ic 'boos(){ echo original; }; if source ./preview.sh >/dev/null; then exit 1; fi; [[ $(boos) == original ]]' </dev/null 2>/dev/null; pass 'existing function not overwritten'
bash --noprofile --norc -ic 'alias boos="echo original"; if source ./preview.sh >/dev/null; then exit 1; fi; alias boos | grep -q original' </dev/null 2>/dev/null; pass 'existing alias not overwritten'
if bash preview.sh >/dev/null;then exit 1;fi;pass "retired executable preview does not open menu"
if bash toolkit-menu --installed ddns install </dev/null >/dev/null 2>&1;then exit 1;fi;pass 'unverified DDNS direct mutation blocked'
if bash toolkit-menu --installed ssh ubuntu </dev/null >/dev/null 2>&1;then exit 1;fi;pass 'unverified SSH direct mutation blocked'
if bash toolkit-menu --installed uninstall unexpected </dev/null >/dev/null 2>&1;then exit 1;fi;pass 'uninstall invalid arguments blocked'
[[ "$(cat CHANNEL)" == main ]];pass 'stable channel'
echo "TOTAL: $n checks passed"
