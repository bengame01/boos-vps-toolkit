Ben’s Studio Network Optimizer v2.1 — Universal Assessment Edition

適用：Linux VPS（Debian、Ubuntu 等；其他 Linux 視現有工具而定）。不限制 hostname。
今版只做唯讀盤點及候選設定分析，唔係自動正式升級器。舊 NET-OPT-06 安裝包仍只適用日本 relay2，不能直接用在其他 VPS。

將 tar.gz 與同名 .sha256 上載至每部 VPS 的 /root，執行：
  cd /root
  sha256sum -c bens-network-optimizer-v2.1-universal.tar.gz.sha256 && tar -xzf bens-network-optimizer-v2.1-universal.tar.gz && cd bens-network-optimizer-v2.1-universal && sudo bash install.sh dry-run

可用命令：dry-run（預設）、inventory、help。不存在 trial 或 commit 模式。
檢查核心、BBR/fq、TCP buffers、網卡隊列、IPv4/IPv6 default route、TCP 計數及服務角色線索。識別符合已知簡單 Socat TCP4 轉發模式的 systemd 服務；64 KiB 只列為候選，不會改動。NAT 及真實角色不能靠此盤點確定。非 systemd 或缺少工具會限制輸出。

不安裝套件、不更改 sysctl、防火牆、SSH、Docker、XBoard、資料庫；不重啟服務；不主動測速或開端口。Docker 只執行唯讀 ps（如可用）。輸出可能含主機名稱、網卡及服務名稱，分享前可遮蓋。

下一步：逐台確認角色、實際 A/B 測速、原始備份及 SHA256、Dry Run、獨立 600 秒回滾，才建立該主機專用正式部署包。MAIN、SPARE、資料庫及未知角色維持唯讀。不要直接套用日本測試結果。

完整性 SHA256 不是數碼簽名。已做本機 Bash 語法、封裝和唯讀煙霧測試，未在你的 VPS 實機驗證。
