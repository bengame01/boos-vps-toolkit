#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source lib/operations.sh
n=0
pass(){ n=$((n+1)); echo "PASS $n $*"; }
calls=()
ops_exec(){ calls+=("$*"); [[ "$*" != "${failure:-none}" ]]; }
bbr_transaction cubic fq_codel bbr fq
[[ "${calls[*]}" == 'sysctl -w net.core.default_qdisc=fq sysctl -w net.ipv4.tcp_congestion_control=bbr' ]];pass 'BBR exact argv'
calls=();failure='sysctl -w net.ipv4.tcp_congestion_control=bbr'
if bbr_transaction cubic fq_codel bbr fq;then exit 1;fi
[[ "${calls[*]}" == *'sysctl -w net.ipv4.tcp_congestion_control=cubic sysctl -w net.core.default_qdisc=fq_codel' ]];pass 'partial failure restores old values'
calls=();if bbr_transaction 'bad;touch x' fq bbr fq;then exit 1;fi
[[ ${#calls[@]} == 0 ]];pass 'malformed sysctl rejected'
for mod in tailscale tunnel komari; do service_plan "$mod";[[ "$SERVICE" == *.service ]];pass "$mod fixed unit";done
if service_plan 'ssh.service';then exit 1;fi;pass 'arbitrary service blocked'
if ops_confirm test </dev/null;then exit 1;fi;pass 'noninteractive changes blocked'
probe_plan ping 6 '2001:db8::1'
[[ "${PROBE[*]}" == 'timeout 15 ping -6 -c 4 -W 2 -- 2001:db8::1' ]];pass 'IPv6 ping plan'
probe_plan iperf3 4 example.invalid 5201
[[ "${PROBE[*]}" == 'timeout 20 iperf3 -4 -c example.invalid -p 5201 -t 5 -P 1' ]];pass 'bounded iperf plan'
if probe_plan iperf3 4 '-h' 5201;then exit 1;fi;pass 'probe argument injection blocked'
if probe_plan iperf3 4 example.invalid 65536;then exit 1;fi;pass 'invalid port blocked'
echo "OPERATIONS TOTAL $n"
