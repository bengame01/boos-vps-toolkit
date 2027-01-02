# NET-03 研究及決策依據
- Linux IP Sysctl 官方文件：https://docs.kernel.org/networking/ip-sysctl.html 。tcp_congestion_control 作用於新 TCP 連線，被動連線由 listener 繼承；先查可用算法，不自動載入 BBR。MTU probing=1 唔係把介面 MTU 變成 1280；係在識別 ICMP black hole 時啟用 probing。TCP autotuning 及 rmem/wmem 上限與記憶體和路徑 BDP 有關，不能按電訊商硬設通用數值。
- Linux net sysctl 官方文件：https://docs.kernel.org/admin-guide/sysctl/net.html 。default_qdisc 只係預設，多隊列及虛擬網卡可能有不同實際 qdisc；NET-03 fq 驗收要求讀取真實專用簡單根 qdisc，不修改 mq/noqueue。
- iperf3 參數文件：https://software.es.net/iperf/invoking.html 。NET-02 沿用固定目標速率及順反向測量，非峰值速率。
- 既有四網公開路由研究見 NET-01-RESEARCH.md；測量框架見 NET-02-RESEARCH.md。
- 設計不對四網預設最佳 BBR/MTU；各自按真實客戶端／時段校準。基線比較、候選評分及推薦門檻係未實地校準的工程性設計。
