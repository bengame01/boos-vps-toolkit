# NET-01 研究及整合設計
## 公開資料核對（2027-01-01）
| 電訊商 | 公開可核對的 ASN 例子 | 測試策略 |
|---|---|---|
| 中國移動 | AS9808、廣東 AS56040、CMI AS58453、四川 IDC AS139080 | 你的東莞移動家寬作真實客戶探針，香港 CMI/HKT1/HKT2 及日本候選入口分開雙向測試 |
| 中國聯通 | AS4837、AS9929、AS10099、AS138421 | 普通與高品質承載網分别測，注意回程、晚間和區域差異 |
| 中國電信 | AS4134 ChinaNet、AS4809 CN2、AS23764 CTGNet | 比較 163/CN2/CTGNet，GT/GIA 不能只用 AS4809 判斷 |
| 中國廣電 | AS146788、AS146838、AS131526、AS59084、AS131506 | 固網、5G 分開；共享移動的無線接入不等於同核心網或固定路由。原有廣電中轉只觀察，不改 ANTI-CC |
ASN 是部分樣本，不是完整 IP 數據庫或保證路線。AS139080 與 AS138421 並非廣電。
來源：
- CMI peering policy（AS58453）：https://www.cmi.chinamobile.com/pdf/zaqxwwtgblephes/Peering_Policy_For_External.pdf
- 廣東移動： https://bgp.he.net/AS56040
- 聯通官方 AS4837、AS9929： https://kr.chinaunicomglobal.com/products-dia.php
- 電信官方產品說明： https://www.chinatelecomasiapacific.com/wp-content/uploads/2021/11/2-China-Telecom-x-GIS.pdf
- 中國移動官方廣電共建公告（各自核心網）： https://www.chinamobileltd.com/tc/file/view.php?id=242502
- 廣電 ASN 公開觀測： https://bgp.he.net/AS146838；https://bgp.he.net/AS131526；https://bgp.he.net/AS59084；https://bgp.he.net/AS131506
- ASN 反例： https://bgp.tools/as/139080；https://bgp.tools/as/138421
- RIPEstat origin ASN 查詢：https://stat.ripe.net/docs/data-api/api-endpoints/network-info （商業使用須先聯絡及確認條款 https://m.stat.ripe.net/docs/getting-started/what-is-ripestat）
- Linux TCP： https://docs.kernel.org/networking/ip-sysctl.html
- iperf3 參數： https://software.es.net/iperf/invoking.html
## GitHub 唯讀核對
- Toolkit main tree 5bf662910d026578bc54e4d8f004b0924e7b685f 只見 README；develop tree 782bb07777bad2cf127d445f57fd2b0d9186f5a4、VERSION 1.0.0-dev.4。檢查 README、toolkit-menu、vendor/network-optimizer/install.sh、updater.py、lib/bridge.sh。原 `boos network-assessment` 只執行 v2.1 read-only 評估。保留原命令。
- https://github.com/bengame01/boos-vps-toolkit/tree/develop
- Socat main README blob 234e80e031d922f34ea12385ed7dc0e1468d5ec7 顯示 v1.2.1、IPv4/IPv6/dual、固定編號、原始 launcher、互動啟動自動更新；只查看可使用 `boos socat --list`。未執行，未讀使用者伺服器配置。https://github.com/bengame01/bens-airport-socat-manager
- ANTI-CC：Toolkit develop 選單 08 只查 fail2ban 及 tcp_syncookies，K22 註明隔離實驗室。已列出可見 repositories，獨立 boos-anti-cc README 返回 404。實際 LEVEL 0 配置及獨立原始碼未核對。
## 優化設計
1. 同一客戶端網絡對同一測試端做 IPv4、IPv6（可用哪種做哪種）；不同 ISP／省份／5G 與家寬分開。
2. 去回程分開採集，實際 DNS A/AAAA、TCP 成功率、RTT、p95、ICMP loss（獨立測）、iperf3 upload/download、TCP retransmission、PMTU。路由跳點不回 ICMP 不能單憑此認定丟包。
3. 對比晚間及非晚間，建議每組至少三輪；不比較不同時段和不同負載的單次數據。初步原型只做 TCP/iperf3，路由和 PMTU 實測工具待 NET-02。
4. BBR（僅已註冊算法）、fq（先確認 qdisc 支援，現有介面可能使用 mq/fq_codel 等）及 tcp_mtu_probing=1（黑洞探測）是三個單項 A/B 候選，非必做。BBR 影響新 TCP 流，default_qdisc 不等同更換現有介面。IPv6 TCP 同樣使用相關 TCP 全局參數；不修改 IPv6 開關。
5. BDP=實測頻寬(bit/s)×RTT(s)/8；先測 CPU、記憶體、TCP autotune 及 Socat 分段 TCP 的兩個方向。預設保留 buffers、不固定 64KiB；不把 BDP 直接等同 sysctl 最大值。PMTU 確認後才考慮逐介面／逐路徑調整，不全局硬設 1280/1400/1500。SYN backlog、防火牆、conntrack、ANTI-CC 由原管理器負責。
6. 可用性優先，無可靠數據維持原路線；原型比較延遲差距低於 5ms 不推薦切換（暫定工程 threshold，待測量校準）。正式連續測量須設滯後、冷卻及手動鎖定；不修改 Socat 固定編號、原 TCP 端口或 V2bX。
## 整合及安全設計（尚未實裝）
- 新獨立模組 `boos network-optimizer` 或 `boos net`；原 `boos network-assessment` 完整保留。下一版由 Toolkit 固定版本 bundle 呼叫，預設只讀。
- 盤點 Socat 狀態和端口時使用已核實的原 launcher --list 或唯讀 systemd 候選資訊，禁止觸發原互動 auto-upgrade；未核實 launcher 不執行。避免在報告曝光私有目的地。
- ANTI-CC 只讀取相容性診斷；保留現有 LEVEL 0、白名單及防護 sysctl；有衝突停止。未驗證獨立 API，不直接整合修改。
- 試驗套用另外批准：限定非生產 VPS，記錄之後逐項調整；原值、配置檔 ownership、qdisc/interface 狀態及測試結果存私人備份；啟用前驗證管理通道；設定變動或併發寫入即停止，失敗回滾；不可宣稱能處理斷電/SIGKILL 即時回滾。正式設置必須另審。
- 自動更新沿用 Toolkit develop updater 的版本鎖定、manifest、隔離 cache、完整性及回滾機制；單獨版本啟動預設只讀，開發渠道不推正式 main。後續審查簽章／信任根、downgrade 防護、原子切換、自測失敗保留舊版及明示 no-auto-update。沒有下載或安裝更新的代碼在此原型啟用。同源 SHA256 不是獨立認證。
