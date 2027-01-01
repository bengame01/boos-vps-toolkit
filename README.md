# BOOS VPS Toolkit Extreme v1.0.0 — 正式核心版

正式發布通道：main。支援的目標平台為 Debian 12+ / Ubuntu 22.04+、AMD64 / ARM64。已通過本機隔離測試；雲端 VPS 全平台與所有工具並未實機驗收。首次操作建議保留 Console 及快照。

## 一鍵安裝／由已核實開發版遷移

以 root 執行，下載 GitHub main 的安裝器（可先檢閱下載的文件）：

```bash
f=$(mktemp) && wget -qO "$f" https://raw.githubusercontent.com/bengame01/boos-vps-toolkit/main/install.sh && bash "$f" --stable
```

安裝完成，重新登入 Bash SSH 後只需輸入：

```bash
boos
```

現有 SSH session 可用 `boos-toolkit`。永久 Bash login 入口不覆蓋 /usr/local/bin/boos、已有自訂 alias/function。舊預覽入口已停用；舊 session 需重新登入。未安裝工具不會在進入主選單時自動安裝。

安裝器只補缺少的 Git/Python3/curl/CA，並驗證 main 的版本、SHA256 manifest 及預定檔案。若目標路徑已有已核實 dev.4 或 RC1–RC5 基底，使用 Linux 原子交換遷移，舊 checkout（包括快取）保留於 `/opt/boos-vps-toolkit.pre-stable`；未知、改動過的入口或未核實基底一律拒絕。先退出所有舊 Toolkit 選單及保留快照。已安裝正式版請用 `boos upgrade`，不需重新安裝。

## 管理與自動更新

- 02 Socat：已安裝且通過固定 launcher 完整性及路徑檢查，直接進入原工具；完全無舊設定線索才下載固定 upstream v1.2.1 安裝器，驗證 SHA256、Dry Run 後按需安裝，成功後開啟原選單。不要求輸入 YES 或 INSTALL。保留原有規則編號、設定及上游自動更新；未知 launcher 或舊設定阻擋覆蓋，需人工核對。安裝可能增加必要依賴及原工具服務。
- 正常 root 互動 Bash 輸入 `boos` 會自動檢查 main，只接受正式版本及向前 Git 歷史；失敗保留已驗證版本。
- `boos upgrade` 手動更新；`boos rollback` 返回前一個已驗證正式版本並暫停自動更新，手動 upgrade 恢復。未有上一個正式更新時無版本可回滾。兩者只管理 Toolkit 版本。
- `boos --version` 查看版本；`boos --no-auto-update` 跳過本次自動更新；`boos --dry-run` 唯讀盤點。
- 由已核實開發版遷移後，如需要返回原基底，退出 Toolkit 再以 root 執行 `python3 -B /opt/boos-vps-toolkit/lib/install-local.py --restore-base`；只交換校驗過的舊基底，保留正式樹於 pre-stable。此操作返回開發通道，不會回滾 Socat/DDNS/系統設定。
- SHA256 manifest 並非獨立數碼簽章；信任 GitHub repo 權限及 HTTPS。管理操作只適用 root、互動終端及支援系統。

## 功能範圍（正式核心版）

| 編號 | 功能 | 模式 |
|---|---|---|
| 01 | SSH / ROOT | 唯讀帳號及狀態 |
| 02 | Socat 中轉管理 | 按需安裝、原選單 |
| 03 | DDNS | 唯讀狀態，不安裝 dev.2；原有獨立 DDNS 不受影響 |
| 04–06 | BBR/fq、IPv4/IPv6、測速工具 | 唯讀 |
| 07–12 | CFPilot、ANTI-CC、Tailscale、Cloudflare Tunnel、Komari、防火牆 | 唯讀 |
| 13–14 | Toolkit 版本回滾、更新 | 管理 Toolkit 自身 |
| 15–18 | 新機規劃、安全檢查、Node Encryption、Network Optimizer | 唯讀 |

其他開發中模組的管理與變更操作不會由正式核心選單執行。未宣稱所有 VPS 實機驗收；不主動部署任何 VPS、不自動配置 SSH、DNS、防火牆、節點或網絡優化。
