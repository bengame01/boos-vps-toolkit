# BOOS ANTI-CC v1.0.0-dev.1

## 範圍
開發日期 2027-01-01 (UTC+8)。Toolkit 基底 develop dev.4，Socat v1.2.1。
GitHub 此帳號未發現獨立 ANTI-CC repo。舊 K20 全網復驗為 LEVEL 0 / HOLD，
K22 為隔離實驗室；舊配置、私人端口、IP、備份和服務不遷移。
此版本是規則及管理流程的 preview，**不是已運作的防護系統**。

## 選單及執行
- Toolkit 08 或 `bash ./boos anti-cc`（互動選單；非互動只顯示狀態）。
- `python3 -B modules/anti-cc/manager.py dry-run`：輸出 nft 計劃，不寫配置、不執行 nft。
- `python3 -B modules/anti-cc/manager.py stats`：主機 TCP 累計快照、Fail2ban 狀態（非攻擊判定）。
- `python3 -B modules/anti-cc/manager.py lab-check`：若 nft、unshare、權限齊備，在全新短暫 net namespace 只執行 nft -c；不套用、不連到主機既有 namespace、不回退至 host。
- 預設狀態位於 ~/.local/state/boos-anti-cc-dev；可用 --state-dir /private/path 選擇測試路徑。
- 只有互動修改／備份才建立私人目錄，state.json 權限 0600；最多 20 個歷史快照，自動備份後原子寫入，失敗保留舊檔；回滾只改預覽配置。
- whitelist 優先於手動封鎖及 rate limit；手動封鎖只接受單 IP，不接受整網段。
- Socat 自動識別使用 ss -H -ltnp，只選進程全部為 socat 的 TCP 監聽；其他服務共用同一端口、無進程權限、22 及 38443 一律不選。請人工排除所有自訂管理 TCP 端口。
- 不偷讀 Socat 目的地、設定或固定編號，不修改 Fail2ban。VLESS REALITY TCP 目前只覆蓋 Socat 中轉 TCP 入口（直接 V2bX/Xray 端口非自動候選）。

## 五級候選門檻（未實機校準）
| LEVEL | 作用 | 每來源 IP + 目的 TCP 端口 SYN/秒 | burst |
|---|---|---:|---:|
| 0 | 監測規則預覽，不封鎖 | 無 | 無 |
| 1 | 輕度 | 120 | 240 |
| 2 | 標準 | 60 | 120 |
| 3 | 強力 | 30 | 60 |
| 4 | 緊急，手動選擇 | 15 | 30 |

僅生成 inet 表 boos_anti_cc_lab、input policy accept；只跳入已選 TCP SYN 端口，
loopback、已建立及 related 流量不進入防護鏈。IPv4 / IPv6 各自 4096 動態項目、
60 秒 timeout；超速 SYN 才 drop，沒有持久自動 ban；停用及 LEVEL 0 無 drop。
此門檻不是 HTTP CC 分析或生產推薦值。共用 NAT、重傳或大量用戶同時重連可能誤傷；
大規模 DDoS 超出 VPS 頻寬，需要供應商上游清洗。現階段僅快照及規則計數器計劃，無持續監控、實際攻擊紀錄或自動升級防護級別。
官方 nftables 語法參考：https://wiki.nftables.org/wiki-nftables/index.php/Meters
及 https://netfilter.org/projects/nftables/manpage.html

## 自動程式更新
使用原 Toolkit 經核實 SHA256 manifest、Git 祖先關係及更高版本驗證的 updater。
feature 只追蹤 feature/anti-cc-dev1，獨立快取；正常互動開啟主選單自動檢查，
--no-auto-update 可跳過，離線或校驗失敗保留原版本。
同源 SHA256 不是獨立簽名。配置位於 repo/cache 之外；不更新防火牆或舊工具。
feature 禁止永久安裝，無正式安裝器、服務或 timer。
現有 develop 和 main 未變；不把 feature 合併到自動更新中的 develop。

## 驗收及限制
本機測試覆蓋五級渲染、雙棧、僅初始 SYN、白名單優先、禁用、端口識別、非法值、備份及回滾、
原子寫入失敗、symlink、權限、最大歷史數、隔離檢查命令及失敗無 host fallback。
測試使用合成 IP 與端口、fixture，不使用真實節點配置或流量。
本機驗收：31 Toolkit 選單／語法、19 bridge、7 module、5 install、8 updater、22 ANTI-CC，共 92 項通過。
目前環境缺 nft 且 unshare 禁止，不能確認核心語法、實際封包行為、CGNAT誤傷率或吞吐量。
下一階段必須在獨立已批准測試機驗收 nft -c、隔離 namespace 小流量雙棧連線與舊服務相容性；
再另行批准正式部署、自動監測、規則回滾和持久化服務。此階段不部署、不安裝依賴、不改 main/develop。
