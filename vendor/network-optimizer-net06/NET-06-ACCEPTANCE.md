# NET-06 acceptance evidence (user-submitted AWS screenshots)
Observed dev.5 results, 2027-01-02 (client date), AWS Hong Kong Debian 13 AMD64. Private host identity and addresses omitted. Not independent remote execution by developer. No cross-border throughput measured.

| Scope | Original | Candidate | Final | Outcome |
|---|---|---|---|---|
| Isolated TCP MTU Probing | 0 | 1 | 0 | PASS |
| Isolated tcp_rmem triplet | 4096 131072 6291456 | 4096 131072 8388608 | 4096 131072 6291456 | PASS |
| Isolated tcp_wmem triplet | 4096 16384 4194304 | 4096 16384 8388608 | 4096 16384 4194304 | PASS |
| Isolated FQ | — | fq | — | BLOCKED, no required preloaded modules observed |
| BBR real switch | — | — | — | PENDING |
| Link MTU real change | — | — | — | PENDING |

Three PASS reports showed namespace_verified=true, restored=true, write_attempts=2, host_writes=0, parent_namespace_unchanged=true, permanent_apply=false, errors=[]. Host readback after FQ block showed cubic, tcp_mtu_probing=0, mq root with two fq_codel leaves. tcp_bbr/sch_fq/sch_fq_codel/veth module files reported present, not observed in sysfs; no assumption of loaded state. A different earlier AWS machine had BBR + fq, not the same baseline.

Developer tests of dev.6 are local unit tests plus pinned menu preview. No actual BBR/FQ host mutation, no actual four-carrier speed or path-MTU acceptance. No permanent apply, no GitHub main/develop changes, no service deployment.
