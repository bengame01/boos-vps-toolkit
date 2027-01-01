# Explicitly selected operations only; never run as startup or read-only menu actions.
ops_exec(){ "$@"; }
ops_confirm(){
 local ack
 [[ $EUID == 0 && -t 0 && -t 1 ]] || return 2
 read -r -p "$1；確認係獲批准測試機，輸入 APPLY：" ack || return 2
 [[ $ack == APPLY ]]
}
# Validate exact runtime keys; do not touch qdiscs on existing interfaces or persistent configuration.
bbr_validate(){
 [[ $1 =~ ^[a-zA-Z0-9_-]+$ && $2 =~ ^[a-zA-Z0-9_-]+$ ]]
}
bbr_transaction(){
 local oldcc=$1 oldq=$2 cc=$3 q=$4
 bbr_validate "$oldcc" "$oldq" && bbr_validate "$cc" "$q" || return 2
 if ! ops_exec sysctl -w "net.core.default_qdisc=$q" ||
    ! ops_exec sysctl -w "net.ipv4.tcp_congestion_control=$cc"; then
   echo '設定失敗，嘗試還原原始 runtime 值' >&2
   ops_exec sysctl -w "net.ipv4.tcp_congestion_control=$oldcc" || echo 'TCP 回滾失敗：需人工處理' >&2
   ops_exec sysctl -w "net.core.default_qdisc=$oldq" || echo 'qdisc 回滾失敗：需人工處理' >&2
   return 3
 fi
}
bbr_menu(){
 local op cc q saved_cc saved_q extra backup=/var/lib/boos-toolkit/runtime-bbr.previous
 command -v sysctl >/dev/null || return 2
 cc=$(sysctl -n net.ipv4.tcp_congestion_control) || return 2
 q=$(sysctl -n net.core.default_qdisc) || return 2
 bbr_validate "$cc" "$q" || return 2
 printf '現有 TCP=%s；預設 qdisc=%s（不代表現有網卡 qdisc）\n' "$cc" "$q"
 echo '1. 暫時設定 BBR + fq（不寫 sysctl.conf、不重啟、不換現有網卡 qdisc）'
 echo '2. 還原 BOOS runtime 備份（不會重啟）'
 echo '0. 返回'
 read -r -p '選項：' op || return 2
 case "$op" in
  1)
   [[ " $(sysctl -n net.ipv4.tcp_available_congestion_control) " == *' bbr '* ]] || { echo '核心未啟用 BBR；不自動載入模組。';return 2; }
   ops_confirm '只修改兩個 runtime sysctl 值' || return 2
   # root-only backup outside release cache; never overwrite a previous snapshot.
   python3 -B - "$backup" "$cc" "$q" <<'PY'
import os,sys,stat
from pathlib import Path
p=Path(sys.argv[1])
for d in (Path('/var'),Path('/var/lib')):
 s=d.lstat()
 if not stat.S_ISDIR(s.st_mode) or s.st_uid!=0 or s.st_mode&0o022:sys.exit(3)
p.parent.mkdir(mode=0o700,exist_ok=True)
s=p.parent.lstat()
if not stat.S_ISDIR(s.st_mode) or s.st_uid!=0 or s.st_mode&0o077:sys.exit(3)
fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
with os.fdopen(fd,'w') as f:f.write(sys.argv[2]+' '+sys.argv[3]+'\n');f.flush();os.fsync(f.fileno())
PY
   [[ $? == 0 ]] || { echo '已有備份或路徑不安全，停止。';return 3; }
   bbr_transaction "$cc" "$q" bbr fq || return $?
   echo "原值備份：$backup；只改 runtime，重開機不保證保留。";;
  2)
   [[ -d ${backup%/*} && ! -L ${backup%/*} && $(stat -c '%u:%a' "${backup%/*}") == 0:700 && -f $backup && ! -L $backup && $(stat -c '%u:%a' "$backup") == 0:600 ]] || { echo '沒有可信 BOOS 備份';return 2; }
   read -r saved_cc saved_q extra < "$backup" || return 2
   [[ -z $extra ]] && bbr_validate "$saved_cc" "$saved_q" || return 2
   [[ $cc == bbr && $q == fq ]] || { echo '目前值並非 BOOS 設定，拒絕覆蓋其他變更；備份保留。';return 3; }
   ops_confirm "還原 $saved_cc / $saved_q" || return 2
   bbr_transaction "$cc" "$q" "$saved_cc" "$saved_q" || return $?
   rm -- "$backup";;
  0) return 0;; *) return 2;;
 esac
}
# Limit network diagnostics to user-selected destination, bounded count and time.
probe_plan(){
 local kind=$1 fam=$2 target=$3 port=${4:-5201}
 [[ $fam == 4 || $fam == 6 ]] || return 2
 [[ $target =~ ^[a-zA-Z0-9:][a-zA-Z0-9:.%-]{0,252}$ ]] || return 2
 case "$kind" in
  ping) PROBE=(timeout 15 ping "-$fam" -c 4 -W 2 -- "$target");;
  iperf3)
   [[ $port =~ ^[0-9]{1,5}$ ]] && ((10#$port >= 1 && 10#$port <= 65535)) || return 2
   PROBE=(timeout 20 iperf3 "-$fam" -c "$target" -p "$port" -t 5 -P 1);;
  *) return 2;;
 esac
}
network_probe(){
 local fam target op port=5201 kind ack
 echo '1. Ping（四次）  2. iperf3（5 秒；只限你有許可的測試伺服器）'
 read -r -p '測試方式：' op || return 2
 case "$op" in 1) kind=ping;;2) kind=iperf3;;*)return 2;;esac
 read -r -p 'IP 版本 [4/6]：' fam || return 2
 read -r -p '單一測試主機（IP 或域名）：' target || return 2
 if [[ $kind == iperf3 ]]; then read -r -p '測試端口（預設 5201）：' port || return 2;port=${port:-5201};fi
 probe_plan "$kind" "$fam" "$target" "$port" || { echo '測試參數不符';return 2; }
 command -v "$kind" >/dev/null || { echo "未安裝 $kind；請按系統套件管理流程安裝。";return 2; }
 if [[ $kind == iperf3 ]]; then
   read -r -p '確認你有目標測速伺服器授權並接受流量費用，輸入 TEST：' ack || return 2
   [[ $ack == TEST ]] || return 2
 fi
 ops_exec "${PROBE[@]}"
}
# Existing verified-by-system unit status/restart; exact service names only, no enabling/disabling or secret logs.
service_plan(){
 case "$1" in
  tailscale) SERVICE=tailscaled.service;;
  tunnel) SERVICE=cloudflared.service;;
  komari) SERVICE=komari-agent.service;;
  *) return 2;;
 esac
}
service_menu(){
 local op
 service_plan "$1" || return 2
 [[ -d /run/systemd/system ]] && command -v systemctl >/dev/null || return 2
 [[ $(systemctl show -p LoadState --value "$SERVICE") == loaded ]] || { echo '找不到指定服務；不自行下載或安裝。';return 2; }
 ops_exec systemctl is-active "$SERVICE" || true
 echo '1. 重啟已安裝服務（可能中斷連線）'
 echo '0. 返回'
 read -r -p '選項：' op || return 2
 case "$op" in
  0) return 0;;
  1) [[ $(systemctl is-active "$SERVICE") == active ]] || { echo '服務未啟用，唔自動啟動';return 2; }
     ops_confirm "重啟 $SERVICE" || return 2
     ops_exec systemctl restart "$SERVICE";;
  *) return 2;;
 esac
}
