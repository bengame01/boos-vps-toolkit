import importlib.util, pathlib, sys, tempfile, unittest, json, socket, threading, subprocess, copy, types
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
import net02 as n
spec=importlib.util.spec_from_file_location("base",P/"boos-network.py");b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
def cfg():
    return json.loads((P/"examples/CMCC.json").read_text())
def report():
    c=cfg(); rows=[]
    for p in n.validate(c):
        latency=20 if p["family"]==4 and p["endpoint"]=="HK-CANDIDATE" else 50
        rounds=[{"index":i,"tcp":{"attempts":5,"success":5,"median_ms":latency,"p95_ms":latency+5},
                 "icmp":{"status":"measured","sent":5,"received":5},"upload":{"receiver_mbps":9.5},"download":{"receiver_mbps":9}} for i in range(1,4)]
        rows.append({**p,"rounds":rounds,"route":{}})
    return {"schema":n.SCHEMA,"mode":"measured","source_label":{k:c[k] for k in ("carrier","access","probe_id","session")},"round_count":3,"iperf_target_mbps":10,"paths":rows}

class TestNet02(unittest.TestCase):
    def test_four_templates(self):
        for c in n.CARRIERS[:-1]:
            x=n.dry_run(json.loads((P/f"examples/{c}.json").read_text()))
            self.assertEqual(x["source_label"]["carrier"],c)
            self.assertEqual(x["network_packets_sent"],0)
            self.assertEqual(x["planned_iperf_runs"],18)
    def test_ipv4_only(self):
        c=cfg();c["endpoints"]=[c["endpoints"][1]];self.assertEqual([r["family"] for r in n.validate(c)],[4])
    def test_ipv6_only(self):
        c=cfg();c["endpoints"]=[c["endpoints"][0]];c["endpoints"][0]["ipv4"]=None
        self.assertEqual([r["family"] for r in n.validate(c)],[6])
    def test_bad_targets(self):
        for address in ("-h","example.com","224.0.0.1","255.255.255.255","0.0.0.0","::1","169.254.1.1"):
            c=cfg();c["endpoints"][0]["ipv4"]=address
            with self.subTest(address=address),self.assertRaises(ValueError):n.validate(c)
    def test_duplicate(self):
        c=cfg();c["endpoints"].append(copy.deepcopy(c["endpoints"][0]))
        with self.assertRaises(ValueError):n.validate(c)
    def test_invalid_port(self):
        c=cfg();c["endpoints"][0]["tcp_port"]=65536
        with self.assertRaises(ValueError):n.validate(c)
    def test_ping_ok(self):
        r=n.ping_parse({"returncode":0,"stdout":"5 packets transmitted, 4 received, 20% packet loss, time 500ms\nrtt min/avg/max/mdev = 1.0/2.0/3.0/0.5 ms"})
        self.assertEqual(r["loss_pct"],20);self.assertEqual(r["mean_ms"],2)
    def test_ping_all_loss(self):
        r=n.ping_parse({"returncode":1,"stdout":"5 packets transmitted, 0 received, 100% packet loss"})
        self.assertEqual(r["loss_pct"],100);self.assertIsNone(r["mean_ms"])
    def test_ping_bad_summary(self):
        for r in [{"returncode":2,"stdout":"5 packets transmitted, 0 received"},{"returncode":0,"stdout":"4 packets transmitted, 4 received"},{"error":"FileNotFoundError","stdout":""}]:
            self.assertEqual(n.ping_parse(r)["status"],"unavailable")
    def test_trace_star(self):
        r=n.trace_parse({"ok":True,"stdout":"traceroute to 2001:db8::1\n 1  *\n 2 2001:db8::1 1.0 ms"},"2001:db8::1")
        self.assertTrue(r["destination_seen"]);self.assertTrue(r["hops"][0]["no_reply"])
    def test_trace_incomplete(self):
        r=n.trace_parse({"ok":True,"stdout":" 1 *\n 2 *"},"192.0.2.1")
        self.assertFalse(r["destination_seen"])
    def test_route_lookup(self):
        with patch.object(b,"run",return_value={"ok":True,"stdout":'[{"dev":"eth0","prefsrc":"192.0.2.2"}]'}) as mock:
            r=n.route_lookup(n.validate(cfg())[0],b.run);self.assertEqual(r["source"],"192.0.2.2");self.assertEqual(mock.call_args.args[0][:4],["ip","-j","-4","route"])
    def test_rec_ipv4(self):
        self.assertEqual(n.recommend(report())["preferred"]["family"],4)
    def test_rec_ipv6(self):
        x=report()
        for r in x["paths"][1]["rounds"]:r["tcp"].update(median_ms=5,p95_ms=6)
        self.assertEqual(n.recommend(x)["preferred"]["family"],6)
    def test_rec_no_icmp(self):
        x=report()
        for row in x["paths"]:
            for r in row["rounds"]:r["icmp"]={"status":"unavailable"}
        self.assertIsNone(n.recommend(x)["preferred"])
    def test_rec_no_speed(self):
        x=report()
        for row in x["paths"]:
            for r in row["rounds"]:r["download"]={}
        self.assertIsNone(n.recommend(x)["preferred"])
    def test_rec_loss(self):
        x=report();x["paths"][0]["rounds"][0]["icmp"]["received"]=4
        r=n.recommend(x);self.assertFalse(r["scores"][0]["eligible"]);self.assertEqual(r["scores"][0]["icmp_loss_pct"],6.67)
    def test_rec_tie(self):
        x=report()
        for r in x["paths"][1]["rounds"]:r["tcp"].update(median_ms=21,p95_ms=26)
        self.assertIsNone(n.recommend(x)["preferred"])
    def test_rec_unknown(self):
        x=report();x["source_label"]["carrier"]="UNKNOWN";self.assertIsNone(n.recommend(x)["preferred"])
    def test_rec_missing_round(self):
        x=report();x["paths"][0]["rounds"].pop()
        with self.assertRaises(ValueError):n.recommend(x)
    def test_rec_no_mixing(self):
        x=report();x["schema"]="other"
        with self.assertRaises(ValueError):n.recommend(x)
    def test_not_authorized(self):
        r=subprocess.run([sys.executable,"-B",str(P/"boos-network.py"),"session",str(P/"examples/CMCC.json"),"--execute"],capture_output=True)
        self.assertNotEqual(r.returncode,0);self.assertIn(b"--authorized",r.stderr)
    def test_dry_no_probes(self):
        with patch.object(b,"run",side_effect=AssertionError("unexpected network")):
            x=n.dry_run(cfg());self.assertEqual(x["network_packets_sent"],0)
    def test_full_mock_session(self):
        c=cfg();mock=types.SimpleNamespace(now=lambda:"fixture",run=lambda *a,**k:{"ok":False,"error":"missing"},probe=lambda *a:{"attempts":5,"success":5,"median_ms":2,"p95_ms":3},speed=lambda *a:{"receiver_mbps":9})
        x=n.collect(c,mock);self.assertEqual(len(x["paths"]),3);self.assertTrue(all(len(r["rounds"])==3 for r in x["paths"]));self.assertIsNone(x["recommendation"]["preferred"])
    def test_actual_dual_loopback_session(self):
        servers=[]
        threads=[]
        try:
            ports=[]
            # Each endpoint uses distinct TCP port; v4/v6 separately, no external network.
            cfg2={"carrier":"CMCC","probe_id":"LOOPBACK","access":"vps","session":"other","rounds":3,"endpoints":[]}
            for f,af,host in ((4,socket.AF_INET,"127.0.0.1"),(6,socket.AF_INET6,"::1")):
                s=socket.socket(af);servers.append(s);s.bind((host,0));s.listen(8);s.settimeout(12)
                cfg2["endpoints"].append({"id":"LOCAL"+str(f),"ipv4":host if f==4 else None,"ipv6":host if f==6 else None,"tcp_port":s.getsockname()[1],"iperf_port":s.getsockname()[1]})
                def consume(sock=s):
                    for _ in range(15):
                        try:conn,_=sock.accept();conn.close()
                        except OSError:return
                t=threading.Thread(target=consume,daemon=True);threads.append(t);t.start()
            # Only TCP handshakes are live; external commands explicitly unavailable fixture.
            proxy=types.SimpleNamespace(now=b.now,run=lambda *a,**k:{"ok":False,"error":"fixture unavailable"},probe=b.probe,speed=lambda *a:{"state":"missing"})
            r=n.collect(cfg2,proxy)
            self.assertTrue(all(all(k["tcp"]["success"]==5 for k in p["rounds"]) for p in r["paths"]))
            self.assertIsNone(r["recommendation"]["preferred"])
        finally:
            for s in servers:s.close()
            for t in threads:t.join(timeout=1)
    def test_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"a.json";p.write_text('{"x":1,"x":2}')
            with self.assertRaises(ValueError):n.load_json(p)
    def test_backward_snapshot(self):
        s={"version":"1.0.0-dev.1","before":{b.KEYS[1]:"cubic"},"candidate":{b.KEYS[1]:"bbr"}}
        self.assertEqual(b.rollback_preview(s,s["candidate"])["restore"],s["before"])

if __name__=="__main__":unittest.main()
