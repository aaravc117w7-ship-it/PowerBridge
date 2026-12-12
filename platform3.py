"""PowerBridge 3 additive local orchestration toolkit."""
from __future__ import annotations
import argparse
import ctypes
from contextlib import contextmanager
import hashlib
import html
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import sys
import time
import uuid
import devkit

VERSION = "3.0"
COMMANDS = ("git","rg","ffmpeg","ffprobe","node","uv","composio","rtk","graphify","ruff","pyright","n8n","blender")
PACKAGES = ("playwright","pywinauto","pyautogui","mss","psutil","tree_sitter","httpx","mcp","pytest")
def capabilities():
    return {"version":VERSION,"executables":{x:bool(shutil.which(x)) for x in COMMANDS},
            "packages":{x:importlib.util.find_spec(x) is not None for x in PACKAGES},
            "native_mcp_added":False}

def gateway():
    path = Path.home()/".claude"/"settings.json"
    try:
        from urllib.parse import urlsplit
        env=json.loads(path.read_text(encoding="utf-8-sig")).get("env",{})
        u=urlsplit(env.get("ANTHROPIC_BASE_URL",""))
        if u.hostname not in ("127.0.0.1","localhost","::1"):
            return {"configured":bool(u.hostname),"local_probe":False}
        with socket.create_connection((u.hostname,u.port or 80),timeout=2):
            return {"configured":True,"local_probe":True,"reachable":True}
    except (OSError,ValueError,TypeError):
        return {"configured":path.exists(),"reachable":False}

def windows():
    if os.name!="nt": return {"available":False,"visible_windows":0}
    user=ctypes.windll.user32
    count=0
    @ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_void_p)
    def visit(hwnd,_):
        nonlocal count
        if user.IsWindowVisible(hwnd) and user.GetWindowTextLengthW(hwnd)>0: count+=1
        return True
    success=user.EnumWindows(visit,0)
    return {"available":bool(success),"visible_windows":count,"interactive_control":False}

def route(task):
    t=task.casefold()
    rules=[("desktop",("desktop","window","click","screen"),"Windows MCP / accessibility adapter (verify availability)"),
           ("browser",("browser","website","chrome"),"Playwright or connected browser (verify availability)"),
           ("media",("video","audio","render","short"),"FFmpeg / HyperFrames / authorized media provider"),
           ("coding",("code","repository","debug","python","test"),"DevKit / ripgrep / Graphify"),
           ("memory",("remember","memory","recall"),"Explicit scoped memory"),
           ("external",("youtube","email","api","github"),"Composio discovery")]
    hits=[{"module":name,"suggestion":hint} for name,words,hint in rules if any(w in t for w in words)]
    return {"recommendations":hits or [{"module":"core","suggestion":"Existing authorized PowerBridge tools"}],"advisory_only":True}

def state_dir():
    p=Path.home()/".powerbridge-devkit3"
    p.mkdir(exist_ok=True)
    return p

@contextmanager
def connect(path):
    db=sqlite3.connect(path,timeout=5)
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS memory(scope TEXT,key TEXT,value TEXT,updated INTEGER,PRIMARY KEY(scope,key))")
            yield db
    finally:
        db.close()

def valid(s,n):
    if not isinstance(s,str) or not s.strip() or len(s)>n or "\x00" in s: raise ValueError("invalid input")
    return s

def memory(path,action,scope,key="",value=""):
    scope=valid(scope,80)
    with connect(path) as db:
        if action=="save":
            key=valid(key,120); value=valid(value,2000)
            import re
            if re.search(r"(?i)(password|secret|api[_ -]?key|token)\s*[:=]|bearer\s+\S+|sk-[\w-]{8,}",value):
                raise ValueError("Potential secret; do not store credentials")
            db.execute("INSERT INTO memory VALUES(?,?,?,?) ON CONFLICT(scope,key) DO UPDATE SET value=excluded.value,updated=excluded.updated",(scope,key,value,int(time.time())))
            return {"saved":True}
        if action=="forget":
            return {"removed":db.execute("DELETE FROM memory WHERE scope=? AND key=?",(scope,valid(key,120))).rowcount}
        if action=="search":
            q=key.casefold()
            rows=db.execute("SELECT key,value FROM memory WHERE scope=? AND (instr(lower(key),?) OR instr(lower(value),?)) ORDER BY updated DESC LIMIT 21",(scope,q,q)).fetchall()
            return {"items":[{"key":k,"value":v} for k,v in rows[:20]],"limited":len(rows)>20}
        raise ValueError("unknown memory action")

def diagnostics(root):
    return {"capabilities":capabilities(),"gateway":gateway(),"desktop":windows(),
            "project":devkit.inventory(root,20),"disk_free_gib":round(shutil.disk_usage(root).free/2**30,2)}

def workflow(root, state):
    # Only fixed read-only operations; no executable instructions from stored data.
    job=uuid.uuid4().hex
    state=Path(state)
    state.mkdir(exist_ok=True)
    p=state/(job+".json")
    result={"id":job,"status":"running","steps":{}}
    def checkpoint():
        tmp=p.with_suffix(".tmp")
        tmp.write_text(json.dumps(result),encoding="utf-8")
        os.replace(tmp,p)
    checkpoint()
    for name,fn in (("capabilities",capabilities),("gateway",gateway),("desktop",windows),("inventory",lambda:devkit.inventory(root,20))):
        try: result["steps"][name]=fn()
        except (OSError,ValueError,RuntimeError) as exc: result["steps"][name]={"error":type(exc).__name__}
        checkpoint()
    result["status"]="finished" if not any("error" in v for v in result["steps"].values()) else "partial"
    checkpoint()
    return result

def dashboard(root,output):
    data=diagnostics(root)
    text=html.escape(json.dumps(data,indent=2))
    page='<!doctype html><html lang="en"><meta charset="utf-8"><title>PowerBridge 3 status</title><style>body{background:#101820;color:#e7eef8;font:16px system-ui;margin:40px}pre{background:#1c2938;padding:24px;overflow:auto;border-radius:12px}h1{color:#8bd5ff}</style><h1>PowerBridge 3.0 | Local diagnostics</h1><p>Static snapshot, not a live control panel.</p><pre>'+text+'</pre></html>'
    with Path(output).open("x",encoding="utf-8") as f: f.write(page)
    return {"created":True}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=".")
    sub=p.add_subparsers(dest="action",required=True)
    for name in ("capabilities","gateway","desktop","diagnostics","workflow"): sub.add_parser(name)
    x=sub.add_parser("route");x.add_argument("task")
    x=sub.add_parser("memory");x.add_argument("operation",choices=("save","search","forget"));x.add_argument("scope");x.add_argument("key",nargs="?",default="");x.add_argument("value",nargs="?",default="")
    x=sub.add_parser("dashboard");x.add_argument("output")
    a=p.parse_args()
    try:
        if a.action=="capabilities": r=capabilities()
        elif a.action=="gateway": r=gateway()
        elif a.action=="desktop": r=windows()
        elif a.action=="route": r=route(a.task)
        elif a.action=="memory": r=memory(state_dir()/"memory.sqlite3",a.operation,a.scope,a.key,a.value)
        elif a.action=="workflow": r=workflow(a.root,state_dir()/"jobs")
        elif a.action=="dashboard": r=dashboard(a.root,a.output)
        else: r=diagnostics(a.root)
        print(json.dumps(r,ensure_ascii=True,separators=(",",":")))
        return 0
    except (OSError,ValueError,sqlite3.Error) as exc:
        print(json.dumps({"error":type(exc).__name__,"message":str(exc)[:250]}))
        return 1
if __name__=="__main__": raise SystemExit(main())
