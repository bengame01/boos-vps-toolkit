# BOOS-ALL-01 GitHub 唯讀盤點 · 2027-01-01

GitHub 連接器列出 bengame01 可見 5 個 repo：bengame01（profile）、Boos-office365（非 VPS 工具）、以及如下 3 個 VPS repo。未對任何 repo 寫入。以下為讀取來源，非實際 VPS 版本。

| Repo | 檢查版本及 commit | 結果 |
|---|---|---|
| https://github.com/bengame01/bens-airport-socat-manager | main 2dfef88a34974fce624efeb2bacbe5c36cf0e7ce | README 與 install-dual.sh 均為 v1.2.1；GitHub Releases 專頁僅列 v1.0.0，勿混淆 |
| https://github.com/bengame01/boos-ddns-manager | main fb8a97d6e4ee6c669dd762b0a04a65469d4e5bf7 | 只有 README，未正式發布安裝程式 |
| https://github.com/bengame01/boos-ddns-manager/tree/develop | develop e3c5b0d8ec502e2a3ae2503da8e60f7535204060 | VERSION 1.0.0-dev.2，install.sh、upgrade.py、boos-ddns.sh、ddns.py、timer/service 存在 |
| https://github.com/bengame01/boos-ssh-root | main f161d1475b9ee11c69571b5088962ae0f5244745 | README v1.0.0，install.sh 存在；README 固定安裝 commit 071df9278fbc272aad79c800adc5832a16732f43 |

## 衝突核對
- Socat launcher blob 7d47ba96679745277303f17450dc3762897547b4。install-dual.sh blob abed3a8958283a112780ed06757c1ea46cd3c162，check_launcher 會拒絕 symlink、未知 boos、以及不同內容（cmp）；故絕對不能替換、建立 PATH 前置同名命令、或 export 同名 Bash function。
- Socat v1.2.1 取消原子選單 9（升級），正常啟動自動檢查； --no-auto-update 可阻止該次自動更新； --list 為原工具唯讀列表。固定索引 /etc/bens-socat-dual/relay-ids.v1。舊 TCP4 /usr/local/sbin/socat-manager 獨立。
- DDNS develop 安裝器不改 boos；版本升級只替換自身檔案，不改 timer 或配置；互動版啟動自動升級，dev 使用 develop，stable 使用 main。版本升級未實機驗證，舊 DDNS 不自動遷移。
- SSH 安裝器 v1.0.0 用 ubuntu/admin 來源帳號現有公鑰；有 reload SSH，無真正獨立 preflight 參數；不由本版呼叫。

## 其餘項目
歷史記錄有 Socat Extreme v2.0、Universal Network Optimizer v2.1、CFPilot、ANTI-CC、Komari、Tailscale、Cloudflare Tunnel、R66S、VPS audit。可見 GitHub repo 清單未發現它們的獨立 repo；歷史版本不等同現版本，原始碼及實機服務名未核對，僅提供候選診斷及預留功能。Mac SSD、電訊工具及 Office365 非本 VPS 工具包範圍。

# BOOS-ALL-02 · 2027-01-01 · 歷史套件實際核對
從個人已儲存檔案取出，未上傳任何歷史設定。來源檔均不修改。
| 源檔 | 核對結果 | dev.2 採用 |
|---|---|---|
| bens-network-optimizer-v2.1-universal.tar.gz | 外部 SHA256、內部 SHA256SUMS 一致；install.sh 僅 dry-run/inventory；讀 sysctl、網卡、服務角色 | 原樣內置，network-assessment 唯讀接入 |
| socat-extreme-v2.0-net-opt06.tar.gz | 外部 SHA256 一致；原始腳本含 systemctl restart、600 秒 rollback，專屬 relay2/jppro1 及特定前置 | 不接入寫入功能、不抽取端口清單 |
| Bens-Anti-CC-DDoS-v1.0.0-K22-Lab.zip | 外部 SHA256 一致；lab.py 只在符合隔離條件後做 loopback TCP/UDP、臨時計數、watchdog；不含正式防禦執行器 | 只保留 Fail2ban/核心診斷，唔啟動實驗室 |
| bens_vps_readonly_audit_v1.sh | 讀完整 shell 內容；預設 passive，--ping 有主動流量；原檔 SHA256 0707e21b5c5830a8330cb8475422a4321e496d5596caf41fae251fef7d5a04f0 | 內置副本，nstat -az 改 -asz 防止更新 nstat history；固定 --passive |
| BOOS-Remote-R66S-v1.0-No-Access-DryRun.zip | README、壓縮包成員已核對；procd 模板、WAF 示例及離線測試，屬 iStoreOS 專案 | 不套用 Debian/Ubuntu；Tunnel 狀態入口保留 |
| komari-theme-bens-airport-minimal-1.0.8.zip | 封裝成員盤點：dist UI/theme 資產，不是 VPS agent 安裝器；未完整審閱前端源碼 | 不自動安裝或覆蓋 Komari |
| CFPilot | 搜尋未找到現有原始碼套件 | 不猜測路徑或配置，不安裝 |
| Tailscale、Komari agent、Cloudflare Tunnel 通用 VPS 安裝器 | 未找到 BOOS 專用原始碼；R66S 是不同平台 | 保留唯讀服務狀態 |

## GitHub 固定來源核對
再次從已核實 commit 讀取原始檔，git hash-object 核對與 GitHub blob 完全一致：
- Socat launcher 7d47ba96679745277303f17450dc3762897547b4
- DDNS dev.2 launcher 136105b339804b0bd572c40515c25304dd4516bd
- SSH installer 7ff305578a327d3ab2b48c4d8407350b9ebc3b92

實際執行需要已批准的非生產測試機、root 互動終端及明確確認；程式確認文字不是機器身份辨識或隔離保證。原本自動升級行為交回工具：不修改 launcher，不強制關閉自動升級，不重寫設定。若後續上游升級改變 launcher hash，下一次轉接會拒絕並需重新核對，原本的獨立命令不受阻。

## 隔離結果
本地 scratch Debian 13 AMD64，無正式伺服器，mock executor 記錄精確 argv、退出狀態及 fixture SHA256。未執行真實 SSH 公鑰修改、原 Socat/DDNS 管理器或 updater。不宣稱 AWS/Oracle/ARM64 實機成功。唯讀整合工具已在 scratch 執行；netlink 權限不足的項目不可取得。未變更 GitHub 或正式 VPS。

# RC1 · 2027-01-01 · 發布閘門
- develop 由 dev.4 commit 782bb07777bad2cf127d445f57fd2b0d9186f5a4 演進；main 未更改。
- 重新檢查可見 GitHub 項目，未發現獨立 CFPilot、ANTI-CC、Network Optimizer 正式來源；DDNS main 尚無已核實正式安裝器。不可用未核實腳本代替。
- 版本比較及通道拒絕：dev < rc < stable，同時限制 develop 非 stable、main 只 stable；cache state 原子切換及前版回滾 hold；dev.4 基底需一次經驗證遷移。
- 86 項本機隔離檢查通過（31 regression + 19 bridge + 7 module + 12 operations + 17 Python）。含 mock sysctl 失敗回復、測速 argv、非互動阻擋、原子交換及回復、版本與通道拒絕、原 Socat launcher 保留。沒有執行真正 apt、systemctl restart、SSH reload、DNS 寫入或 sysctl 寫入。
- 正式發布閘門未通過：缺專用測試 VPS 身份與快照/Console 確認，未驗證 root/systemd/雲端/ARM64，DDNS 尚開發版，CFPilot/ANTI-CC、防火牆及整機備份/回復未齊。發 develop RC1，不可把 main 發布當作完成驗收。

# RC2 · 2027-01-01
Socat/DDNS 按需安裝確認更改為只接受大寫 YES。其他輸入、前後空白、直接 Enter 及 EOF 一律取消。94 項隔離檢查通過（原 86 + 8 確認分支）；未執行實際安裝，正式發布閘門不變。

# RC3 · 2027-01-01
依用戶最新指示，移除 Socat/DDNS 第二次安裝確認：在 root 互動管理模式，明確選取 02/03 即觸發缺少工具的按需安裝，成功後進入原選單。保留 root/systemd/TTY、舊配置及完整性校驗；不於選單開啟自動安裝，不因唯讀參數觸發安裝，安裝失敗不進入原工具。SSH、BBR、服務重啟等其他管理操作仍有確認。93 項隔離檢查通過（31+19+14+12+17），沒有在真實 VPS 安裝。正式發布閘門不變。

# RC4 · 2027-01-01
移除支援平台的重複提示，保留系統、架構、供應商線索及不支援／未知平台警告。沒有改動安裝、更新、回滾或其他工具行為。93 項隔離檢查通過；未轉正式版，未部署 VPS。

# RC5 · 2027-01-01
停用 preview.sh 臨時入口；保留兼容空操作檔案以免早期 updater 校驗中斷，但不再建立 boos 預覽 function，亦不改用戶自訂 alias/function。永久已安裝入口、明確 Dry Run、管理限制與原有設定均維持。94 項隔離檢查通過；舊 SSH shell 仍須重新登入清除舊函數，未刪除任何 VPS 檔案。

# v1.0.0 正式核心版 · 2027-01-01
用戶明確批准正式核心版及 main，未驗收項目繼續唯讀。保留最新 develop 第 17/18 項及 workflow，正式通道只接受 stable version/main。支持已核實 dev.4/RC1–RC5 基底原子遷移，與 pre-rc1 備份分離。正式選單只有 Socat 按需管理、Toolkit 更新/回滾；SSH/DDNS/BBR/測速/服務重啟等尚未實機驗收操作均不由正式核心選單執行。未知或不符平台只讀。121 項隔離檢查通過（37+19+14+12+20+19）。未主動部署任何 VPS；AWS/Oracle/ARM64 實機仍未獨立驗收。

# v1.0.1-dev.1 SSH Root · 2027-01-01
由正式 v1.0.0 main 的 32be361076fadf5b7dc5a9c3cedeb17aebe1be2c 衍生。新增第 01 項單一公鑰管理、root-only 備份、限時 systemd 回滾設計、新 SSH 連線人工確認及保守拒絕規則。未改動原有 SSH installer 或 Socat/DDNS；本分支 install.sh 僅 Dry Run，不部署。135 項隔離檢查通過（37+19+14+12+20+33），新增 14 個 SSH fixture 測試，實際 ssh-keygen 驗證合成測試公鑰；sshd、systemd、reload 及交易執行在暫存目錄使用 mock，未在實際 VPS 驗收。真實登入、transient timer/reboot、Match/Include 特殊配置仍待專用測試機驗收。保留 main/develop 不變。

# v1.0.1 正式發布候選 · 2027-01-01
用戶已確認獨立版 AWS Lightsail Debian 13 root 登入成功，並批准整合正式選單。保留 main 正式安裝器、main channel 和自動更新設計；01 僅在明確互動選擇及確認後修改 SSH。整合版實際雲端登入及 timer 尚未獨立驗收，不宣稱完成；未主動部署任何 VPS。

# v1.0.2 正式核心版 · 2027-01-02
按用戶要求接入第 03 項。Toolkit 基底 main 3b7ec6606aaa873cc5f905eba5d9509a0cb7a6b1；內置 DDNS develop 原始碼 e3c5b0d8ec502e2a3ae2503da8e60f7535204060（v1.0.0-dev.2），不修改 DDNS 自己的發布通道。上游 README 記錄 dev.1 韓國 AWS Debian 13 AMD64 dual-stack 查詢及兩個 timer 週期，無 DNS 修改；dev.2 升級為模擬測試。DDNS main 尚無正式安裝器，不宣稱 DDNS 本身已正式驗收。
已核對 launcher 及四個安裝檔的內容、root ownership、權限與路徑；已知 dev.2 直入原選單；未知舊檔阻擋覆蓋。新機明確選擇 03 後使用原版安裝器 Dry Run 及安裝，不再要求 YES/INSTALL；保留原獨立 updater、設定及 timer。若未來上游升級改變程式，需重新核對後才轉接；原獨立命令不變。
173 項本地隔離檢查（37+21+19+12+19+33+32）；沒有執行真實 DDNS 安裝、DNS PATCH、系統服務重啟或 VPS 部署。其餘尚未開放工具維持唯讀；Toolkit rollback 不修改 DDNS 自身設定及版本。

# v1.0.3 · 2027-01-02 · 永久 boos 入口
根因：原安裝器在子 shell 建立 profile.d 登入 function，現有 SSH 不會自動重新載入。新增 /usr/local/sbin/boos 獨立 root executable（標準 root PATH），不佔用原 Socat /usr/local/bin/boos，不覆蓋未知同名指令或原 profile。原版 Socat 安裝器 check_launcher 會拒絕 PATH 上其他 boos；經核對固定來源 2dfef88a34974fce624efeb2bacbe5c36cf0e7ce，在 Toolkit 的 Socat 子程序中只移除已核實且安全的自家 shim 目錄，其他未知同名入口檢查維持。舊正式版重新執行安裝器，只核對 base 與原入口並補永久指令，不改配置或版本快取；由 boos 自動升級。已有 shell 自訂 alias/function、不同 PATH 或已快取其他 boos 時不能從子 shell 強制改寫，保留 boos-toolkit。181 項隔離測試（37+21+20+12+19+40+32），含同一個 shell 安裝前後命令發現及原始碼碰撞保護；未實機部署。

# v1.0.4 · 2027-01-02 · 解除安裝 Toolkit
按用戶要求增加 19 及 boos uninstall。僅已安裝 root 互動管理，1 確認／0 取消，不輸入 YES 或 INSTALL。檢查現有 checkout、Toolkit 入口、更新鎖及 SSH 回滾交易；pending 或未知 SSH 交易、修改過的必要入口均停止。以 /opt 下同檔案系統原子移動保留 root-only checkout 及 Git 快取，備份已核實入口後移除；失敗盡量復原且不覆蓋未知指令。保留原 Socat、DDNS、SSH 配置、備份、服務及 .pre-stable；不涉及 apt 或 service stop/restart。198 項隔離測試（39+21+20+12+22+52+32）；未主動部署或在實機解除安裝。

# v1.0.5 · 2027-01-02 · 完全解除安裝
第19項名稱改為「19. 完全解除安裝」。按 1 確認後永久刪除已核實 Toolkit checkout、Git/版本快取及自身入口，並清除可核實的舊 .pre-stable、v1.0.4 removed-* 程式備份。不建立永久備份；先以私人同檔案系統臨時刪除區移動，開始永久刪除前若失敗可還原，開始刪除後若失敗明確報告可能殘留，不恢復破損 checkout。檢查 mountinfo（含 bind mount）、檔案系統邊界及 symlink-safe rmtree；未知舊備份、修改過的必要入口、更新鎖與待回滾 SSH 交易保護不變。原 Socat/DDNS/SSH 設定、SSH 回滾記錄及服務不刪除不重啟。205 項隔離測試（39+21+20+12+22+59+32），未實機剷除或部署 VPS。

# v1.0.6 · 選單返回與退出
Toolkit 自身互動選單分開 0（返回）及 00（退出）；SSH Root、版本回滾、解除安裝及唯讀結果畫面支援兩種操作。保留獨立 Socat/DDNS 原選單及服務，不修改上游。
本次隔離驗收：212 項（39+21+20+12+22+66+32）；包含 PTY 退出鍵及確認畫面退出不執行變更。未修改正式 VPS 或上游工具，未實機驗收。

# v1.0.7 · 內置 Socat

內置 Socat v1.2.3 經 SHA256、archive 校驗及 Dry Run 安裝。已有中轉僅升級管理器，拒絕未知版本，非互動／列表／no-auto-update 不升級；不重啟中轉。

# v1.0.8 · 04 BBR/fq 管理
基於當前 main v1.0.7 7056c4891530e2c70a6912679cd671aa83aadb1a，保留 v1.0.6 導航與 v1.0.7 內置 Socat 1.2.3。第04項加入獨立 root 互動管理、兩個核心預設值回讀、必要時 modprobe tcp_bbr、永久自家設定檔、衝突檢查、原 runtime 快照、promotion 與回滾；不改既有介面 qdisc、不執行 sysctl --system、不重啟服務、不自動配置。未知舊 BBR 快照阻止變更；未完成 BBR 交易阻止卸載，已套用網絡設定及回滾記錄保留。回滾不卸載模組。實際 kernel、開機持久化、雲端及 ARM64 實機待驗證。239 項隔離檢查（39+21+22+12+22+91+32），未部署 VPS。
- v1.0.8 追加：主選單 0 直接退出至 SSH（保留 00 兼容），子選單 0 返回／00 退出不變。240 項隔離檢查，新增 PTY 主選單兩種退出鍵驗證。
