#!/usr/bin/env bash
# explicit opt-in only; no Socat/DDNS/SSH/firewall configuration changes
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/sbin:/usr/local/bin
mode=${1:---dry-run}
[[ $# -le 1 ]] || exit 2
case "$mode" in
 --dry-run)
   here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
   if [[ -f "$here/toolkit-menu" ]]; then bash "$here/toolkit-menu" --dry-run; fi
   echo '未安裝任何檔案。正式測試安裝須明確使用 --install。'; exit 0;;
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
for p in /opt /usr /usr/local /usr/local/bin /etc /etc/profile.d; do
  [[ -d $p && ! -L $p && $(stat -c %u "$p") == 0 ]] || { echo "不安全路徑：$p"; exit 3; }
  perms=$(stat -c %a "$p"); (( (8#$perms & 8#022) == 0 )) || exit 3
done
if [[ $mode != --migrate ]]; then
for p in /opt/boos-vps-toolkit /usr/local/bin/boos-toolkit /etc/profile.d/boos-toolkit.sh; do
  if [[ -e $p || -L $p ]]; then echo "已有路徑：$p，拒絕覆蓋；已安裝請用 boos upgrade"; exit 3; fi
done
else
  [[ -d /opt/boos-vps-toolkit && ! -L /opt/boos-vps-toolkit && ! -e /opt/boos-vps-toolkit.pre-rc1 && ! -L /opt/boos-vps-toolkit.pre-rc1 ]] || exit 3
fi
# Only install packages missing on this host; never upgrade the entire system.
pkgs=()
for pair in git:git python3:python3 curl:curl; do
  command -v "${pair%%:*}" >/dev/null || pkgs+=("${pair##*:}")
done
[[ -s /etc/ssl/certs/ca-certificates.crt ]] || pkgs+=(ca-certificates)
if ((${#pkgs[@]})); then
  echo "安裝缺少依賴：${pkgs[*]}"
  apt-get update && apt-get install -y --no-install-recommends "${pkgs[@]}"
fi
stage=$(mktemp -d /opt/.boos-toolkit-stage.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
channel=develop
[[ $mode != --stable ]] || channel=main
GIT_TERMINAL_PROMPT=0 git -c core.hooksPath=/dev/null clone --branch "$channel" --single-branch https://github.com/bengame01/boos-vps-toolkit.git "$stage/repo"
cd "$stage/repo"
[[ $(cat CHANNEL) == "$channel" ]] || exit 3
sha256sum -c SHA256SUMS
python3 -B -c 'import updater; updater.verify(updater.BASE)'
# Never write /usr/local/bin/boos: upstream Socat checks that exact launcher.
if [[ $mode == --migrate ]]; then
  python3 -B lib/install-local.py "$stage/repo" --migrate
else
  python3 -B lib/install-local.py "$stage/repo"
fi
echo 'BOOS Toolkit 安裝完成（正式候選測試版）。未安裝或修改 Socat、DDNS、SSH、服務或防火牆。'
echo '本次 SSH：/usr/local/bin/boos-toolkit；新 Bash login SSH：boos'
echo '如當前 shell 已有預覽函數，請用 boos-toolkit 或重新登入。'
