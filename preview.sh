# Source in an interactive Bash shell only. No disk edits, no exported function.
# Keep any custom existing alias/function untouched.
if [[ $- != *i* ]]; then
  echo '請在互動 Bash 使用 source ./preview.sh'
  return 2
fi
if alias boos >/dev/null 2>&1 || declare -F boos >/dev/null; then
  echo '已有 boos alias/function，拒絕覆蓋。請用 bash ./boos。'
  return 2
fi
_BOOS_PREVIEW_SCRIPT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)/boos"
boos(){ bash "$_BOOS_PREVIEW_SCRIPT" "$@"; }
export -n -f boos
echo '本 SSH session 已啟用唯讀 boos 預覽。取消：unset -f boos; unset _BOOS_PREVIEW_SCRIPT'
