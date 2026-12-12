"""Windows MCP integration through a bounded, local stdio session.
Read-only discovery and explicit, foreground-targeted interaction. No remote listener.
"""
import argparse
import asyncio
import base64
import ctypes
from ctypes import wintypes
import json
import re
from pathlib import Path
import shutil
from contextlib import asynccontextmanager
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

TOOLS=("Snapshot","Screenshot","Click","Type","Scroll","Move","Shortcut")

@asynccontextmanager
async def session():
    exe=shutil.which("windows-mcp")
    if not exe: raise RuntimeError("Windows MCP executable not found")
    args=["serve","--transport","stdio","--tools",",".join(TOOLS)]
    async with stdio_client(StdioServerParameters(command=exe,args=args)) as (r,w):
        async with ClientSession(r,w) as client:
            await client.initialize()
            yield client

def user32():
    u=ctypes.windll.user32
    u.GetForegroundWindow.restype=wintypes.HWND
    u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    u.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]
    u.GetAncestor.restype=wintypes.HWND
    u.WindowFromPoint.argtypes=[wintypes.POINT]
    u.WindowFromPoint.restype=wintypes.HWND
    return u

def foreground():
    u=user32()
    hwnd=u.GetForegroundWindow()
    pid=wintypes.DWORD()
    if hwnd:u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
    return {"handle":int(hwnd or 0),"pid":pid.value}

def guard(hwnd,pid,point=None):
    if hwnd<=0 or pid<=0 or foreground()!={"handle":hwnd,"pid":pid}:
        raise ValueError("Expected window is not foreground; no action taken")
    if point is not None:
        if len(point)!=2 or any(type(x) is not int for x in point):
            raise ValueError("Expected two integer screen coordinates")
        u=user32()
        hit=u.WindowFromPoint(wintypes.POINT(*point))
        if not hit or u.GetAncestor(hit,2)!=hwnd:
            raise ValueError("Point does not belong to expected window")

def error_flag(result):
    return bool(getattr(result,'is_error',getattr(result,'isError',False))) or any(re.match(r'(?i)\s*(?:error\b|failed\b|snapshot failed\b|screenshot failed\b|exception\b)',getattr(x,'text','')) for x in result.content if x.type=='text')

def summarize(result):
    return {"is_error":error_flag(result),"content_types":[x.type for x in result.content],
            "content_items":len(result.content)}

async def discover():
    async with session() as client:
        result=await client.list_tools()
        return {"tools":[t.name for t in result.tools],"transport":"stdio","available":True}

async def snapshot_check():
    async with session() as client:
        result=await client.call_tool("Snapshot",{"use_vision":False,"use_dom":False,"use_annotation":False,"use_ui_tree":False})
        return {"passed":not error_flag(result),**summarize(result)}

async def inspect(dom=False):
    async with session() as client:
        result=await client.call_tool("Snapshot",{"use_vision":False,"use_dom":dom,"use_annotation":False,"use_ui_tree":True})
        texts=[x.text for x in result.content if x.type=="text"]
        text="\n".join(texts)
        return {**summarize(result),"text":text[:6000],"truncated":len(text)>6000,"untrusted_ui_content":True}

async def capture(output):
    p=Path(output)
    if p.suffix.lower()!=".png" or p.exists(): raise ValueError("Choose a new .png file")
    async with session() as client:
        result=await client.call_tool("Screenshot",{"use_annotation":False})
        if error_flag(result): raise RuntimeError("Screenshot failed")
        image=next((x for x in result.content if x.type=="image" and getattr(x,"mime_type",getattr(x,"mimeType",None))=="image/png"),None)
        if image is None or len(image.data)>24*1024*1024:raise ValueError("PNG unavailable or too large")
        raw=base64.b64decode(image.data,validate=True)
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"): raise ValueError("Invalid PNG")
        with p.open("xb") as f:f.write(raw)
        return {"created":True,"bytes":len(raw),"local_only":True}

async def mcp_click(hwnd,pid,x,y):
    guard(hwnd,pid,[x,y])
    async with session() as client:
        guard(hwnd,pid,[x,y])
        result=await client.call_tool("Click",{"loc":[x,y],"button":"left","clicks":1})
        return {**summarize(result),"foreground_after":foreground(),"target_checked":True}

def native_move(hwnd,pid,x,y):
    guard(hwnd,pid,[x,y])
    u=user32()
    if not u.SetCursorPos(x,y):raise OSError("Cursor position not set")
    pos=wintypes.POINT()
    if not u.GetCursorPos(ctypes.byref(pos)) or (pos.x,pos.y)!=(x,y):
        raise OSError("Cursor verification failed")
    guard(hwnd,pid,[x,y])
    return {"position_verified":True,"target_checked":True}

def native_click(hwnd,pid,x,y):
    native_move(hwnd,pid,x,y)
    u=user32()
    u.mouse_event(2,0,0,0,0)
    u.mouse_event(4,0,0,0,0)
    return {"dispatched":True,"target_checked":True,"effect_requires_verification":True}

def native_scroll(hwnd,pid,x,y,steps):
    if type(steps) is not int or not -5<=steps<=5 or steps==0:
        raise ValueError("Scroll steps must be -5..-1 or 1..5")
    native_move(hwnd,pid,x,y)
    user32().mouse_event(0x0800,0,0,ctypes.c_uint32(120*steps).value,0)
    return {"dispatched":True,"target_checked":True,"effect_requires_verification":True}

class KeyInput(ctypes.Structure):
    _fields_=[("vk",wintypes.WORD),("scan",wintypes.WORD),("flags",wintypes.DWORD),("time",wintypes.DWORD),("extra",wintypes.WPARAM)]
class MouseInput(ctypes.Structure):
    _fields_=[("dx",wintypes.LONG),("dy",wintypes.LONG),("data",wintypes.DWORD),("flags",wintypes.DWORD),("time",wintypes.DWORD),("extra",wintypes.WPARAM)]
class HardwareInput(ctypes.Structure):
    _fields_=[("message",wintypes.DWORD),("low",wintypes.WORD),("high",wintypes.WORD)]
class InputUnion(ctypes.Union):
    _fields_=[("key",KeyInput),("mouse",MouseInput),("hardware",HardwareInput)]
class Input(ctypes.Structure):
    _fields_=[("kind",wintypes.DWORD),("value",InputUnion)]

def keyboard(hwnd,pid,keys):
    guard(hwnd,pid)
    events=(Input*len(keys))()
    for i,(vk,scan,flags) in enumerate(keys):
        events[i].kind=1
        events[i].value.key=KeyInput(vk,scan,flags,0,0)
    u=user32()
    u.SendInput.argtypes=[wintypes.UINT,ctypes.POINTER(Input),ctypes.c_int]
    u.SendInput.restype=wintypes.UINT
    sent=u.SendInput(len(events),events,ctypes.sizeof(Input))
    if sent!=len(events):raise OSError("Not all keyboard events were accepted")
    return {"dispatched":True,"events":sent,"target_checked":True,"effect_requires_verification":True}

def native_type(hwnd,pid,text):
    if not text or len(text)>1000 or any(ord(c)<32 or ord(c)==127 for c in text):
        raise ValueError("Use 1..1000 printable characters; no control characters or secrets")
    raw=text.encode("utf-16-le")
    keys=[]
    for i in range(0,len(raw),2):
        unit=int.from_bytes(raw[i:i+2],"little")
        keys.extend([(0,unit,4),(0,unit,6)])
    return keyboard(hwnd,pid,keys)

def native_key(hwnd,pid,key):
    # Single navigation keystrokes only; no command-launch or arbitrary multi-key sequence.
    allowed={"tab":9,"escape":27,"left":37,"up":38,"right":39,"down":40,
             "home":36,"end":35,"pageup":33,"pagedown":34}
    code=allowed.get(key.casefold())
    if code is None:raise ValueError("Unsupported navigation key")
    return keyboard(hwnd,pid,[(code,0,0),(code,0,2)])

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("discover","snapshot-check","foreground"):sub.add_parser(name)
    q=sub.add_parser("inspect");q.add_argument("--dom",action="store_true")
    q=sub.add_parser("capture");q.add_argument("output")
    for name in ("click","move","scroll","mcp-click"):
        q=sub.add_parser(name)
        q.add_argument("--hwnd",type=int,required=True);q.add_argument("--pid",type=int,required=True)
        q.add_argument("--x",type=int,required=True);q.add_argument("--y",type=int,required=True)
        if name=="scroll":
            q.add_argument("--steps",type=int,required=True);q.add_argument("--experimental",action="store_true")
        if name=="mcp-click":q.add_argument("--experimental",action="store_true")
    for name in ("type","key"):
        q=sub.add_parser(name);q.add_argument("--hwnd",type=int,required=True);q.add_argument("--pid",type=int,required=True);q.add_argument("--experimental",action="store_true")
        if name=="type":q.add_argument("text")
        else:q.add_argument("key")
    a=p.parse_args()
    try:
        if a.command in ("scroll","type","key") and not a.experimental:raise ValueError("This input operation has not passed its live target verification")
        if a.command=="foreground":r=foreground()
        elif a.command=="click":r=native_click(a.hwnd,a.pid,a.x,a.y)
        elif a.command=="move":r=native_move(a.hwnd,a.pid,a.x,a.y)
        elif a.command=="scroll":r=native_scroll(a.hwnd,a.pid,a.x,a.y,a.steps)
        elif a.command=="type":r=native_type(a.hwnd,a.pid,a.text)
        elif a.command=="key":r=native_key(a.hwnd,a.pid,a.key)
        else:
            if a.command=="discover":c=discover()
            elif a.command=="snapshot-check":c=snapshot_check()
            elif a.command=="inspect":c=inspect(a.dom)
            elif a.command=="capture":c=capture(a.output)
            else:
                if not a.experimental:raise ValueError("Click is experimental and has not passed target activation verification")
                c=mcp_click(a.hwnd,a.pid,a.x,a.y)
            r=asyncio.run(asyncio.wait_for(c,timeout=25))
        print(json.dumps(r,ensure_ascii=True,separators=(",",":")))
        return 1 if r.get("is_error") or r.get("passed") is False else 0
    except Exception as exc:
        print(json.dumps({"error":type(exc).__name__,"note":"Operation not verified."}))
        return 1
if __name__=="__main__":raise SystemExit(main())
