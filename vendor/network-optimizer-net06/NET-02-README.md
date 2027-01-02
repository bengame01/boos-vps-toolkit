# BOOS Network Optimizer v1.0.0-dev.2 — NET-02
2027-01-01 香港／中國時間 · 本地隔離實驗版 · 不安裝、不部署、不切換路由。
支援中國移動 CMCC、中國聯通 CUCC、中國電信 CTCC、中國廣電 CBN，及 UNKNOWN。純 IPv4、純 IPv6、雙棧均可；IPv6 不強制。
## 1. 預覽（預設不發送流量）
需 Python 3.9+，建議 Debian 12+/Ubuntu 22.04+。不自動安裝依賴或更新。
```bash
sha256sum -c SHA256SUMS
python3 -B boos-network.py --version
python3 -B boos-network.py menu
python3 -B boos-network.py profiles
python3 -B boos-network.py inventory
python3 -B boos-network.py session examples/CMCC.json
python3 -B boos-network.py session examples/CUCC.json
python3 -B boos-network.py session examples/CTCC.json
python3 -B boos-network.py session examples/CBN.json
```
範例中 IP 都係文件示例地址，不是實際 VPS。先複製例子到私人配置檔，更換成已獲授權的隔離測試端實際 IP；設定 carrier、probe_id、access(home/mobile/vps/other)、session(peak/offpeak/other)、rounds(3–5)。每個候選至少一個 v4/v6 地址，沒有的族填 null，最多 4 個候選、6 條地址族路徑。不接受 hostname，避免同一次測試因 DNS 變化指向不同地址。
## 2. 電訊商識別與實際測量
必須在實際電訊商客戶端網絡上執行（海外 VPS 出口 IP 不代表中國客戶電訊商）。carrier 為操作者確認的標籤／來源，不代表已自動驗證；可先用 dev.1 保留的 ASN 查詢：
```bash
python3 -B boos-network.py identify --asn 56040
python3 -B boos-network.py identify --ip YOUR_SOURCE_IP --prefix-table YOUR_AUTHORIZED_BGP_TABLE
```
ASN/prefix 是起源網絡線索，不是 SIM 品牌，不上傳 IP；完整資料表由操作者合規提供。混合／未知結果返回 UNKNOWN。
在已批准的非正式、隔離測試端預裝 Linux iproute2、iputils-ping、traceroute、iperf3；iptables/firewall 等由操作者自行管理。iperf3 server 預先已授權並準備好，不能在本工具中自動開放端口。建議專用測試端、限制測試來源及服務速率。
```bash
python3 -B boos-network.py session MY_PRIVATE_CONFIG.json
python3 -B boos-network.py session MY_PRIVATE_CONFIG.json --execute --authorized --output MY_PRIVATE_REPORT.json
python3 -B boos-network.py compare MY_PRIVATE_REPORT.json
```
--execute 及 --authorized 必須同時給出才會進行會話主動測試。輸出私人 JSON 為新建 0600 檔，不覆寫。報告可含路由跳點、來源及目的 IP；不要公開上傳。
測量：
- 每條路徑一次 ip route get（唯讀本地選路）及 UDP traceroute（24 hops 最大、每跳一次、數字地址、不做反向解析），記錄可見跳點及是否見到目的地。不推測回程、不把星號當實際丟包。
- 每輪 5 次 TCP 接續，median 及 p95（只有 5 筆時 p95 為近似最慢樣本），獨立 5 次 ICMP echo；ICMP 無回應與 TCP 失敗分開，不等同應用數據丟包。
- 每輪 TCP iperf3 單流，順向及 reverse 各 5 秒、目標 pacing 10 Mbps；收端吞吐。不是最大頻寬或硬流量上限。預覽顯示估計 payload MB，不含控制流/重傳/額外開銷。
- 輪間交錯並輪轉候選起點，不併發發流；單個 subprocess timeout，完整會話可能需數分鐘。缺依賴、權限受限或格式未知返回 unavailable，不用零填補。
## 3. 智能推薦（本場次，不跨電訊商比較）
同一探針、同一 carrier/access/session、同一輪數、固定速率；每一份報告獨立重算，不混合來源。
候選需：全部 TCP handshake 成功；三輪以上完整 ICMP；ICMP echo 非回應率 <=5%；上、下行各自 median >=8 Mbps（目標 10 Mbps）。
分數：TCP median ms + 0.25×各輪最差 p95 + 5×ICMP 非回應率百分點 + 10×兩方向 (10-min(速率,10)) 之和，越低越好。至少兩條達標路徑、分差 >=5 才推薦；其他保留原線路。UNKNOWN 不作電訊商推薦。所有門檻係 dev.2 工程預設，未經實際四網校準；ICMP 被限制時可能不推薦正常 TCP。路由只作觀察證據，未納入分數；不從 BGP 路徑名稱猜速度。
比較多份報告：
```bash
python3 -B boos-network.py compare CMCC_REPORT.json CUCC_REPORT.json CTCC_REPORT.json CBN_REPORT.json
```
每個探針建議分開早晚場次。reverse iperf 表示數據傳送方向，不等同探測反向 AS path，實際返程須另一端独立 trace。現時不自動切線，也不更改 Socat 設定。
## 4. 原 NET-01 功能保持
```bash
python3 -B boos-network.py plan --carrier CBN --snapshot ./snapshot.json
python3 -B boos-network.py rollback-preview ./snapshot.json --simulate-applied
python3 -B boos-network.py update-preview .
```
BBR/fq/MTU 仍只產生建議；快照與回滾預覽兼容 dev.1。版本檢查離線，未實裝自動更新。個別 probe/speed 舊命令仍須 --authorized；建議實測使用新 session。
## 5. Toolkit 本地整合
參照 integration/README.md。使用最新 RC1 的本地、完整且通過 SHA256 的潔淨副本，不修改 GitHub 或正式安裝。新增 17 號入口與 aliases net/network-optimizer，原 network-assessment、01–16 及原有其他模組保留。
## 6. 測試與限制
```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
45 項程式測試 PASS（含實際純 IPv4/IPv6 loopback TCP、雙族會話 TCP、測速/ICMP/traceroute fixture、版本及快照兼容），12 項 Toolkit 本地整合檢查 PASS。執行環境未安裝 ping/traceroute/iperf3，相關解析與組合測試為 fixture，不是實際封包或吞吐驗收；netlink 限制令舊評估部分資料不可讀。未在中國四網執行實測，不提供虛構延遲或速度。詳見 TEST-RESULTS.txt。
