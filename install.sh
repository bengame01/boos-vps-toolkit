#!/usr/bin/env bash
# No installation supported under BOOS-ALL-02.
set -eu
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
case "${1:---dry-run}" in
  --dry-run) [[ $# -le 1 ]] || exit 2; bash -n toolkit-menu; bash toolkit-menu --dry-run
    echo '未安裝任何檔案。預覽：bash boos';;
  *) echo 'BLOCK: BOOS-ALL-02 只允許 --dry-run，未批准安裝。' >&2; exit 2;;
esac
