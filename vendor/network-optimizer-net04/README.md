# BOOS Network Optimizer v1.0.0-dev.4 | NET-04
Developer preview only. No root required. No system tuning, service restart, routing changes, firewall changes, installation, or automatic update. NET-03 command-line measurement/A-B workflow retained, but actual four-carrier acceptance remains pending. Menu measurement paths only preview configurations; explicit permitted isolated probes can use original CLI session --execute --authorized. Do not use example documentation IPs for real measurements.

## Quick start
Extract the zip to a fresh local directory. Using Python 3 on Debian 12+ / Ubuntu 22.04+:
```sh
cd BOOS-NET-04
sha256sum -c SHA256SUMS
python3 -B boos-network.py menu
```
In an interactive terminal use 01–15 and 00. Non-interactive menu prints once; --interactive explicitly allows piped input.
All four carrier profiles are separate, with UNKNOWN on ambiguous ASN. Default IPv4/IPv6 routes are only local hints; either IP family may be used independently. No network calls for detection, no external ASN API. Menu 07 accepts a copied Backtrace-style text report (limited known city/route vocabulary); classifications are third-party claims, not verified route traces. Missing CBN stays missing. Menu 06 previews one carrier configuration at a time (four templates available).
Menu 08/09/10 preview BBR/fq, buffers and MTU. No fixed per-carrier TCP or MTU, no BGP reroute. Menu 11 reads a prior NET-02 measured report; 12 requires NET-03 A1/B1/B2/A2 evidence. Menu 13 saves an explicitly named new 0600 baseline file or previews a legacy plan snapshot; no overwrites, no backup of unrelated services. Menu 14 memory-only rollback scenarios. Menu 15 verifies local release checksum and compares versions, not authenticating the publisher or updating automatically.
```sh
python3 -B boos-network.py command-help
python3 -B boos-network.py family-status
python3 -B boos-network.py route-import examples/backtrace-synthetic.txt
python3 -B boos-network.py session examples/CMCC.json
python3 -B -m unittest discover -s tests -v
```
Original NET-03 examples, research and A/B documentation retained as historical reference. Some NET-03 research/test sample outputs are historical, not new dev.4 measurement.

## Toolkit
Read-only main inspection confirmed Toolkit v1.0.5 and existing entry 18; entries 04, 17, 19 and old network-assessment unaffected by proposed adapter. See integration/README.md. No GitHub writes, no installation. Tested only on local Python/Linux; ARM64, Ubuntu/Debian real deployment still needs isolated verification.
