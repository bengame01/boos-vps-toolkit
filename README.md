# BOOS VPS Toolkit Extreme v1.0.0-dev.6 — ANTI-CC-03 preview
**BOOS ANTI-CC v1.0.0-dev.2** · 獨立 feature/anti-cc-03-monitor · 不部署正式 VPS。

本分支基於 develop dev.4；版本與更新快取獨立。禁止 install.sh --install，
新功能只供本機／已批准的隔離測試環境預覽，不會更新正式 main 或 develop。
其他原工具的管理功能保持原樣，請不要在本次測試啟動它們。

## 取得及唯讀測試
```bash
git clone --branch feature/anti-cc-03-monitor --single-branch https://github.com/bengame01/boos-vps-toolkit.git
cd boos-vps-toolkit
sha256sum -c SHA256SUMS
bash ./boos --no-auto-update anti-cc
python3 -B modules/anti-cc/manager.py dry-run
python3 -B tests/test_anti_cc.py
```
互動主選單輸入 08 或 bash ./boos anti-cc；非互動終端只顯示狀態。
LEVEL 0 預設、無選定端口、只讀監聽及統計；任何配置修改只寫當前用戶私人預覽狀態。
不執行 nft 套用、Fail2ban 安裝、服務重啟或中轉設定修改。
[ANTI-CC 開發及驗收文件](modules/anti-cc/README.md)

## ANTI-CC-03
[持續監測測試與限制](modules/anti-cc/MONITOR03.md)。只讀主機指標，無自動封鎖、無 daemon。

## 原 dev.4 工具功能（歷史說明）
以下係 develop 原功能描述，並非要求在本 feature 分支安裝或執行其管理功能。
## 選單
```bash
bash ./boos
boos upgrade
boos --no-auto-update
boos --version
```
- 01 SSH Root：需輸入來源帳號及 SSH-ROOT-KEYS，使用核實原始腳本，有 reload SSH；先驗證公鑰及後備 Console。
- 02 Socat 已裝：直接轉交原版已核實 launcher；未裝且沒有舊設定/服務線索：顯示安裝確認（輸入 INSTALL），下載固定 v1.2.1 commit 和 SHA256，再原安裝器 Dry Run、安裝及進入原選單。
- 03 DDNS 已裝：直接轉交 dev.2 launcher；未裝且沒有舊設定線索：輸入 INSTALL，固定 develop commit 1.0.0-dev.2；原工具 Dry Run 後安裝空設定及 timer。舊 DDNS/未知版本不遷移。
- 未核對的 launcher、舊配置、symlink、未知工具阻擋操作；其他功能仍為唯讀診斷/計劃，並非全部一鍵安裝。
- 14 可進行 Toolkit 手動更新；正常啟動自動檢查、下載失敗保持舊版；更新只切換 .git 內校驗過的 Toolkit 版本，不觸碰原有工具。原 Socat / DDNS 的 auto-update 由上游工具自行執行。
- 已使用 dev.3 臨時 checkout 的用戶，可以先退出選單，直接用以上安裝器；單靠 dev.3 的 auto-update 不會寫入永久啟動器。原 wrapper 自身更新仍需要另行重新安裝/升級基底，未做永久安裝器更新遷移。
- 原 GitHub develop 版本不是 stable；測試及配置保護已做本機 fixture，尚未在實際 VPS 執行安裝、SSH、DNS 或 updater。
