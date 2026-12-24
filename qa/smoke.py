#!/usr/bin/env python3
"""Black-box checks. No target code, account, device state, or ordinary files are needed."""
import argparse, pathlib, re, subprocess, time, xml.etree.ElementTree as ET

FIX="qa.synthetic.document"
CALLER=FIX+"/.Caller"
A=None
def adb(*args):
    r=subprocess.run(["adb","-s","emulator-5554",*args],capture_output=True,timeout=35)
    if r.returncode:raise RuntimeError("adb command failed: "+args[0])
    return r.stdout.decode("utf-8",errors="replace")
def until(label,fn,seconds=35):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if value:=fn():return value
        time.sleep(.25)
    raise AssertionError("Timed out: "+label)
def top():
    dump=adb("shell","dumpsys","activity","activities")
    for line in dump.splitlines():
        if "resumedactivity" in line.lower():
            m=re.search(r"([\w.]+)/[\w.$]+",line)
            if m:return m.group(1)
    return ""
def nodes():
    path="/data/local/tmp/synthetic-qa.xml"
    adb("shell","rm","-f",path)
    try:
        adb("shell","uiautomator","dump",path)
        return list(ET.fromstring(adb("shell","cat",path)).iter("node"))
    except (RuntimeError, ET.ParseError):return []
def node(label):
    return next((n for n in nodes() if n.get("text")==label or n.get("content-desc")==label),None)
def has(label):return node(label) is not None
def tap_any(*labels):
    def find():
        for n in nodes():
            if n.get("enabled")!="false" and (n.get("text") in labels or n.get("content-desc") in labels):return n.attrib
    n=until("visible "+"/".join(labels),find)
    x1,y1,x2,y2=map(int,re.findall(r"\d+",n.get("bounds","")))
    assert x2>x1 and y2>y1
    adb("shell","input","tap",str((x1+x2)//2),str((y1+y2)//2))
def key(code):adb("shell","input","keyevent",code)
def shot(name):
    assert top() in (A.package,FIX), "unexpected foreground app; do not capture"
    path=A.evidence/(name+".png")
    p=subprocess.run(["adb","-s","emulator-5554","exec-out","screencap","-p"],capture_output=True,timeout=30,check=True)
    assert p.stdout.startswith(b"\x89PNG")
    path.write_bytes(p.stdout)
def open_pdf(method,document,own=True):
    # The synthetic provider grants the read URI through the Caller Activity.
    adb("shell","am","start","-W","-n",CALLER,"--es","target",A.package,
        "--es","method",method,"--es","document",document,"--ez","ownTask",str(own).lower())
    until("target foreground",lambda:top()==A.package)
def expect_page(count,page=1):
    until("preview page counter",lambda:has(f"Page {page} of {count}"))
def home_back(caller=False):
    key("KEYCODE_BACK")
    until("one Back to Home",lambda:has("No printer chosen yet"))
    key("KEYCODE_BACK")
    until("second Back leaves target",lambda:top()!=A.package)
    if caller:until("original caller restored",lambda:top()==FIX and has("Synthetic QA caller"))
def reset():
    adb("shell","am","force-stop",A.package);adb("shell","am","force-stop",FIX)
def sequential():
    reset()
    for method,document,count in [("view","one.pdf",1),("view","two.pdf",2),("send","one.pdf",1),("send","two.pdf",2),("send","two.pdf",2)]:
        open_pdf(method,document);expect_page(count)
    shot("sequential-latest")
    home_back()
    print("PASS repeated granted content VIEW/SEND; one Back home, two leave",flush=True)
def caller_task():
    for method in ("view","send"):
        reset();open_pdf(method,"two.pdf",False);expect_page(2);shot("caller-"+method);home_back(True)
    print("PASS independently launched caller task restored",flush=True)
def dirty():
    reset();open_pdf("view","two.pdf");expect_page(2)
    # A touchscreen emulator may not yet be in keyboard mode. Establish
    # actual focus on the preview's right-hand button before turning a page.
    def print_focused():
        n=node("Print")
        return n is not None and n.get("focused")=="true"
    for attempt in range(3):
        if print_focused():break
        n=node("Settings")
        key("KEYCODE_DPAD_RIGHT" if n is not None and n.get("focused")=="true" else "KEYCODE_DPAD_DOWN")
    until("Print focused before page turn",print_focused)
    expect_page(2)
    key("KEYCODE_DPAD_RIGHT");expect_page(2,2)
    open_pdf("send","one.pdf")
    until("draft replacement warning",lambda:has("Open another file?"))
    until("safe initial focus",lambda:(n:=node("Keep current")) is not None and n.get("focused")=="true")
    shot("dirty-keep-question")
    key("KEYCODE_DPAD_CENTER");expect_page(2,2)
    until("confirmation dismissed",lambda:not has("Open another file?"))
    open_pdf("view","one.pdf")
    until("second draft replacement warning",lambda:has("Open another file?"))
    key("KEYCODE_DPAD_RIGHT")
    until("explicit replace focus",lambda:(n:=node("Open new file")) is not None and n.get("focused")=="true")
    key("KEYCODE_DPAD_CENTER");expect_page(1);shot("dirty-replaced")
    home_back();print("PASS dirty preview Keep and explicit discard",flush=True)
def deferred():
    reset();open_pdf("view","two.pdf");expect_page(2)
    key("KEYCODE_MENU");until("options modal",lambda:has("Save as photos"))
    open_pdf("send","one.pdf")
    until("old modal retained",lambda:has("Save as photos"));shot("modal-still-open")
    key("KEYCODE_BACK");expect_page(1);shot("modal-deferred-result");home_back()
    print("PASS external share deferred while modal open",flush=True)
def active_job():
    reset();open_pdf("view","two.pdf");expect_page(2)
    tap_any("Print")
    until("printer picker",lambda:has("By IP address") or has("Add by IP address"))
    tap_any("By IP address","Add by IP address")
    until("manual address form",lambda:has("Printer IP address"))
    for code in ("1","0","STAR","0","STAR","2","STAR","2"):key("KEYCODE_"+code)
    # Wait for an actual enabled add action, not merely a displayed label.
    until("mock printer probed",lambda:(n:=node("Add printer")) is not None and n.get("enabled")=="true",45)
    tap_any("Add printer");expect_page(2)
    until("selected synthetic printer",lambda:any("Synthetic Loopback" in n.get("text","") for n in nodes()))
    tap_any("Print")
    until("cleartext confirmation",lambda:has("Print without encryption?"))
    tap_any("Print anyway")
    until("mock receives actual synthetic PDF",lambda:(A.mock/"job-started").is_file(),45)
    until("sending screen",lambda:has("Printing") or has("Sending"))
    shot("mock-running")
    assert not (A.mock/"job-finished").exists()
    open_pdf("send","one.pdf");expect_page(1);shot("mock-running-other-preview")
    assert not (A.mock/"finish").exists() and not (A.mock/"job-finished").exists()
    assert not any((A.mock/x).exists() for x in ("cancel-seen","job-disconnected","job-timeout"))
    key("KEYCODE_BACK")
    until("Home while mock job held",lambda:has("No printer chosen yet") or has("Synthetic Loopback"))
    key("KEYCODE_4")
    # The original job's title must be present within the queue, not just in the old screen.
    until("original two-page job visible in queue",lambda:has("two") or has("two.pdf"))
    shot("mock-original-queue")
    assert not any((A.mock/x).exists() for x in ("cancel-seen","job-disconnected","job-timeout","job-finished"))
    (A.mock/"finish").touch()
    until("mock completes only after explicit release",lambda:(A.mock/"job-finished").exists(),30)
    until("terminal success visible",lambda:has("Printed") or has("Sent to printer"),45)
    shot("mock-terminal")
    assert not any((A.mock/x).exists() for x in ("cancel-seen","job-disconnected","job-timeout"))
    print("PASS active original job survives external share, finishes only after mock release",flush=True)
def main():
    global A
    p=argparse.ArgumentParser();p.add_argument("--package",required=True);p.add_argument("--evidence",type=pathlib.Path,required=True);p.add_argument("--mock",type=pathlib.Path,required=True);A=p.parse_args()
    assert re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]+",A.package)
    A.evidence.mkdir(parents=True,exist_ok=True)
    assert (A.mock/"ready").is_file()
    for perm in ("READ_EXTERNAL_STORAGE","ACCESS_COARSE_LOCATION","ACCESS_FINE_LOCATION"):
        # Only grant permissions declared by target; this is a disposable emulator.
        if "android.permission."+perm in adb("shell","dumpsys","package",A.package):
            adb("shell","pm","grant",A.package,"android.permission."+perm)
    for test in (sequential,caller_task,dirty,deferred,active_job):
        try:test()
        except Exception:
            if top() in (A.package,FIX):shot("failure-"+test.__name__)
            raise
if __name__=="__main__":main()
