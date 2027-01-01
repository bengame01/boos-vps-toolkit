#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C SYSTEMD_COLORS=0
umask 077
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
(cd "$HERE" && sha256sum -c SHA256SUMS >/dev/null)
MODE=${1:-dry-run}
case "$MODE" in
  dry-run|inventory) ;;
  help|-h|--help) echo 'Usage: bash install.sh [dry-run|inventory]'; exit 0;;
  *) echo 'ABORT: This universal assessment release has no deployment mode.' >&2; exit 2;;
esac
printf '\n===== BEN STUDIO NETWORK OPTIMIZER v2.1 UNIVERSAL =====\n'
printf 'Mode: %s (read only)\n' "$MODE"
date -Is
hostname
uname -sr
if [[ -r /etc/os-release ]]; then grep -E '^(ID|VERSION_ID|PRETTY_NAME)=' /etc/os-release || true; fi
printf '\n===== RESOURCES =====\n'
command -v nproc >/dev/null && nproc || true
free -m || true
printf '\n===== KERNEL NETWORK =====\n'
if command -v sysctl >/dev/null; then
 for k in net.ipv4.tcp_available_congestion_control net.ipv4.tcp_congestion_control net.core.default_qdisc net.ipv4.tcp_mtu_probing net.ipv4.tcp_moderate_rcvbuf net.ipv4.tcp_window_scaling net.ipv4.tcp_rmem net.ipv4.tcp_wmem net.core.rmem_max net.core.wmem_max net.core.netdev_budget net.core.netdev_budget_usecs net.core.netdev_max_backlog net.core.somaxconn net.ipv4.tcp_max_syn_backlog net.ipv4.ip_forward net.ipv6.conf.all.forwarding net.netfilter.nf_conntrack_count net.netfilter.nf_conntrack_max; do
  sysctl "$k" 2>/dev/null || printf '%s = unavailable\n' "$k"
 done
fi
printf '\n===== INTERFACES (no IP addresses) =====\n'
for d in /sys/class/net/*; do
 [[ -d $d ]] || continue
 printf '%s MTU=%s RX_queues=%s TX_queues=%s\n' "${d##*/}" "$(cat "$d/mtu" 2>/dev/null || echo '?')" "$(find "$d/queues" -maxdepth 1 -name 'rx-*' 2>/dev/null | wc -l)" "$(find "$d/queues" -maxdepth 1 -name 'tx-*' 2>/dev/null | wc -l)"
done
if command -v ip >/dev/null; then
 for family in 4 6; do printf 'IPv%s default route count: ' "$family"; ip -"$family" route show default 2>/dev/null | wc -l || true; done
fi
command -v tc >/dev/null && tc -s qdisc show || true
printf '\n===== TCP AND MEMORY COUNTERS =====\n'
command -v ss >/dev/null && ss -s || true
if command -v nstat >/dev/null; then nstat -asz | grep -E '^(TcpOutSegs|TcpRetransSegs|TcpExtTCPTimeouts|TcpExtListenDrops|TcpExtListenOverflows) ' || true; fi
for f in /proc/net/sockstat /proc/net/softnet_stat /proc/pressure/memory /proc/pressure/cpu; do if [[ -r $f ]]; then printf '%s\n' "$f"; cat "$f"; fi; done
printf '\n===== ROLE INDICATORS (not definitive) =====\n'
for cmd in socat xray V2bX v2bx XrayR xrayr docker mysqld mariadbd redis-server; do
 if command -v "$cmd" >/dev/null; then printf 'Executable present: %s\n' "$cmd"; fi
 if command -v pgrep >/dev/null && pgrep -x "$cmd" >/dev/null 2>&1; then printf 'Process detected: %s\n' "$cmd"; fi
done
if command -v docker >/dev/null; then
 if command -v timeout >/dev/null; then timeout 5 docker ps --format '{{.Names}}' 2>/dev/null | awk 'BEGIN{IGNORECASE=1} /xboard|mysql|maria|redis|postgres/{n++} END{printf "Matching app/database container names: %d\n",n+0}' || echo 'Docker query unavailable'; fi
fi
printf '\n===== SOCAT SYSTEMD CANDIDATES =====\n'
if [[ -d /run/systemd/system ]] && command -v systemctl >/dev/null; then
 while read -r u _; do
  [[ $u == *.service ]] || continue
  pid=$(systemctl show "$u" -p MainPID --value 2>/dev/null || true)
  [[ $pid =~ ^[1-9][0-9]*$ && -r /proc/$pid/cmdline ]] || continue
  a=(); mapfile -d '' -t a < "/proc/$pid/cmdline" || continue
  [[ ${#a[@]} -gt 0 && ${a[0]##*/} == socat ]] || continue
  printf '%s PID=%s\n' "$u" "$pid"
  # Only identify the exact known simple TCP forwarding shape. Never print arbitrary argv.
  if [[ ${#a[@]} -eq 5 && ${a[0]} == /usr/bin/socat && ${a[1]} == -d && ${a[2]} == -d && ${a[3]} =~ ^TCP4-LISTEN:([0-9]{1,5}),reuseaddr,fork$ && ${a[4]} =~ ^TCP4:[A-Za-z0-9.-]+:[0-9]{1,5}$ ]]; then
   port=${a[3]#TCP4-LISTEN:}; port=${port%%,*}
   drop=$(systemctl show "$u" -p DropInPaths --value 2>/dev/null || true)
   if [[ -z $drop ]]; then printf '  port=%s; simple IPv4 relay; 64 KiB candidate for A/B testing only\n' "$port"; else printf '  port=%s; existing override; manual review required\n' "$port"; fi
  else
   echo '  custom or already tuned arguments; manual review required'
  fi
 done < <(systemctl list-units --type=service --state=running --no-legend --plain --no-pager 2>/dev/null)
else
 echo 'systemd unavailable: inventory only'
fi
printf '\n===== RESULT =====\n'
echo 'No production changes. No software installed, no services restarted.'
echo 'Role, peak load and real route performance must be verified before tuning.'
echo 'MAIN/SPARE/database/unknown hosts: assessment only.'
echo '64 KiB is a candidate for simple Socat relays, not a universal speed guarantee.'
