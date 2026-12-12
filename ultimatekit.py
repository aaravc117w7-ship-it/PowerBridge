"""Explicit, bounded PowerBridge extensions. No autonomous execution or live-profile browser access."""
from __future__ import annotations
import argparse
import ctypes
import html
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import urllib.error
import devkit

MAX_TEXT = 6000
MAX_CATALOG = 2 * 1024 * 1024
def bounded_json(path, maximum=MAX_CATALOG):
    p=Path(path)
    if p.stat().st_size>maximum: raise ValueError("JSON input exceeds size limit")
    return json.loads(p.read_text(encoding="utf-8-sig"))

def token_benchmark(root,path,query,encoding="o200k_base"):
    import tiktoken
    p=devkit.file_path(root,path)
    raw=devkit.bounded_bytes(p).decode("utf-8-sig")
    if encoding not in ("o200k_base","cl100k_base"): raise ValueError("Unsupported tokenizer")
    if not query or len(query)>200: raise ValueError("Query must contain 1..200 characters")
    enc=tiktoken.get_encoding(encoding)
    relevant=[{"line":i,"text":devkit.clip(line)} for i,line in enumerate(raw.splitlines(),1) if query.casefold() in line.casefold()]
    payload=json.dumps({"path":path,"matches":relevant[:50],"limited":len(relevant)>50},ensure_ascii=True,separators=(",",":"))
    original=len(enc.encode_ordinary(raw))
    compact=len(enc.encode_ordinary(payload))
    return {"encoding":encoding,"source_tokens":original,"retrieval_tokens":compact,
            "reduction_percent":round(100*(original-compact)/max(original,1),2),
            "matches":len(relevant),"limited":len(relevant)>50,
            "note":"Tokenizer counts for different amounts of content; not actual ChatGPT usage or equivalent information."}

def syntax(root,path):
    from tree_sitter import Language,Parser
    import tree_sitter_python
    p=devkit.file_path(root,path)
    if p.suffix.casefold() not in (".py",".pyi"): raise ValueError("Python grammar only")
    raw=devkit.bounded_bytes(p)
    raw=raw.decode("utf-8-sig").encode("utf-8")
    parser=Parser(Language(tree_sitter_python.language()))
    tree=parser.parse(raw)
    stack=[tree.root_node];errors=[]
    while stack and len(errors)<30:
        node=stack.pop()
        if node.is_error or node.is_missing:
            errors.append({"kind":node.type,"line":node.start_point.row+1,"column":node.start_point.column+1})
        if node.has_error:
            stack.extend(reversed(node.children))
    return {"path":path,"grammar":"python","has_errors":tree.root_node.has_error,"errors":errors,"limited":bool(stack)}

def select_skills(root,task,limit=5):
    if not 1<=limit<=10 or len(task)>1000: raise ValueError("Invalid task or limit")
    terms=set(re.findall(r"[a-z0-9_-]{3,}",task.casefold()))
    index=devkit.skills(root,50)
    rows=[]
    for skill in index["skills"]:
        name=set(re.findall(r"[a-z0-9_-]{3,}",skill["name"].casefold()))
        desc=set(re.findall(r"[a-z0-9_-]{3,}",skill.get("description","").casefold()))
        score=3*len(terms&name)+len(terms&desc)
        if score: rows.append({"score":score,**skill})
    rows.sort(key=lambda x:(-x["score"],x["name"]))
    return {"recommendations":rows[:limit],"index_limited":index["limited"],"advisory_only":True}

def rank_models(catalog,task,limit=5):
    if task not in ("coding","vision","reasoning","general","media"): raise ValueError("Unknown task category")
    if not isinstance(catalog,list) or len(catalog)>1000 or not 1<=limit<=10: raise ValueError("Invalid catalog or limit")
    rows=[]
    for m in catalog:
        if not isinstance(m,dict) or m.get("available") is not True or m.get("cost")!="free": continue
        caps=m.get("capabilities",[])
        if not isinstance(caps,list) or task not in caps: continue
        ident=m.get("id")
        if not isinstance(ident,str) or not ident or len(ident)>200: continue
        quality=m.get("quality",0);latency=m.get("latency_ms",10000)
        if not isinstance(quality,(int,float)) or not 0<=quality<=100: continue
        if not isinstance(latency,(int,float)) or not 0<=latency<=600000: continue
        rows.append({"id":ident,"quality":quality,"latency_ms":latency})
    rows.sort(key=lambda x:(-x["quality"],x["latency_ms"],x["id"]))
    return {"task":task,"candidates":rows[:limit],"excluded_unverified_cost":True,"advisory_only":True,
            "note":"Availability, price and quality are supplied catalog metadata; not independently verified."}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def fetch_catalog(port,headers=None):
    if not 1<=port<=65535: raise ValueError("Invalid local port")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    url=f"http://127.0.0.1:{port}/v1/models"
    try:
        with opener.open(urllib.request.Request(url,headers={"Accept":"application/json",**(headers or {})}),timeout=5) as response:
            data=response.read(MAX_CATALOG+1)
        if len(data)>MAX_CATALOG: raise ValueError("Catalog exceeds limit")
        obj=json.loads(data)
        entries=obj.get("data",[])
        if not isinstance(entries,list): raise ValueError("Unexpected catalog shape")
        ids=[m["id"] for m in entries if isinstance(m,dict) and isinstance(m.get("id"),str) and len(m["id"])<=200]
        return {"reachable":True,"models":ids[:100],"total":len(ids),"limited":len(ids)>100,"pricing_verified":False}
    except urllib.error.HTTPError as exc:
        return {"reachable":True,"http_status":exc.code,"catalog_available":False}
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        return {"reachable":False,"error":type(exc).__name__}

def model_catalog(port):
    return fetch_catalog(port)

def configured_catalog(config=None):
    p=Path(config) if config is not None else Path.home()/".claude"/"settings.json"
    cfg=bounded_json(p)
    env=cfg.get("env",{})
    u=urllib.parse.urlsplit(env.get("ANTHROPIC_BASE_URL",""))
    if u.scheme!="http" or u.hostname not in ("127.0.0.1","localhost") or u.username or u.password:
        raise ValueError("Configured provider must be local HTTP without embedded credentials")
    headers={}
    if env.get("ANTHROPIC_AUTH_TOKEN"):
        headers["Authorization"]="Bearer "+env["ANTHROPIC_AUTH_TOKEN"]
    elif env.get("ANTHROPIC_API_KEY"):
        headers["x-api-key"]=env["ANTHROPIC_API_KEY"]
    # Only the already-configured loopback provider receives its existing credential.
    # No credential, configuration data or response headers are returned.
    return fetch_catalog(u.port or 80,headers)

def browser_engine():
    from playwright.sync_api import sync_playwright
    return sync_playwright()

def browser_launch(p):
    # Managed Chromium headless shell passed the isolated Windows job test.
    # Never disable the sandbox or reuse a logged-in browser profile.
    return p.chromium.launch(headless=True,chromium_sandbox=True,timeout=10000)

def browser_selftest():
    with browser_engine() as p:
        browser=browser_launch(p)
        try:
            context=browser.new_context(accept_downloads=False,service_workers="block")
            context.set_default_timeout(5000)
            context.route("**/*",lambda route:route.abort())
            page=context.new_page()
            page.set_content('<label for="name">Name</label><input id="name"><button onclick="document.getElementById(\'result\').textContent=document.getElementById(\'name\').value">Apply</button><p id="result"></p>')
            page.get_by_label("Name").fill("PowerBridge")
            page.get_by_role("button",name="Apply").click(timeout=3000)
            return {"passed":page.locator("#result").inner_text()=="PowerBridge","isolated":True,"network_blocked":True}
        finally: browser.close()

def browser_inspect(url):
    u=urllib.parse.urlsplit(url)
    if u.scheme not in ("https","http") or not u.hostname or u.username or u.password:
        raise ValueError("Use an explicit HTTP(S) URL without embedded credentials")
    with browser_engine() as p:
        browser=browser_launch(p)
        try:
            ctx=browser.new_context(accept_downloads=False,service_workers="block",java_script_enabled=False)
            ctx.set_default_timeout(5000)
            # Do not attach to any existing user profile or perform form submissions.
            def origin(value):
                x=urllib.parse.urlsplit(value)
                return (x.scheme,x.hostname,x.port or (443 if x.scheme=="https" else 80))
            allowed=origin(url)
            def gate(r):
                try:
                    permitted=(r.request.method in ("GET","HEAD") and origin(r.request.url)==allowed)
                except ValueError:
                    permitted=False
                if not permitted:
                    r.abort()
                    return
                try:
                    # Fetch without redirect following; deny redirects instead of
                    # accidentally leaving the caller-specified origin.
                    response=r.fetch(max_redirects=0,timeout=10000)
                    if 300<=response.status<400 and response.status!=304:
                        r.abort()
                    else:r.fulfill(response=response)
                except Exception:
                    r.abort()
            ctx.route("**/*",gate)
            page=ctx.new_page()
            resp=page.goto(url,wait_until="domcontentloaded",timeout=12000)
            body=page.locator("body").inner_text(timeout=5000)
            return {"status":resp.status if resp else None,"title":page.title()[:200],"text":body[:MAX_TEXT],
                    "truncated":len(body)>MAX_TEXT,"isolated":True,"javascript_enabled":False}
        finally: browser.close()

def desktop_windows():
    if os.name!="nt": return {"available":False,"windows":[]}
    user=ctypes.windll.user32
    user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowTextLengthW.argtypes=[wintypes.HWND]
    user.IsWindowVisible.argtypes=[wintypes.HWND]
    user.GetClassNameW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    rows=[]
    @ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    def visit(hwnd,_):
        if user.IsWindowVisible(hwnd) and user.GetWindowTextLengthW(hwnd)>0 and len(rows)<50:
            pid=wintypes.DWORD()
            user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            name=ctypes.create_unicode_buffer(128)
            user.GetClassNameW(hwnd,name,len(name))
            rows.append({"handle":int(hwnd),"pid":pid.value,"class":name.value})
        return True
    user.EnumWindows(visit,0)
    return {"available":True,"windows":rows,"titles_omitted":True,"limited":len(rows)==50}

def media_probe(path):
    p=Path(path).resolve(strict=True)
    if not p.is_file() or p.suffix.casefold() not in (".mp4",".webm",".mov",".mkv",".wav",".mp3",".m4a",".flac"): raise ValueError("Expected local media file")
    exe=shutil.which("ffprobe")
    if not exe: raise ValueError("ffprobe unavailable")
    proc=subprocess.run([exe,"-v","error","-protocol_whitelist","file,pipe","-show_entries","format=duration,size:stream=codec_type,codec_name,width,height","-of","json",str(p)],capture_output=True,timeout=20)
    if proc.returncode: raise ValueError("Media probe failed")
    data=json.loads(proc.stdout)
    return {"streams":data.get("streams",[])[:20],"format":data.get("format",{})}

def media_selftest():
    exe=shutil.which("ffmpeg")
    if not exe: raise ValueError("ffmpeg unavailable")
    with tempfile.TemporaryDirectory() as tmp:
        output=Path(tmp)/"test.mp4"
        cmd=[exe,"-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=10","-t","1","-c:v","mpeg4","-threads","1",str(output)]
        result=subprocess.run(cmd,capture_output=True,timeout=20)
        if result.returncode: raise ValueError("Local sample render failed")
        data=media_probe(output)
        return {"passed":any(s.get("codec_type")=="video" for s in data["streams"]),"probe":data,"external_services":False}

def render_vertical(source,output,seconds=10):
    src=Path(source).resolve(strict=True)
    dst=Path(output).absolute()
    if not src.is_file() or src.suffix.casefold() not in (".mp4",".mov",".webm",".mkv"):
        raise ValueError("Expected local video input")
    if dst.suffix.casefold()!=".mp4" or dst.exists() or not dst.parent.is_dir() or not 1<=seconds<=60:
        raise ValueError("Choose a new MP4 output and duration 1..60 seconds")
    exe=shutil.which("ffmpeg")
    if not exe:raise ValueError("FFmpeg unavailable")
    with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
        stage=Path(tmp)/"render.mp4"
        cmd=[exe,"-nostdin","-v","error","-protocol_whitelist","file,pipe","-i",str(src),"-t",str(seconds),"-map","0:v:0","-map","0:a:0?","-vf","scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2,setsar=1","-c:v","libx264","-preset","veryfast","-crf","23","-pix_fmt","yuv420p","-c:a","aac","-threads","2","-movflags","+faststart",str(stage)]
        proc=subprocess.run(cmd,capture_output=True,timeout=70)
        if proc.returncode:raise ValueError("Vertical video render failed")
        result=media_probe(stage)
        if not any(x.get("codec_type")=="video" and x.get("width")==720 and x.get("height")==1280 for x in result["streams"]):
            raise ValueError("Unexpected output dimensions")
        if dst.exists():raise FileExistsError("Output already exists")
        stage.rename(dst)
    return {"created":True,"width":720,"height":1280,"probe":result,"external_services":False}

def report(root,output):
    import platform3
    data=platform3.diagnostics(root)
    rows=[]
    for name,value in data.items():
        rows.append("<details open><summary>"+html.escape(name)+"</summary><pre>"+html.escape(json.dumps(value,indent=2))+"</pre></details>")
    page="""<!doctype html><html lang="en"><meta charset="utf-8"><title>PowerBridge local dashboard</title><style>body{font:16px system-ui;background:#0c1725;color:#ecf4ff;margin:32px;max-width:1100px}h1{color:#7ad8ff}details{background:#162a3d;margin:14px 0;padding:18px;border-radius:10px}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere}input{padding:10px;width:min(420px,90%);font:inherit}</style><h1>PowerBridge 3.0 | Diagnostics</h1><p>Local snapshot, no network or remote controls. Expand sections or filter the report.</p><label>Filter: <input id="search" type="search"></label>"""+ "".join(rows)+"""<script>document.getElementById('search').addEventListener('input',e=>{let q=e.target.value.toLowerCase();document.querySelectorAll('details').forEach(d=>d.hidden=!d.textContent.toLowerCase().includes(q));});</script></html>"""
    with Path(output).open("x",encoding="utf-8") as f:f.write(page)
    return {"created":True,"interactive_filter":True,"live_controls":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=".")
    p.add_argument("--experimental",action="store_true",help=argparse.SUPPRESS)
    s=p.add_subparsers(dest="action",required=True)
    q=s.add_parser("tokens");q.add_argument("path");q.add_argument("query");q.add_argument("--encoding",default="o200k_base")
    q=s.add_parser("syntax");q.add_argument("path")
    q=s.add_parser("skills");q.add_argument("task");q.add_argument("--limit",type=int,default=5)
    q=s.add_parser("model-route");q.add_argument("catalog");q.add_argument("task")
    q=s.add_parser("model-catalog");q.add_argument("port",type=int)
    q=s.add_parser("browser-inspect");q.add_argument("url")
    q=s.add_parser("media-probe");q.add_argument("path")
    q=s.add_parser("render-vertical");q.add_argument("source");q.add_argument("output");q.add_argument("--seconds",type=int,default=10)
    q=s.add_parser("report");q.add_argument("output")
    for name in ("browser-selftest","desktop-windows","media-selftest","configured-catalog"):s.add_parser(name)
    a=p.parse_args()
    try:
        if a.action=="tokens": result=token_benchmark(a.root,a.path,a.query,a.encoding)
        elif a.action=="syntax":result=syntax(a.root,a.path)
        elif a.action=="skills":result=select_skills(a.root,a.task,a.limit)
        elif a.action=="model-route":result=rank_models(bounded_json(a.catalog),a.task)
        elif a.action=="model-catalog":result=model_catalog(a.port)
        elif a.action=="configured-catalog":result=configured_catalog()
        elif a.action=="browser-inspect":result=browser_inspect(a.url)
        elif a.action=="browser-selftest":result=browser_selftest()
        elif a.action=="desktop-windows":result=desktop_windows()
        elif a.action=="media-probe":result=media_probe(a.path)
        elif a.action=="render-vertical":result=render_vertical(a.source,a.output,a.seconds)
        elif a.action=="report":result=report(a.root,a.output)
        else:result=media_selftest()
        print(json.dumps(result,ensure_ascii=True,separators=(",",":")))
        return 0 if result.get("passed",True) else 1
    except Exception as exc:
        # Avoid dumping third-party exception text, which can contain URLs or credentials.
        print(json.dumps({"error":type(exc).__name__}))
        return 1
if __name__=="__main__":raise SystemExit(main())
