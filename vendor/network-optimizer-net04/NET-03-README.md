# BOOS Network Optimizer v1.0.0-dev.3 — NET-03
2027-01-01 香港／中國時間 · 隔離驗收準備 · 不修改正式 VPS、GitHub 或網絡設定。
支援中國移動 CMCC、中國聯通 CUCC、中國電信 CTCC、中國廣電 CBN；IPv4-only、IPv6-only、雙棧。原 NET-01/02 功能保留，之前 snapshot 格式仍可唯讀預覽。預設不發送封包，不安裝依賴、不載入 kernel module、不改服務。NET-03 只讀、離線比較及記憶體模擬，沒有套用真實 sysctl/qdisc/MTU 的執行器。
## 快速檢查
```bash
sha256sum -c SHA256SUMS
python3 -B boos-network.py --version
python3 -B boos-network.py menu
python3 -B boos-network.py preflight --role probe
python3 -B boos-network.py preflight --role dut
python3 -B boos-network.py rollback-test
```
probe 係真正電訊商客戶端；DUT 係待驗收隔離 VPS。preflight 僅偵測本地依賴及列出人工核對項，不代表已授權／實測。庫內 examples 四網配置係文件示例 IP，不是真實地址。
## 真實測試準備
只有操作者已獨立確認並授權的非正式測試端才可主動測速。先複製適合的 examples/{CMCC,CUCC,CTCC,CBN}.json，改成己方授權的香港／日本等測試 IP、端口及 probe_id。無 IPv6 就填 null，反之亦然。固定家寬/5G、時段、測試端、輪數及候選順序；海外 VPS 嘅 ASN 不可當作中國客戶端的電訊商。
在 probe 預先準備 iproute2、iputils-ping、traceroute、iperf3；DUT 準備 iproute2/tc。已有受限來源 iperf3 server，不由本工具自動設置。兩邊時鐘同步。確認獨立 console、備份映像、測試專用介面及不含正式業務。
```bash
python3 -B boos-network.py session /private/CMCC.json
```
以上只預覽流量；只有 session 加 --execute --authorized 才主動測試，請參閱 NET-02-README.md。每方向 10 Mbps pacing、5s、同一單流，唔係峰值測速。ICMP echo 未回覆不等於應用丟包；UDP traceroute 未見目的地不等於斷線。
## A1 → B1 → B2 → A2 單項比較
在測試 DUT 上取得本地只讀設定，不變動任何系統值。把介面和 ID 換為你已確認的測試機：
```bash
python3 -B boos-network.py capture --dut TEST-VPS01 --iface TEST_IFACE --output baseline.json
python3 -B boos-network.py ab-plan baseline.json /private/CMCC.json --knob bbr --output plan.json
```
可接受 knob：bbr、fq、tcp-rmem、tcp-wmem、mtu-probing、link-mtu。每個實驗只允許一項狀態差異。rmem/wmem 候選需明確 --candidate "min default max"（上限 64 MiB）；link-mtu 需明確 --candidate 數字，允許 1280–9000（並不代表任一路徑都適用）。BBR 只接受已註冊算法，MTU probing 只比較 0 → 1；fq 要求專用介面之簡單 root qdisc 真正轉成 fq，不能只變 default_qdisc，不接受 mq/noqueue/多層 qdisc。現存值已符合就停止，不製造無差異測試。
每一階段由操作員另行使用經批准的實驗環境管理方式控制唯一候選（本程式沒有實際寫入命令）。A1 原設定、B1 候選、B2 同候選再測、A2 恢復原設定。每個階段：
1. DUT 上執行 capture 並用獨立檔案保存 pre；測試時間中不要做其他修改。
2. 已授權 probe 用同一 config 進行 `session CONFIG --execute --authorized --output REPORT.json`；實際測量流量必須經過 DUT 待測路徑，並記錄拓撲、源／目標方向及對端是否實際採用候選（BBR 特別核實新 TCP/socket，包括被動 listener）。
3. DUT 上再 capture 到另一個 post；用 pre/post/report 在本地記錄。三個檔案都需安全收集，避免上傳私有 IP。
```bash
python3 -B boos-network.py ab-record plan.json A1 A1-pre.json A1-post.json A1-report.json --output A1.json
# B1、B2、A2 同樣分別建立各自 record
python3 -B boos-network.py ab-compare plan.json A1.json B1.json B2.json A2.json --output result.json
```
A/B records 綁定 carrier/access/probe/session/候選 IP 及端口/輪數/順序、DUT/介面/boot/kernel；capture 前後一致，四場依序及最多 4 小時；有混入另一改動、對端改變路徑、缺資料、基線漂移便不給推薦。完整 SHA256 綁定檔案，只檢查完整性不是獨立認證或防止操作員偽造。確認實際資料通過 DUT 仍由人員負責。
評分：比較 A1、A2 均值和 B1、B2 均值，輸出各路徑 TCP median/p95、ICMP 非回應百分點、上下載及百分比差異。候選兩次均改善 median 至少 5% 且 >=1ms，或其中一方向均增益 >=10%，且無退化及基線漂移，先成為 REVIEW-CANDIDATE。候選 TCP 失敗、個別輪次速度下跌 >10%、延遲惡化 >10% 且超過 1ms 容差、ICMP 非回應增加 >2pp → RESTORE/REJECT。基線漂移與路由未驗證 → KEEP-BASELINE。所有門檻為暫定工程規則，沒有生產套用權限。A2 狀態相符是觀測到還原，不證明期間完全無變化。
## 推薦門檻校準
```bash
python3 -B boos-network.py calibrate baseline1.json baseline2.json baseline3.json baseline4.json baseline5.json
```
輸入 5–20 次同一已確認 carrier/probe/access/session/端點/輪數/順序且無時間重疊的 NET-02 原設定基線報告；需全候選符合 NET-02 資格。用相鄰場次 pairwise 分差變化之 p95，建議門檻 max(5, 2×p95)，三場連續同一勝者且超門檻才列為候選。資料不足、缺失、不穩或混合群組 → 不放寬規則、不套用。此工程啟發式尚不代表統計信心，需實測前瞻性驗證；不改原 NET-02 門檻。
## 回滾故障測試
`rollback-test` 僅使用記憶體字典：正常還原、第二項寫入失敗、讀回不一致、第三方並行變更、還原失敗。前兩項須完整回到原始值；後三項刻意產生不可確認還原，標示 conflict/restore_errors/false，不覆寫第三方未知狀態。所有 OS writes=0。實際 sysctl/qdisc/MTU 失敗回滾仍需已批准的隔離 VPS 與獨立控制台，不能稱實機驗收。
## Toolkit 相容
保留 `boos net` / `boos network-optimizer` 的本地整合方式。為避免與 Node Encryption 第17項衝突，NET-03 不預留數字編號。只測前次固定 RC1 本地源碼，不代表最新版兼容；詳見 integration/README.md。無 GitHub 修改。
## 驗收狀態
78 個程式測試、13 個本地 Toolkit 整合檢查 PASS；包括純 IPv4/IPv6 loopback TCP 以及 A/B/校準/回滾 fixture。環境欠 ping、traceroute、iperf3，netlink 部分權限受限；無已指定及可存取的隔離 VPS，未做四網真實跨境測速、系統實際寫入或核心回滾。真實結果未核實，不提供虛構速度或推薦。
