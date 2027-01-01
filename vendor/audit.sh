#!/usr/bin/env bash
# Ben's Airport | VPS read-only audit v1.0
# DOES NOT: install packages, modify sysctl, files, services, firewall, DNS or XBoard.
# Default: passive inspection only; --ping sends four ICMP requests to 1.1.1.1.
set -u
export LC_ALL=C

section() { printf '\n========== %s ==========\n' "$1"; }
run() { printf '\n$'; printf ' %q' "$@"; printf '\n'; "$@" 2>&1 || printf '(command unavailable/permission denied/non-zero exit)\n'; }

case "${1:-}" in
  ""|--passive) DO_PING=0 ;;
  --ping) DO_PING=1 ;;
  *) printf 'Usage: bash bens_vps_readonly_audit_v1.sh [--passive|--ping]\n'; exit 2 ;;
esac

section '1. Host identity (do NOT equate hostname with confirmed VPS identity)'
run date -Is
run hostname
run uname -srmo
if [ -r /etc/os-release ]; then
  grep -E '^(PRETTY_NAME|ID|VERSION_ID)=' /etc/os-release || true
fi
if command -v systemd-detect-virt >/dev/null 2>&1; then run systemd-detect-virt; fi

section '2. CPU, memory and disk'
run uptime
run nproc
run free -h
run df -h /
if command -v vmstat >/dev/null 2>&1; then run vmstat 1 2; fi
printf '\nTop processes (command names only; no arguments or secrets):\n'
ps -eo comm,%cpu,%mem --sort=-%cpu 2>/dev/null | head -n 12 || true

section '3. BBR, qdisc and effective network interface'
if command -v sysctl >/dev/null 2>&1; then
  run sysctl net.ipv4.tcp_congestion_control
  run sysctl net.ipv4.tcp_available_congestion_control
  run sysctl net.core.default_qdisc
fi
if command -v ip >/dev/null 2>&1; then
  run ip -br link
  run ip -4 -br addr
  run ip -4 route show default
  run ip -6 route show default
  interface="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="dev") {print $(i+1);exit}}')"
  if [ -n "$interface" ]; then
    printf '\nInterface chosen for outbound IPv4: %s\n' "$interface"
    if command -v tc >/dev/null 2>&1; then run tc -s qdisc show dev "$interface"; fi
    run ip -s link show dev "$interface"
  else
    printf 'No outbound IPv4 interface identified.\n'
  fi
fi

section '4. Socat, V2bX, Xray, sing-box executables and processes'
for app in socat V2bX v2bx xray sing-box; do
  if command -v "$app" >/dev/null 2>&1; then
    printf '%s found: %s\n' "$app" "$(command -v "$app")"
  else
    printf '%s: not on PATH (may still run in container)\n' "$app"
  fi
done
printf '\nMatching process names/counts (NO command line args):\n'
ps -eo comm= 2>/dev/null | grep -Ei '^(socat|v2bx|xray|sing-box)$' | sort | uniq -c || true
printf '\nMatching systemd unit names and states:\n'
if command -v systemctl >/dev/null 2>&1; then
  systemctl list-units --all --type=service --no-legend --plain 2>/dev/null | grep -Ei 'socat|v2bx|xray|sing-box' || true
  printf '\nMatching installed systemd unit files:\n'
  systemctl list-unit-files --type=service --no-legend 2>/dev/null | grep -Ei 'socat|v2bx|xray|sing-box' || true
fi
printf '\nBen\047s Airport Socat unit filenames only (do not execute manager --list):\n'
if [ -d /etc/systemd/system ]; then
  find /etc/systemd/system -maxdepth 1 -type f -name 'bens-socat-*.service' -printf '%f\n' 2>/dev/null | sort || true
fi
printf '\nContainer services (if accessible):\n'
if command -v docker >/dev/null 2>&1; then
  docker ps --format 'name={{.Names}} | image={{.Image}} | status={{.Status}} | ports={{.Ports}}' 2>/dev/null || printf 'Docker not accessible.\n'
fi

section '5. TCP/UDP listening ports and socket summary'
if command -v ss >/dev/null 2>&1; then
  run ss -s
  printf '\nListening TCP/UDP sockets (maximum 100 lines):\n'
  ss -lntup 2>&1 | head -n 100 || true
fi

section '6. Passive network health indicators'
if [ -r /proc/net/dev ]; then run cat /proc/net/dev; fi
if command -v nstat >/dev/null 2>&1; then
  printf '\nLinux TCP counters (may be cumulative since boot):\n'
  nstat -asz 2>/dev/null | grep -E '^(TcpRetransSegs|TcpExtTCPLossProbes|TcpExtTCPTimeouts|TcpExtTCPSynRetrans|TcpExtTCPFastRetrans)\b' || true
fi
if [ "$DO_PING" = 1 ]; then
  section '7. OPTIONAL small outbound ICMP test (NOT China route validation)'
  if command -v ping >/dev/null 2>&1; then run ping -n -4 -c 4 -W 2 1.1.1.1; fi
else
  section '7. Active network test skipped (passive mode)'
  printf 'To send 4 small ICMP requests: rerun with --ping; no traffic-heavy speedtest performed.\n'
fi

section 'END'
printf 'PASSIVE AUDIT FINISHED: no package install, sysctl change, service restart, port changes or firewall rules.\n'
printf 'NOTE: commands displayed IPs/ports; review before sharing. Never share tokens, private keys or passwords.\n'
