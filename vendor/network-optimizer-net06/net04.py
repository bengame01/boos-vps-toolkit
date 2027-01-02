"""Interactive read-only network optimization preview; no system writes or traffic."""
import ipaddress
import pathlib
import re
import sys
import net02
import net03
import net05
import net06

COMMANDS = {"menu", "route-import", "family-status"}
MENU = {
    "01": "自動識別網絡及電訊商（本機／ASN 線索）",
    "02": "中國移動網絡優化（預覽）",
    "03": "中國聯通網絡優化（預覽）",
    "04": "中國電信網絡優化（預覽）",
    "05": "中國廣電網絡優化（預覽）",
    "06": "四大電訊商綜合測速（Dry Run）",
    "07": "去程及回程路由檢測（計劃／離線匯入）",
    "08": "BBR + FQ 網絡優化（預覽）",
    "09": "TCP 智能優化（預覽）",
    "10": "MTU 智能檢測（預覽）",
    "11": "智能推薦最佳優化方案（離線報告）",
    "12": "優化前後效能比較（離線報告）",
    "13": "備份及還原（建立基線／預覽）",
    "14": "恢復原始網絡設定（模擬）",
    "15": "自動更新（離線完整性預檢）",
    "16": "隔離優化實驗室（預覽／獨立命令）",
    "17": "核對主機基線（唯讀）",
    "00": "返回主選單",
}
CARRIERS = dict(zip(("02","03","04","05"), ("CMCC","CUCC","CTCC","CBN")))
CITY = {"北京","上海","广州","廣州","成都","深圳","杭州","南京","武汉","武漢","重庆","重慶"}
LABELS = {"电信":"CTCC","電信":"CTCC","联通":"CUCC","聯通":"CUCC","移动":"CMCC","移動":"CMCC","广电":"CBN","廣電":"CBN"}
# Exact allowlist: imported classifications are third-party claims, never asserted as observed AS paths.
ROUTES = {"电信163":"163","電信163":"163","联通4837":"4837","聯通4837":"4837","移动CMI":"CMI","移動CMI":"CMI",
          "电信CN2":"CN2","電信CN2":"CN2","联通9929":"9929","聯通9929":"9929"}
def family_status(inv):
    counts=inv["default_route_counts"]
    return {"families":{str(f):{"default_routes":counts.get(str(f)), "status":"candidate" if counts.get(str(f)) else ("absent-default" if counts.get(str(f))==0 else "unknown")} for f in (4,6)},
            "ipv6_required":False,"carrier":"UNKNOWN","note":"預設路由不證明公網可達或電訊商；可只測 IPv4 或 IPv6。", "network_packets_sent":0}
def route_import(path):
    p=pathlib.Path(path)
    if not p.is_file() or p.stat().st_size>128000: raise ValueError("缺少或過大路由報告")
    rows=[]; unrecognized=0
    for line in p.read_text().splitlines():
        # strip only SGR color sequences; do not echo untrusted terminal content
        line=re.sub(r"\x1b\[[0-9;]*m","",line).strip()
        m=re.fullmatch(r"(\S+?)("+ "|".join(LABELS)+r")\s+(\S+)\s+(\S+)\s+\[([^\]]+)\]",line)
        if not m: continue
        city,carrier,addr,route,tier=m.groups()
        if city not in CITY or route not in ROUTES or tier not in ("普通线路","普通線路","优质线路","優質線路"): unrecognized+=1; continue
        try: address=ipaddress.ip_address(addr)
        except ValueError: unrecognized+=1; continue
        c=LABELS[carrier]
        if not route.startswith(carrier): unrecognized+=1; continue
        rows.append({"city":city,"carrier":c,"family":address.version,"reported_route":ROUTES[route],"reported_tier":tier})
    if not rows: raise ValueError("沒有可識別路由資料；不猜測")
    return {"mode":"offline-import","source":"third-party-text-unverified","direction":"claimed VPS-to-target only","rows":rows,
            "carrier_coverage":{c:sum(r["carrier"]==c for r in rows) for c in CARRIERS.values()},"unrecognized_rows":unrecognized,
            "throughput_verified":False,"network_packets_sent":0,"note":"文字報告不證明反方向、實際客戶電訊商或速度；廣電缺樣本不借用移動。"}
def show(base):
    print("BOOS Network Optimizer v"+base.VERSION+" | NET-06 DRY RUN")
    for k,v in MENU.items(): print(k+". "+v)
def ask(label):
    value=input(label+"：").strip()
    if not value: raise ValueError("未輸入資料")
    return value
def choice_action(key,base):
    if key=="01":
        inv=base.inventory()
        base.output({"platform":__import__("platform").machine(),"inventory":inv,"family":family_status(inv)})
        a=input("已核實的客戶端 ASN（留空＝未知）：").strip()
        if a:
            values=[int(x.upper().removeprefix("AS")) for x in a.split()]
            if not 1<=len(values)<=16 or any(not 1<=v<=4294967295 for v in values): raise ValueError("ASN 無效")
            base.output(base.classify(values))
    elif key in CARRIERS: base.output(base.plan(base.inventory(),CARRIERS[key]))
    elif key=="06": base.output(net02.dry_run(net02.load_json(ask("測試 CONFIG.json 路徑"))))
    elif key=="07":
        mode=ask("1=測試計劃 2=離線路由匯入")
        if mode=="1": base.output(net02.dry_run(net02.load_json(ask("CONFIG.json 路徑"))))
        elif mode=="2": base.output(route_import(ask("路由文字報告路徑")))
        else: raise ValueError("無效選項")
    elif key in ("08","09","10"):
        inv=base.inventory(); s=inv["sysctl"]; plan=base.plan(inv,"UNKNOWN")
        if key=="08": result={}
        elif key=="09": result={"current":{k:s.get(k) for k in base.KEYS[4:8]},"candidate":{},"note":"保留 TCP autotuning；需量度 BDP 與記憶體，沒有固定最佳值"}
        else: result={"interface_mtu":inv["interface_mtu"],"tcp_mtu_probing":s.get(base.KEYS[3]),"candidate":{k:v for k,v in plan["candidate"].items() if k==base.KEYS[3]},"note":"未實測 PMTU；不降低介面 MTU，不強制 IPv6"}
        if key=="08":
            net06.print_diagnosis(net06.diagnose(inv,base.run))
        else:base.output({"mode":"dry-run","apply_supported":False,**result})
    elif key=="11": base.output(net02.recommend(net02.load_json(ask("實測 REPORT.json 路徑"))))
    elif key=="12":
        p=net02.load_json(ask("A/B PLAN.json 路徑"))
        base.output(net03.compare_records(p,[net02.load_json(ask(phase+" RECORD.json 路徑")) for phase in net03.PHASES]))
    elif key=="13":
        mode=ask("1=建立本機基線檔 2=模擬還原預覽")
        if mode=="1":
            result=net03.capture(ask("DUT 名稱"),ask("介面名稱"),base)
            path=ask("新 JSON 檔路徑（不覆蓋）")
            base.write_new(path,result); base.output(result)
        elif mode=="2":
            s=base.validate_snapshot(net02.load_json(ask("PLAN SNAPSHOT.json 路徑")))
            base.output(base.rollback_preview(s,base.inventory()["sysctl"]))
        else: raise ValueError("無效選項")
    elif key=="14": base.output(net03.scenarios())
    elif key=="15": base.output(base.update_preview(ask("本地發行目錄")))
    elif key=="16": base.output(net05.lab_plan("bbr",None))
    elif key=="17": net06.print_baseline(net06.baseline_check(net02.load_json(ask("基線 JSON 路徑")),base))
    else: raise ValueError("未知選項")
def menu(base, interactive=False):
    show(base)
    if not interactive and not (sys.stdin.isatty() and sys.stdout.isatty()): return
    while True:
        try:
            key=input("請輸入功能編號：").strip()
            if key.isascii() and key.isdigit() and len(key)==1: key=key.zfill(2)
            if key=="00": return
            choice_action(key,base)
        except (EOFError,KeyboardInterrupt): print("\n返回"); return
        except (ValueError,OSError,KeyError,TypeError) as exc:
            # Avoid echoing arbitrary terminal controls from file names or external input.
            print("未完成：",str(exc).encode("unicode_escape").decode("ascii") if any(ord(c)<32 or ord(c)==127 for c in str(exc)) else str(exc))
        show(base)
def add_cli(sub):
    a=sub.add_parser("menu");a.add_argument("--interactive",action="store_true",help="明確允許 stdin 互動")
    a=sub.add_parser("route-import");a.add_argument("report")
    sub.add_parser("family-status")
def dispatch(args,base):
    if args.cmd=="menu": menu(base,args.interactive)
    elif args.cmd=="route-import": base.output(route_import(args.report))
    elif args.cmd=="family-status": base.output(family_status(base.inventory()))
