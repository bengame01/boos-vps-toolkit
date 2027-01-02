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
   for p in /usr/local/bin/boos-ddns /etc/boos-ddns-manager /opt/boos-ddns-manager /etc/bens-hkt-ddns /opt/boos-ddns /etc/boos-ddns.env /etc/boos-ddns /etc/ddclient.conf /etc/ddclient /etc/inadyn.conf /etc/duckdns /etc/cloudflare-ddns /usr/local/bin/boos-ddns.sh /etc/systemd/system/boos-ddns-manager.timer /etc/systemd/system/boos-ddns-manager.service; do
     [[ ! -e "$root$p" && ! -L "$root$p" ]] || return 0
   done
   ;;
  *) return 0;;
 esac
 return 1
}
module_ddns_install(){
 local bundle=$1
 [[ -n $bundle && -f "$bundle/vendor/ddns/install.sh" ]] || return 3
 # Original immutable source snapshot; upstream preflights old units, cron and processes.
 bash "$bundle/vendor/ddns/install.sh" --dry-run || return $?
 bash "$bundle/vendor/ddns/install.sh" --install
}
# Both fresh install and known-version upgrade use the verified bundled installer.
# No network fetch of an installer. A fresh install may still need APT dependencies.
module_socat_install(){
 local bundle=$1 installer="$1/vendor/socat/install-dual.sh"
 bridge_file_sha "$installer" 5d84991eadd67cdf6c97f50680e52969a0f015cba9dad73deeccf3df4098d10d || { echo 'Socat 內置安裝器校驗失敗。'; return 3; }
 bash -n "$installer" || return $?
 bash "$installer" --verify-archive || return $?
 bash "$installer" --dry-run || return $?
 bash "$installer" --install
}
module_socat_locked_install(){ /usr/bin/python3 -B "$1/lib/socat-upgrade.py" "$1"; }
module_socat_version(){ /usr/local/sbin/socat-manager-dual --version; }
module_socat_update(){
 local bundle=$1 current wanted
 current=$(module_socat_version) || return 3
 wanted=$(cat "$bundle/vendor/socat/VERSION") || return 3
 [[ $current =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && $wanted =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || return 3
 [[ $current != "$wanted" && $(printf '%s\n' "$current" "$wanted" | sort -V | head -1) == "$current" ]] || return 0
 echo "Socat 內置版本升級：$current → $wanted"
 module_socat_locked_install "$bundle"
}
module_install(){
 local module=$1 bundle=${2:-}
 [[ $EUID == 0 && -t 0 && -t 1 && -d /run/systemd/system ]] || { echo '需 root 互動終端及 systemd'; return 2; }
 module_markers '' "$module" && { echo '有舊檔案或設定線索，拒絕自動覆蓋；請檢查原工具。'; return 3; }
 case "$module" in
  socat) echo '將安裝內置 Socat v1.2.3 管理器及必要依賴；不新增轉發規則。'; module_socat_install "$bundle";;
  ddns)
   echo '將安裝已核對 DDNS v1.0.0-dev.2；建立空設定及獨立 timer，不新增任何 DNS 記錄。'
   module_ddns_install "$bundle";;
  *) return 2;;
 esac
}

# Explicit menu/CLI selection of a module is the installation request.
# The pinned upstream Socat installer rejects any other boos found on PATH.
# Hide only our verified, root-owned sbin shim from this child invocation,
# never change the calling shell or remove an existing command.
module_socat_path(){
 local shim=${1:-/usr/local/sbin/boos} dir entry new= canon
 [[ -f "$shim" ]] || return 0
 bridge_path_secure "$shim" && bridge_file_sha "$shim" 2726c63827e61f46160493e320620ab2cc14b5f562fcfb487fe9aeccbdb243c0 || return 0
 dir=$(dirname -- "$shim")
 dir=$(readlink -f -- "$dir") || return 0
 local -a entries
 IFS=: read -r -a entries <<< "$PATH"
 for entry in "${entries[@]}"; do
   [[ -n $entry ]] || continue
   canon=$(readlink -f -- "$entry" 2>/dev/null) || canon=$entry
   [[ $canon != "$dir" ]] || continue
   new+=${new:+:}$entry
 done
 [[ -n $new ]] && PATH=$new
 return 0
}
module_open(){
 local bundle=$1 module=$2
 shift 2
 case "$module" in socat|ddns) ;; *) return 2;; esac
 local PATH=$PATH
 if [[ $module == socat ]]; then module_socat_path; fi
 if bridge_plan '' "$bundle" "$module" "$@"; then
   if [[ $module == socat && $# == 0 && $EUID == 0 && -t 0 && -t 1 ]]; then
     module_socat_update "$bundle" || echo '內置升級未完成，保留原管理器，由原選單檢查更新。'
   fi
   bridge_exec "${BRIDGE_CMD[@]}"
 elif (($# == 0)) && ! module_markers '' "$module"; then
   module_install "$module" "$bundle" || return $?
   bridge_dispatch '' "$bundle" "$module"
 else
   echo '未核實原工具或參數不符；不覆蓋既有設定。'
   return 3
 fi
}
