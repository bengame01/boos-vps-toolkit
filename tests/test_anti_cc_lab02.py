import importlib.util
import pathlib
import subprocess
import unittest
from unittest.mock import patch

path = pathlib.Path(__file__).resolve().parents[1] / "modules/anti-cc/lab02.py"
spec = importlib.util.spec_from_file_location("lab02", path)
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)

class LabTests(unittest.TestCase):
    def test_namespace_parent_guard(self):
        with patch.object(lab, "nsid", return_value=(1, 2)), patch.object(lab, "links") as links:
            with self.assertRaises(RuntimeError):
                lab.inner((1, 3))
            links.assert_not_called()

    def test_same_namespace_blocked(self):
        with patch.object(lab, "nsid", return_value=(1, 2)), patch.object(lab, "links") as links:
            with self.assertRaises(RuntimeError):
                lab.isolated((1, 2), {"lo"})
            links.assert_not_called()

    def test_unexpected_interface_blocked(self):
        with patch.object(lab, "nsid", return_value=(1, 2)), patch.object(lab, "links", return_value={"lo","eth0"}):
            with self.assertRaises(RuntimeError):
                lab.isolated((1, 3), {"lo"})

    def test_default_route_blocked(self):
        with patch.object(lab, "nsid", return_value=(1, 2)), patch.object(lab, "links", return_value={"lo"}), patch.object(lab,"run",return_value=subprocess.CompletedProcess([],0,'[{"dst":"default"}]',"")):
            with self.assertRaises(RuntimeError):
                lab.isolated((1, 3), {"lo"})

    def test_transaction_only_own_table(self):
        c = lab.config(0, blocked=lab.CLIENT)
        s = lab.transaction(c, True)
        self.assertTrue(s.startswith("delete table inet boos_anti_cc_lab\n"))
        self.assertNotIn(" drop", s)
        self.assertNotIn("flush ruleset", s)

    def test_check_before_apply(self):
        with patch.object(lab, "run") as run:
            lab.apply(lab.config(2), True)
            self.assertEqual(run.call_args_list[0].args[0], ["nft","-c","-f","-"])
            self.assertEqual(run.call_args_list[1].args[0], ["nft","-f","-"])
            self.assertEqual(run.call_args_list[0].args[1],run.call_args_list[1].args[1])

    def test_check_failure_stops_apply(self):
        with patch.object(lab,"run",side_effect=RuntimeError("syntax")) as run:
            with self.assertRaises(RuntimeError):
                lab.apply(lab.config(2),True)
            run.assert_called_once()

    def test_drop_count_only_drop_rules(self):
        p={"nftables":[{"rule":{"expr":[{"counter":{"packets":3}},{"drop":None}]}},{"rule":{"expr":[{"counter":{"packets":8}},{"return":None}]}},{"rule":{"expr":[{"counter":{"packets":4}},{"drop":None}]}}]}
        self.assertEqual(lab.drop_count(p),7)

    def test_probe_refused_is_not_block_pass(self):
        with patch.object(lab,"run",return_value=subprocess.CompletedProcess([],11,"","refused")):
            with self.assertRaises(RuntimeError):
                lab.probe([],lab.SERVER[0],lab.PORT,False)

    def test_probe_timeout_is_expected_block(self):
        with patch.object(lab,"run",return_value=subprocess.CompletedProcess([],10,"","")):
            lab.probe([],lab.SERVER[0],lab.PORT,False)
            with self.assertRaises(RuntimeError):
                lab.probe([],lab.SERVER[0],lab.PORT,True)

    def test_missing_tools_no_commands(self):
        with patch.object(lab.shutil,"which",return_value=None),patch.object(lab,"run") as run:
            self.assertFalse(lab.preflight())
            run.assert_not_called()

    def test_nonroot_no_commands(self):
        with patch.object(lab.shutil,"which",return_value="/usr/bin/tool"),patch.object(lab.os,"geteuid",return_value=1000),patch.object(lab,"run") as run:
            self.assertFalse(lab.preflight())
            run.assert_not_called()

    def test_namespace_failure_no_fallback(self):
        with patch.object(lab.shutil,"which",return_value="/usr/bin/tool"),patch.object(lab.os,"geteuid",return_value=0),patch.object(lab,"run",return_value=subprocess.CompletedProcess([],1,"","denied")) as run:
            self.assertFalse(lab.preflight())
            run.assert_called_once()

if __name__=="__main__":
    unittest.main()
