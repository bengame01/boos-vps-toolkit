# On-demand install only, never run at menu opening.
module_markers(){
 local root=$1 module=$2 p
 case "$module" in
  socat)
   for p in /usr/local/bin/boos /usr/local/sbin/socat-manager-dual /usr/local/sbin/socat-manager /etc/bens-socat-dual /etc/bens-socat-manager /var/backups/bens-socat-dual; do
     [[ ! -e "$root$p" && ! -L "$root$p" ]] || return 0
   done
   compgen -G "$root/etc/systemd/system/bens-socat-*" >/dev/null && return 0
   ;;
  ddns)
   for p in /usr/local/bin/boos-ddns /etc/boos-ddns-manager /opt/boos-ddns-manager /etc/bens-hkt-ddns /opt/boos-ddns /etc/boos-ddns.env /etc/systemd/system/boos-ddns-manager.timer /etc/systemd/system/boos-ddns-manager.service; do
     [[ ! -e "$root$p" && ! -L "$root$p" ]] || return 0
   done
   ;;
  *) return 0;;
 esac
 return 1
}
module_install(){
 local module=$1 tmp rc=0
 [[ $EUID == 0 && -t 0 && -t 1 && -d /run/systemd/system ]] || { echo '需 root 互動終端及 systemd'; return 2; }
 module_markers '' "$module" && { echo '有舊檔案或設定線索，拒絕自動覆蓋；請檢查原工具。'; return 3; }
 case "$module" in
  socat) echo '將安裝原版 Socat v1.2.1 管理器及必要依賴；不新增轉發規則。';;
  ddns) echo '將安裝 DDNS v1.0.0-dev.2 測試版及空設定，並啟動其獨立 timer；不遷移舊設定。';;
  *) return 2;;
 esac
 tmp=$(mktemp -d) || return 3
 (
  set -euo pipefail
  cd "$tmp" || exit $?
  if [[ $module == socat ]]; then
    curl --proto '=https' --tlsv1.2 -fsSL https://raw.githubusercontent.com/bengame01/bens-airport-socat-manager/2dfef88a34974fce624efeb2bacbe5c36cf0e7ce/install-dual.sh -o install-dual.sh || exit $?
    printf '%s\n' '0edd14cc61ba40350cc455ab1dfcf68306c977c6a21719c8e8fb4e72645ee643  install-dual.sh' | sha256sum -c - || exit $?
    bash -n install-dual.sh || exit $?
    bash install-dual.sh --dry-run || exit $?
    bash install-dual.sh || exit $?
  else
    if ! command -v ip >/dev/null; then apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends iproute2 || exit $?; fi
    git init -q || exit $?
    git remote add origin https://github.com/bengame01/boos-ddns-manager.git || exit $?
    GIT_TERMINAL_PROMPT=0 git -c core.hooksPath=/dev/null fetch --depth=1 --no-tags origin e3c5b0d8ec502e2a3ae2503da8e60f7535204060 || exit $?
    [[ $(git rev-parse FETCH_HEAD) == e3c5b0d8ec502e2a3ae2503da8e60f7535204060 ]] || exit $?
    git -c core.hooksPath=/dev/null checkout --detach FETCH_HEAD || exit $?
    [[ $(cat VERSION) == 1.0.0-dev.2 ]] || exit $?
    bash -n install.sh || exit $?
    bash install.sh --dry-run || exit $?
    bash install.sh --install || exit $?
  fi
 ) || rc=$?
 rm -rf -- "$tmp"
 if ((rc)); then echo '原安裝器未完成；保留原錯誤輸出，請核對是否需要原工具回滾。'; fi
 return "$rc"
}

# Explicit menu/CLI selection of a module is the installation request.
module_open(){
 local bundle=$1 module=$2
 shift 2
 case "$module" in socat|ddns) ;; *) return 2;; esac
 if bridge_plan '' "$bundle" "$module" "$@"; then
   bridge_exec "${BRIDGE_CMD[@]}"
 elif (($# == 0)) && ! module_markers '' "$module"; then
   module_install "$module" || return $?
   bridge_dispatch '' "$bundle" "$module"
 else
   echo '未核實原工具或參數不符；不覆蓋既有設定。'
   return 3
 fi
}
