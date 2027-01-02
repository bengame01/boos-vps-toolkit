# BOOS Network Optimizer v1.0.0-dev.6 | NET-06
Developer preview. No permanent host tuning, service restart, firewall edits, module loading, routing changes, or auto-update. Prior NET-05 isolated single-knob lab retained. IPv4-only / IPv6-only / dual-stack allowed. No carrier performance guarantee.

## Start
```sh
cd BOOS-NET-06
sha256sum -c SHA256SUMS
python3 -B boos-network.py menu
python3 -B boos-network.py diagnose --summary
```
Menu 08 now displays concise Chinese BBR/module and qdisc diagnosis. Menu 17 validates an existing observed baseline against the current capture, checking boot/kernel/label/interface and values; not a complete backup or identity proof. Legacy CLI JSON remains default; lab-run supports --summary.
```sh
python3 -B boos-network.py module-status
python3 -B boos-network.py plan --carrier CMCC
python3 -B boos-network.py baseline-check /path/to/baseline.json --summary
```
Read-only topology protection blocks default FQ suggestions for mq/multi-root, complex or unknown topology, multiple different default-route devices, and missing route observations; only one observed simple default-interface root qualifies for a preview. Never writes/replaces the host qdisc. Existing fq root and already-configured BBR/MTU probing are reported and duplicate candidates skipped. Different IPv4/IPv6 default interfaces are protected; an absent IPv6 default route does not prevent IPv4-only preview. No proof of external reachability.

## Isolated experiments
Separate authorized isolated test VPS only, normal non-root user, never sudo. Use NET-05 procedure. Missing required preloaded modules now identified individually; no loading. Do not weaken operating system restrictions. Three real namespace parameter rollback results were observed in user screenshots on an AWS Debian 13 device under dev.5, not a dev.6 real deployment. See NET-06-ACCEPTANCE.md. FQ blocked; BBR and true interface MTU tests not passed. Real carrier RTT/loss/route/throughput A/B/A remains pending. No actual optimized service throughput data.

## Toolkit
Verified source from Toolkit main v1.0.8 (commit df15585cf9d238c107711afd58c3f984526f4848). Isolated 18 adapter uses pinned files and six module integrity checks; no main writes or deployed integration. 04, 17, 19 and existing services are untouched. Current Toolkit branch may subsequently change; pin drift stops staging. Auto-update remains offline integrity check, not publisher authentication or automatic install. See integration/README.md.
