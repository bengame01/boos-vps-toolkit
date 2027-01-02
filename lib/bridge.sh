# Shell bridge: no writes, no evaluation of user strings, no sudo.
# Only use via trusted local bundle. Test suite exercises the same routing
# with a fixture root and fake executor; actual CLI never exposes those inputs.
bridge_readable_secure(){
  local path=$1 p mode
  [[ -f "$path" && -r "$path" && ! -L "$path" ]] || return 1
  p="$path"
  while :; do
    [[ ! -L "$p" ]] || return 1
    [[ $(stat -c '%u' -- "$p" 2>/dev/null) == 0 ]] || return 1
    mode=$(stat -c '%a' -- "$p" 2>/dev/null) || return 1
    [[ $mode =~ ^[0-7]{3,4}$ ]] || return 1
    (( (8#$mode & 8#022) == 0 )) || return 1
    [[ $p == / ]] && break
    p=$(dirname -- "$p")
  done
}
bridge_path_secure(){ [[ -x "$1" ]] && bridge_readable_secure "$1"; }
bridge_file_sha(){ local got; [[ -f $1 && ! -L $1 ]] || return 1; got=$(sha256sum -- "$1") || return 1; [[ ${got%% *} == "$2" ]]; }
bridge_exec(){ "$@"; }
bridge_plan(){
  local root=$1 bundle=$2 tool=$3
  shift 3
  BRIDGE_CMD=()
  case "$tool" in
    socat)
      case "$#:${1:-}" in 0:|1:--list|1:--version|1:--no-auto-update) ;; *) return 2;; esac
      bridge_file_sha "$root/usr/local/bin/boos" 599dac14c95759075c621f5010b0a92a34c097eab07d5565f6ca62373745bba8 || { echo 'Socat launcher 版本不符或不存在；拒絕覆蓋／執行。' >&2; return 3; }
      bridge_path_secure "$root/usr/local/bin/boos" && bridge_path_secure "$root/usr/local/sbin/socat-manager-dual" || { echo 'Socat 路徑權限或管理器未核實。' >&2; return 3; }
      BRIDGE_CMD=("$root/usr/local/bin/boos" socat "$@");;
    ddns)
      case "$#:${1:-}" in 0:|1:list|1:status|1:--help) ;; *) return 2;; esac
      bridge_file_sha "$root/usr/local/bin/boos-ddns" fc0ccdce5923c622f069ec3ea075d4351d45a9478ee34163322d8fc4c11c38ac || { echo 'DDNS launcher 非已核實 dev.2；需重新核對。' >&2; return 3; }
      bridge_path_secure "$root/usr/local/bin/boos-ddns" || return 3
      # Never open a locally modified core/upgrader from the Toolkit. Existing settings are not read.
      local file
      for file in ddns.py upgrade.py boos-ddns.sh VERSION; do
        bridge_readable_secure "$root/opt/boos-ddns-manager/$file" &&
          cmp -s "$root/opt/boos-ddns-manager/$file" "$bundle/vendor/ddns/$file" ||
          { echo 'DDNS 程式版本或權限未核實；保留原設定，請使用獨立原工具核對。' >&2; return 3; }
      done
      BRIDGE_CMD=("$root/usr/local/bin/boos-ddns" "$@");;
    ssh)
      [[ $# == 1 && ( $1 == ubuntu || $1 == admin ) ]] || return 2
      bridge_file_sha "$bundle/vendor/ssh/install.sh" d72518b22fe79a760a910c07a1bb0282e79d7df482bb2775757217dc7555f420 || { echo 'SSH 安裝器完整性檢查失敗。' >&2; return 3; }
      BRIDGE_CMD=(/bin/bash "$bundle/vendor/ssh/install.sh" "$1");;
    *) return 2;;
  esac
}
bridge_dispatch(){
  local root=$1 bundle=$2 tool=$3
  shift 3
  bridge_plan "$root" "$bundle" "$tool" "$@" || return $?
  bridge_exec "${BRIDGE_CMD[@]}"
}
