"""Navigation-only regression tests; no service changes."""
import importlib.util
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import time
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class Navigation(unittest.TestCase):
    def test_ssh_menu_00(self):
        s=load("ssh_navigation","lib/ssh-root.py")
        with patch.object(s.os,"geteuid",return_value=0), patch.object(s.sys.stdin,"isatty",return_value=True), patch.object(s.sys.stdout,"isatty",return_value=True), patch.object(s,"Manager") as m, patch("builtins.input",return_value="00"):
            with self.assertRaises(SystemExit) as e:s.menu()
            self.assertEqual(e.exception.code,90)
            m.return_value.apply.assert_not_called()
    def test_ssh_menu_0(self):
        s=load("ssh_navigation","lib/ssh-root.py")
        with patch.object(s.os,"geteuid",return_value=0), patch.object(s.sys.stdin,"isatty",return_value=True), patch.object(s.sys.stdout,"isatty",return_value=True), patch.object(s,"Manager") as m, patch("builtins.input",return_value="0"):
            self.assertIsNone(s.menu())
            m.return_value.apply.assert_not_called()
    def test_uninstall_nav_never_deletes(self):
        u=load("uninstall_navigation","lib/uninstall.py")
        with patch.object(u.sys,"argv",["uninstall.py"]),patch.object(u.os,"geteuid",return_value=0),patch.object(u.sys.stdin,"isatty",return_value=True),patch.object(u.sys.stdout,"isatty",return_value=True),patch.object(u,"uninstall") as remove:
            for value,code in (("0",4),("00",90)):
                with patch("builtins.input",return_value=value):self.assertEqual(u.main(),code)
            remove.assert_not_called()
    def session(self,actions,expect):
        pid,fd=pty.fork()
        if pid==0:
            os.chdir(ROOT)
            os.execv("/bin/bash",["bash","toolkit-menu"])
        done=False
        try:
            pending=b""
            for marker,answer in actions:
                deadline=time.monotonic()+8
                while marker.encode() not in pending:
                    if time.monotonic()>deadline:self.fail("prompt not received: "+repr(pending[-1000:]))
                    if select.select([fd],[],[],0.1)[0]:
                        pending+=os.read(fd,65536)
                pending=pending.split(marker.encode(),1)[1]
                os.write(fd,answer)
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                finished,status=os.waitpid(pid,os.WNOHANG)
                if finished:
                    done=True
                    self.assertEqual(os.waitstatus_to_exitcode(status),expect)
                    return
                if select.select([fd],[],[],0.1)[0]:
                    try:os.read(fd,65536)
                    except OSError:pass
            self.fail("menu did not exit")
        finally:
            if not done:
                try:os.kill(pid,signal.SIGKILL)
                except ProcessLookupError:pass
                os.waitpid(pid,0)
            os.close(fd)
    def test_main_zero_exit(self):
        self.session([("請輸入功能編號：",b"0\n")],0)
    def test_main_double_zero_legacy_exit(self):
        self.session([("請輸入功能編號：",b"00\n")],0)
    def test_readonly_return(self):
        self.session([("請輸入功能編號：",b"06\n"),("Enter 返回選單",b"0\n"),("請輸入功能編號：",b"00\n")],0)
    def test_readonly_exit(self):
        self.session([("請輸入功能編號：",b"06\n"),("Enter 返回選單",b"00\n")],0)
    def test_socat_child_navigation(self):
        # Real routing functions and main loop, with a fake external manager
        # and install blocked. No actual installed module or root required.
        menu=(ROOT/"toolkit-menu").read_text()
        manage=menu.split("manage_action(){",1)[1].split("\naction(){",1)[0]
        modules=(ROOT/"lib/module-install.sh").read_text()
        loop=menu[menu.rindex("while true; do\n  menu"):]
        setup=r"""
MANAGE=1
BUNDLE=fixture
menu(){ echo MAIN_MENU; }
module_socat_path(){ :; }
bridge_plan(){ BRIDGE_CMD=(bash -c '[[ $BOOS_TOOLKIT_NAV == 1 ]] || exit 81; echo CHILD_MENU; read -r key; case "$key" in 0) exit 0;; 00) exit 90;; *) exit 82;; esac'); }
bridge_exec(){ "$@"; }
module_markers(){ return 0; }
module_install(){ exit 83; }
action(){ manage_action socat; }
"""
        script=setup+"\nmanage_action(){"+manage+"\nmodule_open(){"+modules.split("module_open(){",1)[1]+"\n"+loop
        for keys, count in (("02\n0\n00\n",2),("02\n00\n",1)):
            result=subprocess.run(["bash","-c",script],input=keys,text=True,capture_output=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(result.stdout.count("MAIN_MENU"),count,result.stdout)
            self.assertEqual(result.stdout.count("CHILD_MENU"),1,result.stdout)
    def test_ctrl_c(self):
        self.session([("請輸入功能編號：",b"\x03")],130)

if __name__=="__main__":unittest.main()
