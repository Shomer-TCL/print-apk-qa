#!/usr/bin/env python3
"""Tiny loopback-only synthetic IPP endpoint; never sends to a printer."""
import argparse, http.server, pathlib, struct, time, os
from threading import Lock

P = struct.pack
MAX_BODY = 8 * 1024 * 1024
LOCK = Lock()
STATE = None

def attr(tag, name, value):
    n = name.encode("ascii")
    v = value.encode("ascii") if isinstance(value, str) else value
    return bytes([tag]) + P(">H", len(n)) + n + P(">H", len(v)) + v

def values(tag, name, items):
    return b"".join(attr(tag, name if i == 0 else "", value) for i,value in enumerate(items))
def num(value): return P(">i", value)
def printer():
    uri="ipp://10.0.2.2:631/ipp/print"
    return b"\x04" + b"".join([
        attr(0x42,"printer-name","Synthetic Loopback"),
        attr(0x41,"printer-make-and-model","Synthetic IPP PDF fixture"),
        attr(0x45,"printer-uri-supported",uri),
        attr(0x44,"uri-authentication-supported","none"),
        attr(0x44,"uri-security-supported","none"),
        values(0x44,"ipp-versions-supported",["1.1","2.0"]),
        values(0x23,"operations-supported",[num(x) for x in (2,4,8,9,10,11)]),
        attr(0x49,"document-format-default","application/pdf"),
        attr(0x49,"document-format-supported","application/pdf"),
        attr(0x23,"printer-state",num(3)),
        attr(0x44,"printer-state-reasons","none"),
        attr(0x22,"printer-is-accepting-jobs",b"\x01"),
        attr(0x21,"queued-job-count",num(0)),
        attr(0x22,"color-supported",b"\x01"),
        attr(0x33,"copies-supported",P(">ii",1,99)),
        values(0x44,"media-supported",["iso_a4_210x297mm","na_letter_8.5x11in"]),
        attr(0x44,"media-default","iso_a4_210x297mm"),
        values(0x44,"sides-supported",["one-sided","two-sided-long-edge"]),
        attr(0x44,"sides-default","one-sided"),
        values(0x44,"print-color-mode-supported",["monochrome","color"]),
        attr(0x44,"print-color-mode-default","color"),
        attr(0x32,"printer-resolution-supported",P(">iiB",300,300,3)),
        attr(0x32,"printer-resolution-default",P(">iiB",300,300,3)),
    ])

def job(state=9):
    return b"\x02" + attr(0x21,"job-id",num(1)) + attr(0x45,"job-uri","ipp://10.0.2.2:631/ipp/print/1") + attr(0x23,"job-state",num(state)) + attr(0x44,"job-state-reasons","none")

def response(req,status=0,body=b""):
    return req[:2]+P(">H",status)+req[4:8]+b"\x01"+attr(0x47,"attributes-charset","utf-8")+attr(0x48,"attributes-natural-language","en")+body+b"\x03"

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(self,*args): pass
    def read_body(self):
        if self.headers.get("Transfer-Encoding","").lower()=="chunked":
            result=bytearray()
            while True:
                size=int(self.rfile.readline(128).split(b";")[0],16)
                if size<0 or len(result)+size>MAX_BODY:raise ValueError()
                if not size:
                    self.rfile.readline(128)
                    return bytes(result)
                result.extend(self.rfile.read(size))
                if self.rfile.read(2)!=b"\r\n":raise ValueError()
        size=int(self.headers.get("Content-Length","0"))
        if not 8<=size<=MAX_BODY:raise ValueError()
        return self.rfile.read(size)
    def do_POST(self):
        try: req=self.read_body()
        except (ValueError, OSError):return self.send_error(400)
        if len(req)<8 or req[0] not in (1,2):return self.send_error(400)
        op=int.from_bytes(req[2:4],"big")
        if op==11: payload=response(req,body=printer())
        elif op==4: payload=response(req)
        elif op==2:
            # Strictly synthetic PDF; no body or document is logged or retained.
            if b"%PDF-" not in req:return self.send_error(400)
            with LOCK:
                if (STATE/"job-started").exists():return self.send_error(409)
                (STATE/"job-started").write_text("synthetic PDF received\n")
            end=time.monotonic()+90
            while not (STATE/"finish").is_file() and time.monotonic()<end:
                time.sleep(.1)
            if not (STATE/"finish").is_file():
                (STATE/"job-timeout").touch()
                payload=response(req,0x0500)
            else:
                payload=response(req,body=job())
                (STATE/"job-finished").touch()
        elif op==8:
            (STATE/"cancel-seen").touch()
            payload=response(req,body=job(7))
        elif op==9:payload=response(req,body=job(9 if (STATE/"job-finished").is_file() else 5))
        elif op==10:payload=response(req,body=job(9 if (STATE/"job-finished").is_file() else 5) if (STATE/"job-started").is_file() else b"")
        else:payload=response(req,0x0501)
        self.send_response(200); self.send_header("Content-Type","application/ipp"); self.send_header("Content-Length",str(len(payload)));self.end_headers()
        try:self.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError):
            if op==2:(STATE/"job-disconnected").touch()

def main():
    global STATE
    p=argparse.ArgumentParser();p.add_argument("--state",required=True,type=pathlib.Path);args=p.parse_args()
    STATE=args.state.resolve()
    if not STATE.is_dir():raise SystemExit("State directory missing")
    server=http.server.ThreadingHTTPServer(("127.0.0.1",631),Handler)
    # Guard against a non-loopback listener or outbound printer traffic.
    (STATE/"pid").write_text(str(os.getpid()))
    (STATE/"ready").touch()
    server.serve_forever()
if __name__=="__main__":main()
