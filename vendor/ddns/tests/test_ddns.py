import copy
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ddns

ZONE = "a" * 32
TOKEN = "x" * 40
V4 = "8.8.8.8"
V6 = "2606:4700:4700::1111"
R4 = {"name": "test.example.net", "zone": ZONE, "type": "A", "id": "b" * 32, "token": TOKEN}
R6 = dict(R4, type="AAAA", id="c" * 32)


def config(*records):
    return dict(ddns.DEFAULT, records=[dict(r) for r in records])


class FakeCF:
    def __init__(self, records, duplicate=False):
        self.records = {r["id"]: dict(id=r["id"], name=r["name"], type=r["type"],
                                      content="1.1.1.1" if r["type"] == "A" else "2001:4860:4860::8888",
                                      proxied=False, ttl=120) for r in records}
        self.writes = []
        self.duplicate = duplicate

    def __call__(self, token, method, path, payload=None):
        self.assert_token(token)
        if method == "GET":
            from urllib.parse import parse_qs, urlsplit
            q = parse_qs(urlsplit(path).query)
            matches = [r.copy() for r in self.records.values() if r["name"] == q["name"][0] and r["type"] == q["type"][0]]
            if self.duplicate:
                matches *= 2
            return {"result": matches, "result_info": {"total_count": len(matches), "total_pages": 1}}
        self.writes.append((method, path, payload))
        rid = path.rsplit("/", 1)[1]
        self.records[rid].update(payload)
        return {"result": self.records[rid].copy()}

    def assert_token(self, token):
        if token != TOKEN:
            raise AssertionError("unexpected token")


class TestDDNS(unittest.TestCase):
    def simulate(self, cfg, cf, apply=False, v4=lambda: V4, v6=lambda _: V6):
        with redirect_stdout(io.StringIO()) as out:
            result = ddns.process(cfg, apply, cf, v4, v6)
        self.assertNotIn(TOKEN, out.getvalue())
        return result, out.getvalue()

    def test_empty_no_network(self):
        def fail(*args):
            raise AssertionError("unexpected network")
        self.assertEqual(self.simulate(config(), fail, True, fail, fail)[0], 0)

    def test_dry_run_no_writes(self):
        cf = FakeCF([R4, R6])
        result, output = self.simulate(config(R4, R6), cf)
        self.assertEqual(result, 0)
        self.assertEqual(cf.writes, [])
        self.assertIn("DRY RUN:", output)

    def test_dual_update_preserves_metadata(self):
        cf = FakeCF([R4, R6])
        self.assertEqual(self.simulate(config(R4, R6), cf, True)[0], 0)
        self.assertEqual(len(cf.writes), 2)
        for method, path, payload in cf.writes:
            self.assertEqual(method, "PATCH")
            self.assertEqual(set(payload), {"content"})
            self.assertEqual(cf.records[path.rsplit("/",1)[1]]["ttl"], 120)
            self.assertFalse(cf.records[path.rsplit("/",1)[1]]["proxied"])
        self.assertEqual(self.simulate(config(R4, R6), cf, True)[0], 0)
        self.assertEqual(len(cf.writes), 2)

    def test_multiple_domains(self):
        other = dict(R4, id="d"*32, name="other.example.net")
        cf = FakeCF([R4, other])
        self.assertEqual(self.simulate(config(R4, other), cf, True)[0], 0)
        self.assertEqual(len(cf.writes), 2)

    def test_ipv6_failure_preserves_aaaa(self):
        def unavailable(_):
            raise ddns.SafeError("no IPv6")
        cf = FakeCF([R4, R6])
        self.assertEqual(self.simulate(config(R4, R6), cf, True, v6=unavailable)[0], 1)
        self.assertEqual(len(cf.writes), 1)
        self.assertTrue(cf.writes[0][1].endswith(R4["id"]))

    def test_ipv4_failure_preserves_a(self):
        def unavailable():
            raise ddns.SafeError("no IPv4")
        cf = FakeCF([R4, R6])
        self.assertEqual(self.simulate(config(R4, R6), cf, True, v4=unavailable)[0], 1)
        self.assertEqual(len(cf.writes), 1)
        self.assertTrue(cf.writes[0][1].endswith(R6["id"]))

    def test_duplicate_remote_block(self):
        cf = FakeCF([R4], duplicate=True)
        self.assertEqual(self.simulate(config(R4), cf, True)[0], 1)
        self.assertEqual(cf.writes, [])

    def test_missing_record_block(self):
        cf = FakeCF([])
        self.assertEqual(self.simulate(config(R4), cf, True)[0], 1)
        self.assertEqual(cf.writes, [])

    def test_changed_id_block(self):
        cf = FakeCF([dict(R4, id="d"*32)])
        self.assertEqual(self.simulate(config(R4), cf, True)[0], 1)
        self.assertEqual(cf.writes, [])

    def test_duplicate_config_block(self):
        cf = FakeCF([R4])
        with self.assertRaises(ddns.SafeError):
            self.simulate(config(R4, R4), cf, True)
        self.assertEqual(cf.writes, [])

    def test_invalid_ip_ranges(self):
        for v, x in [(4, "100.64.0.1"), (4, "192.168.0.1"), (6, "fd00::1"), (6,"fe80::1"), (6,"ff02::1"), (4,"224.0.0.1")]:
            with self.subTest(x=x), self.assertRaises(ddns.SafeError):
                ddns.valid_ip(x,v)
        self.assertEqual(ddns.valid_ip(V4,4),V4)

    def test_ip_disagreement(self):
        with patch.object(ddns,"echo_ip",side_effect=[V4,"1.1.1.1"]), self.assertRaises(ddns.SafeError):
            ddns.ipv4()

    def test_ipv6_stable_only(self):
        stable = {"family":"inet6","scope":"global","local":V6}
        temp = dict(stable, local="2606:4700:4700::1001", temporary=True)
        old = dict(stable, local="2606:4700:4700::1002", preferred_life_time=0)
        link = dict(stable, local="fe80::1", scope="link")
        interfaces=[{"ifname":"eth0","addr_info":[stable,temp,old,link]}]
        self.assertEqual(ddns.stable_ipv6_candidates(interfaces),[V6])
        self.assertEqual(ddns.stable_ipv6_candidates(interfaces,"eth1"),[])

    def test_legacy_guard(self):
        with patch.object(ddns,"legacy_findings",return_value=["/etc/boos-ddns.env"]):
            with self.assertRaises(ddns.SafeError):
                ddns.guard()

    def test_invalid_mode_and_domain(self):
        with self.assertRaises(ddns.SafeError):
            ddns.validate(dict(config(R6),mode="v4"))
        with self.assertRaises(ddns.SafeError):
            ddns.normalize_name("*.example.net")

    def test_api_error_isolated(self):
        cf = FakeCF([R4,R6])
        def api(token,method,path,payload=None):
            if method=="GET" and "type=AAAA" in path:
                raise ddns.SafeError("Cloudflare HTTP 403")
            return cf(token,method,path,payload)
        self.assertEqual(self.simulate(config(R4,R6),api,True)[0],1)
        self.assertEqual(len(cf.writes),1)


if __name__ == "__main__":
    unittest.main()
