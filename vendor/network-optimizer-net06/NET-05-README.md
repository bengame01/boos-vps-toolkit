# BOOS Network Optimizer v1.0.0-dev.5 / NET-05
Isolated development preview. NET-04 menu and CLI remain; no host sysctl, routes, firewall, APT, service, persistent configuration, module loading or updates. Four carrier profiles remain observational and separate; IPv4, IPv6 or both. No claim of faster Internet or real four-carrier acceptance.

## Menu and BBR detection
```sh
cd BOOS-NET-05
sha256sum -c SHA256SUMS
python3 -B boos-network.py menu
python3 -B boos-network.py bbr-status
```
Option 08 shows current congestion control/registered status and module presence. The states are active, registered-not-selected, module-present-not-registered, unknown-or-unavailable. On HKT3's screenshot, the latter module was present but not registered, and CUBIC/fq_codel were active. modinfo is inspection, not a module load. Option 16 previews a single-knob lab.

## Ephemeral experiment (only on a designated isolated test VPS; do not use HKT3)
```sh
python3 -B boos-network.py lab-plan --knob bbr
# As a normal, non-root user, never sudo; explicit authorization required:
python3 -B boos-network.py lab-run --knob bbr --authorized
```
Creates a new user+network namespace with a single mapped non-root host UID; checks different namespace identity, fresh down loopback only and no routes. If any capability is unavailable, stops before an experiment; no fallback to host. The isolated process runs one knob, reads original setting, tests candidate, reads back and attempts rollback, checks final value, reports result. The namespace is ephemeral. No arbitrary child commands, no existing interface targeting, no external packets. BBR only if registered in the fresh namespace; no module loading. User namespace creation may be disabled by OS policy. Do not relax security policy just to run this tool.
Other supported candidates: `mtu-probing`; `tcp-rmem`/`tcp-wmem` each require explicit triplet bounded to 16 MiB; `fq` uses a disposable down veth pair with initial fq_codel and requires observed preloaded modules; `link-mtu --candidate 1400` uses disposable down veth. No default_qdisc write. A PASS only verifies isolated configuration and rollback, not performance. Real throughput comparison remains NET-03 A/B/A on separately authorized endpoints, not this lab.
Runtime result on development environment: BLOCKED (netlink permission denied, zero write attempts, parent namespace unchanged). No real sysctl or qdisc write test passed. Unit tests exercise transaction readback/rollback/fault behavior in memory. See LAB-LOCAL.json and TEST-RESULTS.txt.

## Update verification
Option 15 only checks local release manifest. `update-check-pinned DIRECTORY --manifest-sha256 SHA256` can additionally compare a separately trusted manifest digest. Neither authenticates a publisher independently, fetches release code, installs, nor automatically updates. Formal updater and actual host mutation remain pending. This release is not intended for production tuning.

## Toolkit
Toolkit v1.0.5 pinned preview adapter updated to verify five modules and option 18, only in a new local preview folder. No GitHub changes. No root install; no impact on Socat, V2bX, Docker or existing Toolkit. See integration/README.md. The inherited NET-04/03 documentation is historical.
