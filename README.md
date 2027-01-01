# BOOS VPS Toolkit Extreme v1.0.0-RC5

VERSION: 1.0.0-rc.5 · develop · 正式候選測試版，**未正式發布**。僅供已批准且有 Console / 快照的非生產 VPS。Debian 12+ / Ubuntu 22.04+、AMD64 / ARM64 為目標，非全部實機驗收。支援平台不重複顯示符合目標提示；未符合或無法判定時仍顯示警告。

## 新機測試安裝
以 root 下載安裝器，檢閱後執行：
```bash
f=$(mktemp) && wget -O "$f" https://raw.githubusercontent.com/bengame01/boos-vps-toolkit/develop/install.sh
bash "$f" --install
boos-toolkit
```
正常 Bash login SSH 輸入 `boos`；現有 shell 使用 `boos-toolkit`。不覆蓋 /usr/local/bin/boos 或原有 alias/function。不動現有 Socat/DDNS/SSH 服務與設定。安裝器只補欠缺 Git/Python3/curl/CA。

## 預覽入口已停用
新版不再提供 source preview.sh 形式的臨時 boos 函數，兼容檔案只顯示提示，不建立或修改任何 alias/function。舊 shell 已載入的預覽函數無法由遠端 GitHub 修改；重新登入 SSH 後使用永久 boos。保留明確的唯讀診斷與 Dry Run。

## dev.4 過渡
舊 dev.4 updater 不識別 RC 版本。退出所有 Toolkit 視窗並確認測試機快照後，下載上方安裝器，執行 `bash "$f" --migrate`。只有精確原 dev.4 安裝和既有 launcher/profile 符合才透過 Linux 原子交換切換；保留原 checkout（含舊快取）於 /opt/boos-vps-toolkit.pre-rc1。舊 preview checkout 不用遷移，使用新機安裝流程。若交換失敗原入口不受影響。此功能未在真正 root VPS 驗收。

## 更新與回滾
- 正常開啟自動查 GitHub develop；`boos upgrade` 手動更新；`boos --no-auto-update` 略過本次。
- `boos rollback` 回至前一個已校驗 Toolkit 版本，並暫停自動更新；手動 upgrade 恢復。只切換 Toolkit 版本，不回滾其他工具/設定。
- 若要還原整個 dev.4 基底（僅已遷移且備份仍在）：退出 Toolkit、確認快照後執行 `python3 -B /opt/boos-vps-toolkit/lib/install-local.py --restore-base`。RC 樹留下於 pre-rc1 路徑，不自動刪除。
- 正式版本號與 main 通道已設計、測試版本驗證與拒絕跨通道，但 main 尚未發布。尚無 stable 安裝網址可用。
- SHA256 manifest 並非獨立簽章；信任 GitHub repo 權限及 HTTPS。

## 功能邊界
Socat / DDNS：root 互動管理模式選擇 02 / 03（或無參數的 socat / ddns 指令）即代表安裝請求。原工具已裝直接進入；沒有任何舊設定線索才自動下載及安裝，不再要求輸入 INSTALL 或 YES。不會於開啟主選單時安裝。SSH、BBR、服務重啟等其他敏感操作仍保留原核准。
- 01 SSH Root：確認來源帳號、全部公鑰、後備 Console 後，使用固定原安裝腳本；會 reload SSH。
- 02 Socat：原 v1.2.1 launcher 完整性校驗後直接交回原工具；沒有舊設定才允許按需安裝。若上游改 launcher hash，停止轉接並提示使用原獨立入口待核對；不繞過校驗。
- 03 DDNS：現時只核實 dev.2，按需安裝空設定及獨立 timer；保留舊配置。正式 main 未發布。
- 04 BBR/fq：只改兩個 runtime sysctl，先備份，失敗嘗試還原，支援選單還原；拒絕覆蓋已存在備份，不動現有網卡 qdisc、不持久化。若中途變動／還原失敗需人工處理。
- 05 IP：唯讀。06 網絡測試：指定單一主機，IPv4/IPv6 四次 ping 或已安裝 iperf3 的 5 秒單流測速；分別限時 15 / 20 秒，需有目標授權。未裝工具不自動安裝。
- 07 CFPilot / 08 ANTI-CC：歷史原始碼或正式執行器仍未核實，僅唯讀。
- 09/10/11 Tailscale / Tunnel / Komari：已安裝且運行中的固定 systemd 服務可選擇確認後重啟（可能中斷連線）；不下載或自動配置。未發現原專用安裝器。
- 12 防火牆只讀，13 Toolkit 版本回滾及備份狀態（非所有系統資料），14 更新，15 新機規劃，16 唯讀安全盤點。
- 所有新增管理操作須 root 互動終端；不要在未確認的 VPS 使用。未完成實際雲端/ARM64/服務復原驗收，不承諾正式可用。
