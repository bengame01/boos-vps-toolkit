import contextlib, importlib.util, io, pathlib, subprocess, sys, tempfile, unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import net04, net02
spec=importlib.util.spec_from_file_location("base04",ROOT/"boos-network.py")
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
class NET04(unittest.TestCase):
    def test_ipv4_only(self):
        r=net04.family_status({"default_route_counts":{"4":1,"6":0}})
        self.assertEqual(r["families"]["4"]["status"],"candidate")
        self.assertEqual(r["families"]["6"]["status"],"absent-default")
        self.assertFalse(r["ipv6_required"])
    def test_ipv6_only(self):
        r=net04.family_status({"default_route_counts":{"4":0,"6":1}})
        self.assertEqual(r["families"]["6"]["status"],"candidate")
    def test_unknown(self):
        self.assertEqual(net04.family_status({"default_route_counts":{"4":None,"6":None}})["families"]["4"]["status"],"unknown")
    def test_route_import(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"r.txt"
            p.write_text("北京电信 192.0.2.1 电信163 [普通线路]\n上海联通 192.0.2.2 联通4837 [普通线路]\n广州移动 2001:db8::1 移动CMI [普通线路]\n")
            r=net04.route_import(p)
            self.assertEqual(r["carrier_coverage"],{"CMCC":1,"CUCC":1,"CTCC":1,"CBN":0})
            self.assertEqual(r["rows"][2]["family"],6)
            self.assertFalse(r["throughput_verified"])
    def test_bogus_route(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"r.txt";p.write_text("北京广电 192.0.2.1 移动CMI [普通线路]")
            with self.assertRaises(ValueError):net04.route_import(p)
    def test_noninteractive_menu(self):
        r=subprocess.run([sys.executable,"-B",str(ROOT/"boos-network.py"),"menu"],capture_output=True,text=True,timeout=5)
        self.assertEqual(r.returncode,0);self.assertIn("15. ",r.stdout)
    def test_interactive_menu_retry_and_exit(self):
        with patch("builtins.input",side_effect=["bogus","00"]),contextlib.redirect_stdout(io.StringIO()) as out:
            net04.menu(base,True)
        self.assertIn("未知選項",out.getvalue())
    def test_carrier_choices(self):
        inv={"sysctl":{k:None for k in base.KEYS}}
        for k,c in net04.CARRIERS.items():
            with patch.object(base,"inventory",return_value=inv),patch.object(base,"output") as output:
                net04.choice_action(k,base)
                self.assertEqual(output.call_args.args[0]["profile"],c)
                self.assertFalse(output.call_args.args[0]["apply_supported"])
    def test_menu_session_no_network(self):
        with patch("builtins.input",return_value=str(ROOT/"examples/CMCC.json")),patch.object(base,"output") as out,patch.object(base,"run",side_effect=AssertionError("network")),patch.object(base,"probe",side_effect=AssertionError("network")):
            net04.choice_action("06",base)
            self.assertEqual(out.call_args.args[0]["network_packets_sent"],0)
    def test_snapshot_compatibility(self):
        self.assertEqual(base.validate_snapshot({"version":"1.0.0-dev.3","before":{},"candidate":{}})["version"],"1.0.0-dev.3")
    def test_mtu_preview(self):
        inv={"sysctl":{k:None for k in base.KEYS},"interface_mtu":{"eth0":1500}}
        with patch.object(base,"inventory",return_value=inv),patch.object(base,"output") as out:
            net04.choice_action("10",base)
            self.assertFalse(out.call_args.args[0]["apply_supported"])
            self.assertEqual(out.call_args.args[0]["interface_mtu"]["eth0"],1500)
    def test_no_active_measurement_menu(self):
        with patch("builtins.input",return_value=str(ROOT/"examples/CMCC.json")),patch.object(net02,"collect",side_effect=AssertionError("active")):
            with contextlib.redirect_stdout(io.StringIO()):net04.choice_action("06",base)
if __name__=="__main__":unittest.main()
