# Toolkit NET-03 本地整合
沿用 NET-02 所核對的固定 GitHub develop 1.0.0-rc.1 本地快照（tree 7946450883064b467407fbb26a7d7a77daf8d9c2，並非聲稱當前最新）。stage-toolkit.py 只接受該份精確 manifest 的本地源碼目錄，複製到新隔離目錄，版本不一致、檔案修改、既有目標或 symlink 即拒絕。新增 vendor/network-optimizer-net03 及命名入口 net/network-optimizer，不占第17項。保留原 network-assessment 和所有既有選單、原工具、updater、VERSION、CHANNEL。檢查三份 Python 模組 SHA256，並重新建立隔離 manifest。
```bash
python3 -B integration/stage-toolkit.py /path/to/clean-toolkit-rc1 ./toolkit-net03-preview
bash ./toolkit-net03-preview/toolkit-menu net
bash ./toolkit-net03-preview/toolkit-menu net --version
bash ./toolkit-net03-preview/toolkit-menu net rollback-test
bash ./toolkit-net03-preview/boos --no-auto-update net --version
bash integration/check-toolkit.sh ./toolkit-net03-preview
```
勿執行此隔離副本的 install.sh、upgrade 或其他正式管理操作。沒有修改 GitHub main/develop，無部署。若現行 Toolkit 已更新或有 Node Encryption，要重新核對並獨立批准整合。此 overlay 不是正式發行版。
