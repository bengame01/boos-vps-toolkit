# ANTI-CC-03 — BOOS ANTI-CC v1.0.0-dev.2
2027-01-02. Based on feature/anti-cc-02-lab commit a576202074a77d2076f47635de252bb1e5995252.
User screenshot of AWS Hong Kong Debian 13/nftables 1.1.3 confirmed PASS_LOCAL_PREFLIGHT,
all five kernel syntax checks, dual-stack normal/blocklist/allowlist/unselected-port/disable/rollback,
temporary table removal and PASS_LAB. This is basic packet acceptance, not a throughput or production test.

## Development branch (no permanent install)
```bash
git clone -b feature/anti-cc-03-monitor --single-branch https://github.com/bengame01/boos-vps-toolkit.git boos-anti-cc-03
cd boos-anti-cc-03
sha256sum -c SHA256SUMS
python3 -B tests/test_anti_cc_monitor.py
python3 -B modules/anti-cc/monitor.py --interval 5 --seconds 5
```
No sudo required for ordinary procfs access. If permissions are restricted, report missing metrics.
Toolkit interactive choice 08 > 11 runs a five-second snapshot; 12 runs a 60-second foreground trial.
Do not use install.sh (blocked on this branch).

For an explicitly approved dedicated test VPS, run:
```bash
python3 -B modules/anti-cc/monitor.py --watch --seconds 60 --interval 15 --log-dir "$HOME/.local/state/boos-anti-cc-monitor"
```
Expected MONITOR_COMPLETE and sample records. Verify no unexplained missing data.
After that, a 24-hour foreground test (not persistent, SSH disconnect can stop it):
```bash
python3 -B modules/anti-cc/monitor.py --watch --seconds 86400 --interval 15 --log-dir "$HOME/.local/state/boos-anti-cc-monitor"
```
Ctrl-C stops monitoring. The log directory is private; rolling two-file cap 512 KiB nominal,
with single-process lock, symlink/hardlink rejection, no IP/user payload logging.
No logs are written without explicit --log-dir. No systemd installation, no outgoing network calls,
no firewall or Socat edits, no service restart. A test checkout can be deleted normally.
Toolkit dev.6 checks its own independent branch/cache on interactive launch only, and
validates the source manifest and Python syntax before selecting a newer candidate.
main/develop/dev1/lab02 are not changed.

## Detection and safety
Reads /proc/net/netstat (host-wide TCP counters), /proc/stat and /proc/meminfo.
Computes interval rates from monotonic time; never treats a cumulative count as current event.
Missing/reset required counters or CPU/RAM metrics cause insufficient-data status.
Candidate review threshold: SyncookiesSent >=5/s AND ListenDrops >=1/s for three consecutive valid,
non-pressure intervals. The values are experimental and not a production policy.
A review message recommends investigating the relevant service/ISP/CDN/ports and *evaluating* LEVEL 1;
it cannot change the selected level. Normal sample is not proof of no attack.
CPU >=90%, available memory <128 MiB or <10% → resource pressure, review streak reset,
sampling interval at least 60 seconds. These are observation safeguards, not resource quotas.
No automatic ban, whitelist changes, rules activation, remote notification or network attribution.
LOG records signals, not verified attacks. Ctrl-C exits without firewall rollback because no firewall
change was made; existing manual preview-config rollback is retained from dev.1.

## Evidence and limits
16 new monitor unit tests (parsing, missing/reset counters, 3-interval review, pressure, locks,
permissions, log rotation, unsafe symlink/hardlink) passed. Existing 22 ANTI-CC and 13 lab fixtures passed.
One actual local five-second /proc sample produced MONITOR_COMPLETE. 24-hour stability,
actual SOCAT coexistence, established connections, production thresholds and alert integration
remain unverified; this stage is intentionally recommendation-only.
