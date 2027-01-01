import copy, datetime, json, pathlib, sys, unittest, types
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
import net03 as m
import net02 as n

T=datetime.datetime(2027,1,1,tzinfo=datetime.timezone.utc)
def ts(t):return (T+datetime.timedelta(minutes=t)).isoformat()
def config(carrier="CMCC"):
    return json.loads((P/f"examples/{carrier}.json").read_text())
def cap(t=0):
    keys={k:"0" for k in m.EXTRA}
    keys.update({m.SYS["bbr"]:"cubic",m.SYS["tcp-rmem"]:"4096 131072 6291456",m.SYS["tcp-wmem"]:"4096 16384 4194304",m.SYS["mtu-probing"]:"0","net.ipv4.tcp_available_congestion_control":"cubic reno bbr","net.core.default_qdisc":"fq_codel","net.ipv4.tcp_moderate_rcvbuf":"1","net.core.rmem_max":"212992","net.core.wmem_max":"212992","net.ipv4.tcp_syncookies":"1"})
    return {"schema":m.STAMP+"-capture","kind":"fixture","dut":"DUT01","iface":"eth1","boot":"a"*64,"kernel":"fixture","timestamp":ts(t),"state":{"sysctl":keys,"mtu":1500,"qdisc":[{"kind":"fq_codel","root":True,"handle":"0:"}]},"writes":0}
def rep(start,lat=30,carrier="CMCC"):
    cfg=config(carrier);paths=[]
    for ix,p in enumerate(n.validate(cfg)):
        l=lat+ix*20
        rounds=[{"index":i,"timestamp":ts(start+0.5),"tcp":{"attempts":5,"success":5,"median_ms":l,"p95_ms":l+2},"icmp":{"status":"measured","sent":5,"received":5},"upload":{"receiver_mbps":9},"download":{"receiver_mbps":9}} for i in range(1,4)]
        paths.append({**p,"rounds":rounds,"local_route":{"status":"observed","dev":"eth1"},"route":{"status":"observed","hops":[{"hop":1,"addresses":["192.0.2.1"]}]}})
    return {"schema":n.SCHEMA,"mode":"measured","source_label":{k:cfg[k] for k in ("carrier","access","probe_id","session")},"round_count":3,"iperf_target_mbps":10,"paths":paths,"started":ts(start),"ended":ts(start+1)}
def phase(plan,ph,t,lat,modify=None):
    pre=copy.deepcopy(plan["capture"]);pre["timestamp"]=ts(t)
    if ph.startswith("B"):
        knob=plan["knob"]
        if knob in m.SYS:pre["state"]["sysctl"][m.SYS[knob]]=plan["candidate"]
        elif knob=="fq":pre["state"]["qdisc"]=[{"kind":"fq","root":True,"handle":"0:"}]
        else:pre["state"]["mtu"]=plan["candidate"]
    post=copy.deepcopy(pre);post["timestamp"]=ts(t+3)
    r=rep(t+1,lat)
    if modify:modify(pre,post,r)
    return m.record(plan,ph,pre,post,r)
def allph(plan,a=30,b=20,a2=None,modify=None):
    return [phase(plan,ph,5+i*5,lat,modify if ph=="B1" else None) for i,(ph,lat) in enumerate(zip(m.PHASES,(a,b,b,a if a2 is None else a2)))]

class Lab(unittest.TestCase):
    def test_all_knobs(self):
        for knob,candidate in (("bbr",None),("fq",None),("tcp-rmem","4096 131072 8388608"),("tcp-wmem","4096 16384 8388608"),("mtu-probing",None),("link-mtu","1400")):
            with self.subTest(knob=knob):
                p=m.mkplan(cap(),config(),knob,candidate);self.assertFalse(p["apply_supported"]);out=m.compare_records(p,allph(p));self.assertEqual(out["policy"],"REVIEW-CANDIDATE");self.assertEqual(out["evidence_kind"],"fixture");self.assertFalse(out["production_approved"])
    def test_four_carrier_plans(self):
        for carrier in n.CARRIERS[:-1]:self.assertEqual(m.mkplan(cap(),config(carrier),"bbr")["config"]["source_label"]["carrier"],carrier)
    def test_no_bbr(self):
        c=cap();c["state"]["sysctl"]["net.ipv4.tcp_available_congestion_control"]="reno cubic"
        with self.assertRaises(ValueError):m.mkplan(c,config(),"bbr")
    def test_fq_complex(self):
        c=cap();c["state"]["qdisc"]=[{"kind":"mq","root":True}]
        with self.assertRaises(ValueError):m.mkplan(c,config(),"fq")
    def test_no_capture_qdisc(self):
        c=cap();c["state"]["qdisc"]=None
        with self.assertRaises(ValueError):m.mkplan(c,config(),"bbr")
    def test_noop(self):
        c=cap();c["state"]["sysctl"][m.SYS["bbr"]]="bbr"
        with self.assertRaises(ValueError):m.mkplan(c,config(),"bbr")
    def test_invalid_buffer(self):
        for v in ("4096 9000 8000","4096 131072 999999999","x"):
            with self.assertRaises(ValueError):m.mkplan(cap(),config(),"tcp-rmem",v)
    def test_low_mtu(self):
        with self.assertRaises(ValueError):m.mkplan(cap(),config(),"link-mtu","1000")
    def test_wrong_state(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):b["state"]["mtu"]=1400
        with self.assertRaises(ValueError):phase(p,"B1",5,20,edit)
    def test_drift_other_key(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):
            for c in (a,b):c["state"]["sysctl"]["net.ipv4.tcp_syncookies"]="0"
        with self.assertRaises(ValueError):phase(p,"B1",5,20,edit)
    def test_boot_change(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):a["boot"]="b"*64
        with self.assertRaises(ValueError):phase(p,"B1",5,20,edit)
    def test_fq_default_only_rejected(self):
        p=m.mkplan(cap(),config(),"fq")
        def edit(a,b,r):
            for c in (a,b):
                c["state"]["qdisc"]=cap()["state"]["qdisc"];c["state"]["sysctl"]["net.core.default_qdisc"]="fq"
        with self.assertRaises(ValueError):phase(p,"B1",5,20,edit)
    def test_mismatched_probe(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):r["source_label"]["probe_id"]="OTHER"
        with self.assertRaises(ValueError):phase(p,"B1",5,20,edit)
    def test_wrong_port(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):r["paths"][0]["tcp_port"]=444
        with self.assertRaises(ValueError):phase(p,"B1",5,20,edit)
    def test_changed_candidate_order(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):r["paths"].reverse()
        with self.assertRaises(ValueError):phase(p,"B1",5,20,edit)
    def test_unbracketed(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):a["timestamp"]=ts(7)
        with self.assertRaises(ValueError):phase(p,"B1",5,20,edit)
    def test_phase_order(self):
        p=m.mkplan(cap(),config(),"bbr");rs=allph(p);rs[1],rs[2]=rs[2],rs[1]
        with self.assertRaises(ValueError):m.compare_records(p,rs)
    def test_tamper_hash(self):
        p=m.mkplan(cap(),config(),"bbr");rs=allph(p);rs[0]["report"]["paths"][0]["rounds"][0]["tcp"]["median_ms"]=1
        with self.assertRaises(ValueError):m.compare_records(p,rs)
    def test_tamper_plan(self):
        p=m.mkplan(cap(),config(),"bbr");p["candidate"]="reno"
        with self.assertRaises(ValueError):phase(p,"B1",5,20)
    def test_regression(self):
        p=m.mkplan(cap(),config(),"bbr");self.assertEqual(m.compare_records(p,allph(p,b=70))["policy"],"RESTORE/REJECT")
    def test_no_gain(self):
        p=m.mkplan(cap(),config(),"bbr");self.assertEqual(m.compare_records(p,allph(p,b=30))["policy"],"KEEP-BASELINE")
    def test_baseline_drift(self):
        p=m.mkplan(cap(),config(),"bbr");out=m.compare_records(p,allph(p,b=10,a2=60));self.assertEqual(out["policy"],"KEEP-BASELINE");self.assertTrue(out["rows"][0]["baseline_drift"])
    def test_route_drift(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):r["paths"][0]["route"]["hops"]=[]
        out=m.compare_records(p,allph(p,modify=edit));self.assertEqual(out["policy"],"KEEP-BASELINE")
    def test_tcp_failure_regression(self):
        p=m.mkplan(cap(),config(),"bbr")
        def edit(a,b,r):r["paths"][0]["rounds"][0]["tcp"]["success"]=4
        self.assertEqual(m.compare_records(p,allph(p,modify=edit))["policy"],"RESTORE/REJECT")
    def test_calibration(self):
        reports=[rep(1+i*3) for i in range(5)];o=m.calibration(reports);self.assertEqual(o["suggested_score_gap"],5);self.assertIsNotNone(o["consistent_last_three"]);self.assertFalse(o["automatic_apply"])
    def test_calibration_noise(self):
        reports=[rep(1+i*3) for i in range(5)]
        for r in reports[1::2]:
            for q in r["paths"][0]["rounds"]:q["tcp"]["median_ms"]+=30;q["tcp"]["p95_ms"]+=30
        o=m.calibration(reports);self.assertGreater(o["suggested_score_gap"],5);self.assertIsNone(o["consistent_last_three"])
    def test_calibration_duplicate(self):
        with self.assertRaises(ValueError):m.calibration([rep(1)]*5)
    def test_calibration_mixed(self):
        reports=[rep(1+i*3) for i in range(5)];reports[-1]["source_label"]["carrier"]="CUCC"
        with self.assertRaises(ValueError):m.calibration(reports)
    def test_calibration_short(self):
        with self.assertRaises(ValueError):m.calibration([rep(1)])
    def test_rollback(self):
        s=m.scenarios();self.assertTrue(s["normal"]["restored"]);self.assertTrue(s["partial_failure"]["restored"])
        for case in ("readback_mismatch","concurrent_change","rollback_failure"):self.assertFalse(s[case]["restored"])
        self.assertTrue(all(r["os_writes"]==0 for r in s.values()))
    def test_no_backend(self):
        with self.assertRaises(ValueError):m.rollback_lab(object(),{"lab.mtu":1400})
    def test_preflight_missing(self):
        with patch.object(m.shutil,"which",return_value=None):
            self.assertFalse(m.preflight("probe",None)["dependency_check_pass"])
    def test_capture_observed(self):
        base=types.SimpleNamespace(now=lambda:ts(1),run=lambda *a,**k:{"ok":False})
        v=m.capture("test","lo",base);self.assertEqual(v["writes"],0);self.assertIsNone(v["state"]["qdisc"])

if __name__=="__main__":unittest.main()
