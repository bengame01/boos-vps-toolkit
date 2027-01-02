# BOOS VPS Toolkit Extreme v1.0.8 — 正式核心版

## SSH Root（01）
獨立 BOOS SSH Root v1.0.0 已由用戶確認 AWS Lightsail Debian 13 登入成功。整合版採用不同、較保守的實作；實際 Oracle/AWS 整合測試仍未獨立完成，請先在測試機使用。

01 SSH Root：在 root 互動管理模式中，自動盤點 admin / ubuntu 公鑰，只提供無額外限制、OpenSSH 可驗證的公鑰指紋選擇，**不複製全部公鑰、不讀取私鑰、不新增密碼**。已有 root 設定不覆蓋；遇到非標準路徑、權限、符號連結、自訂認證或存在未核實舊 key 時拒絕改動。Root 公鑰登入已啟用時只新增一把已選 key，不 reload；如 Root 登入原本為 no 且沒有未知舊 key，嘗試建立獨立 drop-in，驗證 sshd 生效設定後 reload（不 restart）。原主 sshd_config、來源帳號、防火牆及 SSH port 不修改。

明確選擇並確認後，先保存 root-only 交易快照，再安排 5 分鐘 systemd transient timer，然後才寫入。失敗嘗試自動還原。需保留原 SSH 及雲端 Console，從另一條直接 root SSH 連線進入 01→2 確認；確認不代表機器能識別實際使用的私鑰。超時嘗試回滾，不覆蓋其他管理員後續修改。01→3 手動回滾最後一筆交易。已有確認交易需先回滾才可追加第二筆（本版只保留單筆記錄）。備份位置 /var/lib/boos-toolkit-ssh-root。重啟主機可能中斷 transient timer；真正 sshd/systemd reload、雲端實際登入及受限 Match/Include 配置尚未實機驗收。

## 安裝及更新

正式發布通道：main。支援的目標平台為 Debian 12+ / Ubuntu 22.04+、AMD64 / ARM64。已通過本機隔離測試；雲端 VPS 全平台與所有工具並未實機驗收。首次操作建議保留 Console 及快照。

## 一鍵安裝／由已核實開發版遷移

以 root 執行，下載 GitHub main 的安裝器（可先檢閱下載的文件）：

```bash
f=$(mktemp) && wget -qO "$f" https://raw.githubusercontent.com/bengame01/boos-vps-toolkit/main/install.sh && bash "$f" --stable
```

安裝完成，在標準 root PATH 的現有 SSH 終端直接輸入：

```bash
boos
```

正式安裝器建立獨立的 `/usr/local/sbin/boos`，不佔用 Socat 的 `/usr/local/bin/boos`；Socat 原管理器及安裝器的子程序 PATH 只移除已核實 Toolkit shim 的目錄，維持上游同名檢查；保持原有 Bash login 入口。有未知同名系統指令時不覆蓋；已有 alias/function、快取舊指令或非標準 PATH 的現有 shell 可能需重新登入或用 `boos-toolkit`。舊正式版可重跑本安裝命令，只校驗原 checkout 並補永久入口，再輸入 boos 更新；不覆蓋原版或設定。單獨舊版 upgrade 不會新增系統入口。舊預覽入口已停用。未安裝工具不會在進入主選單時自動安裝。

安裝器只補缺少的 Git/Python3/curl/CA，並驗證 main 的版本、SHA256 manifest 及預定檔案。若目標路徑已有已核實 dev.4 或 RC1–RC5 基底，使用 Linux 原子交換遷移，舊 checkout（包括快取）保留於 `/opt/boos-vps-toolkit.pre-stable`；未知、改動過的入口或未核實基底一律拒絕。先退出所有舊 Toolkit 選單及保留快照。已安裝正式版的程式更新請用 `boos upgrade`；缺永久入口時可重跑安裝器修復。

## 選單退出方式

- Toolkit 主選單：`00` 完全退出至 Linux SSH 終端；`0` 留在主選單。
- Toolkit 自身子選單及確認畫面：`0` 返回主選單、`00` 完全退出；唯讀結果畫面亦可直接按 Enter 返回。
- Ctrl+C 在互動 Toolkit 退出；正在執行的操作仍遵循原有回滾或錯誤處理。Socat/DDNS 為獨立上游原選單，不攔截其輸入；原工具退出後返回 Toolkit，Ctrl+C 可直接退出 Toolkit（正常終端前景進程群組）。
- 不修改 Socat/DDNS 自身的退出鍵、安裝器、更新來源及服務。

## 管理與自動更新

- 02 Socat：已安裝且通過固定 launcher 完整性及路徑檢查，直接進入原工具；完全無舊設定線索才使用內置已核對 Socat v1.2.3 安裝器，驗證 SHA256、內嵌 archive 及 Dry Run 後按需安裝；已安裝的已知舊版在進入 02 時可從內置版本升級，保留原本上游獨立自動更新，成功後開啟原選單。不要求輸入 YES 或 INSTALL。保留原有規則編號、設定及上游自動更新；未知 launcher 或舊設定阻擋覆蓋，需人工核對。安裝可能增加必要依賴及原工具服務。
- 03 DDNS：內置原版 [v1.0.0-dev.2](https://github.com/bengame01/boos-ddns-manager/tree/e3c5b0d8ec502e2a3ae2503da8e60f7535204060)。已安裝且程式及 launcher 與核對版本相符時直接進入原選單；完全無舊安裝線索時，選擇 03 會先 Dry Run 再按需安裝（不需輸入 YES 或 INSTALL）。安裝只建立空設定及獨立 timer，不新增 DNS 記錄；需自行設定域名及 Token。舊版或未知／已改動程式不覆蓋，仍可使用原獨立入口。原本 DNS 定時更新及軟件 develop 自動更新保留；若上游更新改變已核對程式，Toolkit 會拒絕轉接直到重新核對。DDNS 本身仍屬開發版，實際 DNS 寫入、升級及重啟恢復未驗收。
- 04 BBR/fq：選擇即時或永久啟用，明確數字確認後先備份兩個 runtime 核心預設值；核心不支援時按需嘗試載入 tcp_bbr，失敗停止。永久設定只新增自家 sysctl.d / modules-load.d 文件，已存在匹配的配置不重複建立；衝突或未知文件不覆蓋。讀回驗證、失敗回復、手動原值還原與 journal 保護。不改現有網卡 qdisc、不重啟、不保證現有連線提速。若核心模組已載入，回滾不卸載模組。備份 /var/lib/boos-toolkit-bbr；卸載 Toolkit 保留網絡設定與回滾記錄，需先經 04 還原才取消設定。永久開機驗證仍待實機。
- 正常 root 互動 Bash 輸入 `boos` 會自動檢查 main，只接受正式版本及向前 Git 歷史；失敗保留已驗證版本。
- `boos upgrade` 手動更新；`boos rollback` 返回前一個已驗證正式版本並暫停自動更新，手動 upgrade 恢復。未有上一個正式更新時無版本可回滾。兩者只管理 Toolkit 版本。
- `boos --version` 查看版本；`boos --no-auto-update` 跳過本次自動更新；`boos --dry-run` 唯讀盤點。
- 由已核實開發版遷移後，如需要返回原基底，退出 Toolkit 再以 root 執行 `python3 -B /opt/boos-vps-toolkit/lib/install-local.py --restore-base`；只交換校驗過的舊基底，保留正式樹於 pre-stable。此操作返回開發通道，不會回滾 Socat/DDNS/系統設定。
- SHA256 manifest 並非獨立數碼簽章；信任 GitHub repo 權限及 HTTPS。管理操作只適用 root、互動終端及支援系統。

## 完全解除安裝 Toolkit

選擇 19，或者執行 `boos uninstall`，在 root 互動終端輸入數字 1 確認（0 取消）。先退出其他 Toolkit 選單。永久刪除已核實 Toolkit 入口、整個 checkout（包括版本及 Git 快取），以及能核實屬於 Toolkit 的既有 .pre-stable 和 removed-* 備份。成功後不保留 Toolkit 程式備份；不能由 Toolkit 回滾。未知／改動過的舊備份或同名指令會保留並列出。若發現掛載點、既有更新鎖或未完成 SSH／BBR 交易，拒絕剷除。刪除前暫時移入同檔案系統私人目錄；如實際刪除失敗，報告殘留路徑，不宣稱成功。不刪除原 Socat、DDNS、SSH 公鑰、BBR 網絡設定及回滾記錄、其他依賴或服務；不重啟。若 SSH 回滾交易仍待確認或入口被自行修改，拒絕解除安裝。原 Socat /usr/local/bin/boos 不變；重新登入以清除舊 shell function，若需要可重新使用正式安裝器安裝 Toolkit。

## 功能範圍（正式核心版）

| 編號 | 功能 | 模式 |
|---|---|---|
| 01 | SSH / ROOT | 明確確認後選擇單把公鑰、限時及手動回滾 |
| 02 | Socat 中轉管理 | 按需安裝、原選單 |
| 03 | DDNS | 已核對 dev.2 原選單／按需安裝；舊版保護 |
| 04 | BBR/fq | 即時／永久設定、狀態、還原 |
| 05–06 | IPv4/IPv6、測速工具 | 唯讀 |
| 07–12 | CFPilot、ANTI-CC、Tailscale、Cloudflare Tunnel、Komari、防火牆 | 唯讀 |
| 13–14 | Toolkit 版本回滾、更新 | 管理 Toolkit 自身 |
| 15–18 | 新機規劃、安全檢查、Node Encryption、Network Optimizer | 唯讀 |
| 19 | 完全解除安裝 | 永久移除已核實 Toolkit 程式及備份，保留原工具 |

除 01、02、03、04 及 Toolkit 自身外，其他開發中模組的管理與變更操作不會由正式核心選單執行。未宣稱所有 VPS 實機驗收；不主動部署任何 VPS、不在啟動或升級時自動配置 SSH、DNS、防火牆、節點或網絡優化。
