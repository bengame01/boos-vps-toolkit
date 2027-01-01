# BOOS VPS Toolkit Extreme v1.0.0-dev.3
開發分支 develop · 私人 GitHub repo · 尚未正式 VPS 驗收。

### 使用（在已批准的測試機）
需要 Git、Python 3、Bash 和已為此私人 repo 設定的 Git 讀取授權。不要在指令中寫 Token。
```bash
git clone --branch develop https://github.com/bengame01/boos-vps-toolkit.git
cd boos-vps-toolkit
sha256sum -c SHA256SUMS
source ./preview.sh
boos
```
預覽函數只在目前 Bash shell 有效，不覆蓋原 /usr/local/bin/boos，也不 export。正式一鍵安裝未開放。
- 開啟互動主選單自動檢查 develop；有更高版本、Git 歷史快進且 SHA256 manifest、Bash 語法檢查通過，才原子切換 own cache。
- `boos upgrade` 手動檢查；`boos --no-auto-update` 本次跳過檢查。離線或無私人 repo 授權時保留舊版。
- Git 快取位於當前 clone 的 .git/boos-toolkit-cache；不修改 repo 工作樹、不改任何服務、原 Socat/DDNS launcher/config、Token 或 Timer。無網絡更新版本時不宣稱成功。
- 此為開發版，未部署正式 VPS。自動 updater 本身是穩定 checkout wrapper；後續 updater.py 自身變更需重新取得可信 checkout，唔會自動替換運行中的 wrapper。
- 已核實 Socat、DDNS、SSH 原工具轉接，只在另行確認的隔離 VPS 手動啟用 `boos --manage`（可能修改該測試機）。正常主選單唯讀。其他工具部分僅診斷。
- 因私人 repo 不支援無認證匿名 curl 安裝。若日後公開及正式發布，再建立正式 stable 安裝指令。
- 驗收範圍及限制見 AUDIT.md；尚未在真實 VPS 驗證實際 updater。
