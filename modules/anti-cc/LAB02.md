# ANTI-CC-02 — isolated dual-stack acceptance

2027-01-02 (UTC+8). Based on exact ANTI-CC dev.1 commit
d9df6af16fa0e808b43800a92b492ae7a7095c92. This is an acceptance harness,
not a new production firewall release. The original feature, main and develop branches are not modified.

## Before running
Use a dedicated, authorized, disposable Debian 12/13 or Ubuntu 22.04/24.04 test VPS
with root, working IPv6 kernel support, nftables, iproute2 and util-linux
(unshare/nsenter). Do not use HKT1/HKT2 or jppro1 production as the first test.
No package auto-install, no reboot and no systemd change. If packages are missing,
use a separately approved test VPS or provision dependencies yourself there.

```bash
git clone --branch feature/anti-cc-02-lab --single-branch https://github.com/bengame01/boos-vps-toolkit.git boos-anti-cc-lab
cd boos-anti-cc-lab
sha256sum -c SHA256SUMS
python3 -B tests/test_anti_cc_lab02.py
sudo python3 -B modules/anti-cc/lab02.py
sudo python3 -B modules/anti-cc/lab02.py --run-isolated
```

The first lab command is preflight only; the second runs the isolated test.
The checkout must be trusted and inspected before sudo. Do not use the Toolkit
installer or auto-updater for this test checkout: the original updater remains
pointed at the dev.1 feature channel.

## Packet-level checks
Two anonymous, disposable network namespaces linked by a temporary veth pair.
Fixed documentation addresses only (IPv4 192.0.2.0/30, IPv6 2001:db8:ac02::/64).
No real interfaces, public targets, forwarding, default routes, named namespace
mounts, host firewall changes, Socat configuration changes, or external traffic.
The script refuses rootless execution, missing commands, namespace creation
failure, unexpected interfaces, or unexpected default routes. Every nft
transaction first runs nft -c; only the unique lab table is replaced/deleted.
Temporary processes terminate and their anonymous namespaces disappear on exit.
Bounded echo connections only, with small timeouts; no attack/load generator.

Expected PASS lines:
- baseline dual-stack echo
- kernel syntax check for all five levels
- LEVEL 0 permits both stacks even with a configured blocklist
- normal low-volume connections at LEVEL 1–4
- explicit blocklist drops both stacks (counter corroboration), unselected port still works
- allowlist priority, disabled mode, LEVEL 0 rollback
- isolated table removal, then PASS_LAB

If anything fails, retain the output and do not deploy. An explicit FAIL or BLOCK
is not a PASS. The lab cannot prove production firewall coexistence, established
connection survival, SYN rate threshold enforcement, CGNAT false-positive rate,
throughput, real Socat forwarding or continuous monitoring. These need separate
tests after successful basic acceptance.

## Current evidence
13 new fixture/unit tests passed locally; 22 existing ANTI-CC unit tests passed.
The actual preflight returned BLOCK missing tools: nft. The execution environment
also denied unshare --net. Kernel/packet testing is therefore PENDING; no claim
of real firewall protection or readiness to release.
