#!/bin/bash
set -eu
case "${1:---dry-run}" in
 --dry-run)
  [[ $# -le 1 ]] || exit 2
  here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
  [[ ! -f "$here/toolkit-menu" ]] || bash "$here/toolkit-menu" --dry-run
  echo '唯讀檢查完成，未安裝任何檔案。';;
 *) echo 'SSH Root 開發分支：暫不提供實機安裝；正式版請使用 GitHub main。' >&2;exit 2;;
esac
