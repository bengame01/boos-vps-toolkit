# BOOS VPS Toolkit Extreme v1.0.0-dev.4
開發分支 develop · 公開 GitHub · 只供已批准非生產測試 VPS；未完成正式驗收。

## 一鍵安裝
Debian 12+ / Ubuntu 22.04+，AMD64/ARM64，root shell；請先備份並確認測試機身份。下載後檢閱安裝器：
```bash
f=$(mktemp) && wget -O "$f" https://raw.githubusercontent.com/bengame01/boos-vps-toolkit/develop/install.sh
# 檢閱下載的安裝腳本，再執行：
bash "$f" --install
```
安裝器只補齊缺少的 Git / Python3 / curl / CA 憑證，不做系統全量升級。只建立 /opt/boos-vps-toolkit、/usr/local/bin/boos-toolkit 及 /etc/profile.d/boos-toolkit.sh，碰到任何既有路徑即停止。新 Bash login SSH 輸入 `boos`；目前 shell 可直接輸入 `boos-toolkit`。非登入 shell 未必讀 profile，使用 boos-toolkit 即可。已有自訂 boos alias/function 不會被覆蓋。原有 /usr/local/bin/boos 一律保留，Socat 的自動升級不受替換。安裝 Toolkit 本身不安裝 Socat 或 DDNS、不改 SSH、服務配置、防火牆或 DNS。只從本人 GitHub develop 取得程式，SHA256 manifest 並非獨立簽名。

## 選單
```bash
boos-toolkit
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
- GitHub develop 版本不是 stable；測試及配置保護已做本機 fixture，尚未在實際 VPS 執行安裝、SSH、DNS 或 updater。
