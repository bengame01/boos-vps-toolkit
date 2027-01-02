#!/usr/bin/env bash
# explicit opt-in only; no Socat/DDNS/SSH/firewall configuration changes
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/sbin:/usr/local/bin
mode=${1:---stable}
[[ $# -le 1 ]] || exit 2
case "$mode" in
 --dry-run)
   here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
   if [[ -f "$here/toolkit-menu" ]]; then bash "$here/toolkit-menu" --dry-run; fi
   echo '唯讀檢查完成，未安裝任何檔案。'; exit 0;;
 --install|--migrate|--stable) ;;
 *) echo 'Usage: bash install.sh --dry-run|--install|--migrate|--stable'; exit 2;;
esac
[[ $EUID == 0 ]] || { echo '需要 root；請先 sudo -i'; exit 2; }
# Treat unsupported platform conservatively.
id=$(sed -n 's/^ID=//p' /etc/os-release | tr -d '"')
version=$(sed -n 's/^VERSION_ID=//p' /etc/os-release | tr -d '"')
[[ "$version" =~ ^([0-9]+)(\.([0-9]+))?$ ]] || exit 2
major=${BASH_REMATCH[1]}; minor=${BASH_REMATCH[3]:-0}
if ! { { [[ $id == debian ]] && ((10#$major >= 12)); } || { [[ $id == ubuntu ]] && ((10#$major > 22 || (10#$major == 22 && 10#$minor >= 4))); }; }; then echo '不支援此系統'; exit 2; fi
case "$(uname -m)" in x86_64|aarch64|arm64) ;; *) echo '不支援架構'; exit 2;; esac
# Check destination and parent privileges before apt or fetching.
for p in /opt /usr /usr/local /usr/local/bin /usr/local/sbin /etc /etc/profile.d; do
  [[ -d $p && ! -L $p && $(stat -c %u "$p") == 0 ]] || { echo "不安全路徑：$p"; exit 3; }
  perms=$(stat -c %a "$p"); (( (8#$perms & 8#022) == 0 )) || exit 3
done
# Existing known dev/RC trees are eligible for a protected stable migration; never overwrite unknown paths.
if [[ -e /opt/boos-vps-toolkit || -L /opt/boos-vps-toolkit ]]; then
  [[ -d /opt/boos-vps-toolkit && ! -L /opt/boos-vps-toolkit ]] || exit 3
  if [[ -f /opt/boos-vps-toolkit/CHANNEL && ! -L /opt/boos-vps-toolkit/CHANNEL && $(cat /opt/boos-vps-toolkit/CHANNEL) == main ]]; then
    mode=--repair-entry
  fi
  if [[ $mode != --repair-entry ]]; then
    [[ ! -e /opt/boos-vps-toolkit.pre-stable && ! -L /opt/boos-vps-toolkit.pre-stable ]] || { echo '已存在遷移備份，停止。'; exit 3; }
    mode=--migrate
  fi
else
  [[ $mode != --migrate ]] || { echo '未找到可遷移舊版。'; exit 3; }
  for p in /usr/local/bin/boos-toolkit /etc/profile.d/boos-toolkit.sh; do
    if [[ -e $p || -L $p ]]; then echo "已有路徑：$p，拒絕覆蓋"; exit 3; fi
  done
fi
# Only install packages missing on this host; never upgrade the entire system.
pkgs=()
for pair in git:git python3:python3 curl:curl; do
  command -v "${pair%%:*}" >/dev/null || pkgs+=("${pair##*:}")
done
[[ -s /etc/ssl/certs/ca-certificates.crt ]] || pkgs+=(ca-certificates)
if ((${#pkgs[@]})); then
  echo "安裝缺少依賴：${pkgs[*]}"
  apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${pkgs[@]}"
fi
stage=$(mktemp -d /opt/.boos-toolkit-stage.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
channel=main
GIT_TERMINAL_PROMPT=0 git -c core.hooksPath=/dev/null clone --branch "$channel" --single-branch https://github.com/bengame01/boos-vps-toolkit.git "$stage/repo"
cd "$stage/repo"
[[ $(cat CHANNEL) == "$channel" ]] || exit 3
sha256sum -c SHA256SUMS
python3 -B -c 'import updater; updater.verify(updater.BASE)'
# Never write /usr/local/bin/boos: upstream Socat checks that exact launcher.
if [[ $mode == --repair-entry ]]; then
  python3 -B -c 'from pathlib import Path; import updater; updater.verify(Path("/opt/boos-vps-toolkit"))'
  python3 -B lib/install-local.py --repair-entry
  echo '已核對原 Toolkit，只補回永久指令；原設定及版本快取不變。'
  echo '直接輸入 boos 檢查更新。'
  exit 0
elif [[ $mode == --migrate ]]; then
  python3 -B lib/install-local.py "$stage/repo" --migrate
else
  python3 -B lib/install-local.py "$stage/repo"
fi
printf 'BOOS VPS Toolkit Extreme v%s 安裝完成。未修改原有 Socat、DDNS、SSH、服務或防火牆。\n' "$(cat /opt/boos-vps-toolkit/VERSION)"
echo '安裝完成：直接輸入 boos；如 root PATH 不含 /usr/local/sbin 或有自訂指令，可使用 boos-toolkit。'
