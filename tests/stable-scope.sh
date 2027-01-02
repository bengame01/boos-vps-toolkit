#!/bin/bash
# Exercise the real menu dispatch in isolation; all executors and reads are mocked.
set -eu
cd "$(dirname "$0")/.."
source <(sed -n '/^manage_action(){/,/^if \[\[ \${1:-} == --installed \]\]; then/{ /^if \[\[ \${1:-} == --installed \]\]; then/d; p; }' toolkit-menu)
BUNDLE=fixture; MANAGE=1; INSTALLED=1; SOCAT=fixture; DDNS=fixture
calls=()
module_open(){ calls+=("open:$2"); }
ssh_root_menu(){ calls+=("open:ssh"); }
uninstall_menu(){ calls+=("open:uninstall"); }
bbr_menu(){ calls+=("open:bbr"); }
network_probe(){ calls+=("NETWORK:probe");return 99; }
service_menu(){ calls+=("MUTATION:service");return 99; }
bridge_dispatch(){ calls+=("MUTATION:bridge");return 99; }
source_info(){ :; };marker(){ echo test; };unit(){ :; };run(){ :; };has(){ return 1; };getent(){ return 1; };platform(){ :; };inventory(){ :; }
action 02
[[ "${calls[*]}" == open:socat ]] || exit 1
echo 'PASS Socat selected'
calls=()
action 01
[[ "${calls[*]}" == open:ssh ]] || exit 1
echo 'PASS SSH menu selected'
calls=()
action 03
[[ "${calls[*]}" == open:ddns ]] || exit 1
echo "PASS DDNS selected"
calls=()
action 04
[[ "${calls[*]}" == open:bbr ]] || exit 1
echo "PASS BBR selected"
calls=()
for i in 05 06 07 08 09 10 11 12 15 16 17 18; do
 action "$i" >/dev/null
 [[ ${#calls[@]} == 0 ]] || exit 1
 echo "PASS $i read-only even in manage mode"
done
source <(sed -n '/^supported_platform(){/,/^host_supported(){/{ /^host_supported(){/d; p; }' toolkit-menu)
supported_platform debian 13 AMD64
supported_platform ubuntu 22.04 ARM64
supported_platform ubuntu 24.04 aarch64
echo 'PASS target platform combinations'
for tuple in 'debian 11 AMD64' 'ubuntu 20.04 ARM64' 'alpine 3.21 AMD64' 'debian 13 riscv64' 'debian unknown AMD64';do
 read -r os ver arch <<<"$tuple"
 if supported_platform "$os" "$ver" "$arch";then exit 1;fi
done
echo 'PASS unsupported systems are blocked'
if manage_action ssh ubuntu >/dev/null;then exit 1;fi
echo 'PASS SSH direct mutation args blocked'
calls=()
action 19
[[ "${calls[*]}" == open:uninstall ]] || exit 1
echo 'PASS uninstall selected'
calls=();MANAGE=0
action 19 >/dev/null
[[ ${#calls[@]} == 0 ]] || exit 1
echo 'PASS dry-run uninstall does not execute'
MANAGE=1
if manage_action uninstall extra >/dev/null; then exit 1; fi
echo 'PASS invalid uninstall arguments blocked'
echo 'SCOPE TOTAL 22'
