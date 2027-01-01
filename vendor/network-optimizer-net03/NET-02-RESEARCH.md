# NET-02 研究及測量原則
參考 NET-01-RESEARCH.md 的公開電訊商 ASN 與路由資料。新增 Linux 工具參數核對：
- iperf3 官方：https://software.es.net/iperf/invoking.html 測試 TCP 單 stream，限目標 bitrate 及秒數，-R 是對端發送數據。
- Linux traceroute：https://www.man7.org/linux/man-pages/man8/traceroute.8%40%40traceroute.html 支援 -4/-6、-n、-m、-q、-N、-w；採用 UDP 默認探測，不認定各跳無響應為應用丟包。
- iputils ping：使用 Linux -4/-6、-n、-c、-i、-W、-w；特定工具版本/權限未實機驗收，只解析常見英文 summary。
計劃：東莞中國移動家寬、聯通實際客戶端、電信實際客戶端、廣電固定寬頻／5G 分開；香港 HKT1/HKT2 與日本 SoftBank 候選地址由操作者核准提供。每網分日/夜，測試 VPS 不代替真正客戶端。任何一組缺乏網絡、測試端授權或工具依賴均標未驗證。
