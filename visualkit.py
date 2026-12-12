"""Bounded local image preview for an explicitly authorized capture."""
import argparse,base64,hashlib,io,json,tempfile,ctypes
from pathlib import Path
MAX_SOURCE=24*1024*1024
MAX_PIXELS=16_000_000
MAX_PREVIEW=45_000

def preview(path,max_width=1000,max_height=700,max_bytes=MAX_PREVIEW):
    from PIL import Image,ImageOps
    if not 32<=max_width<=1600 or not 32<=max_height<=1200 or not 1000<=max_bytes<=MAX_PREVIEW:
        raise ValueError("Invalid preview bounds")
    p=Path(path)
    if not p.is_file() or p.stat().st_size>MAX_SOURCE:
        raise ValueError("Expected a bounded local image")
    with Image.open(p) as original:
        if original.format not in ("PNG","JPEG","WEBP") or original.width*original.height>MAX_PIXELS:
            raise ValueError("Unsupported image format or dimensions")
        if getattr(original,"n_frames",1)!=1:
            raise ValueError("Animated input is not supported")
        img=ImageOps.exif_transpose(original).convert("RGB")
        source=img.size
        img.thumbnail((max_width,max_height))
        for size_pass in range(7):
            for fmt,quality in (("PNG",None),("JPEG",85),("JPEG",70),("JPEG",50)):
                out=io.BytesIO()
                if fmt=="PNG":img.save(out,format=fmt,optimize=True)
                else:img.save(out,format=fmt,quality=quality,optimize=True)
                raw=out.getvalue()
                if len(raw)<=max_bytes:
                    return {"mime":"image/png" if fmt=="PNG" else "image/jpeg",
                            "width":img.width,"height":img.height,"source_width":source[0],
                            "source_height":source[1],"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                            "data":base64.b64encode(raw).decode("ascii"),"preview_only":True}
            img.thumbnail((max(1,int(img.width*.75)),max(1,int(img.height*.75))))
        raise ValueError("Image could not fit preview budget")

def window_preview(hwnd,pid,confirm_capture=False,max_width=1000,max_height=700,max_bytes=MAX_PREVIEW):
    if not confirm_capture:raise ValueError("Explicit authorization to capture and relay the selected window required")
    if hwnd<=0 or pid<=0:raise ValueError("Invalid target")
    from ctypes import wintypes
    from PIL import ImageGrab
    u=ctypes.windll.user32
    u.GetForegroundWindow.restype=wintypes.HWND
    u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    def verify():
        actual=u.GetForegroundWindow()
        owner=wintypes.DWORD()
        if actual:u.GetWindowThreadProcessId(actual,ctypes.byref(owner))
        if int(actual or 0)!=hwnd or owner.value!=pid:raise ValueError("Target is no longer foreground")
    verify()
    img=ImageGrab.grab(window=hwnd).convert("RGB")
    verify()
    if img.width*img.height>MAX_PIXELS:raise ValueError("Window exceeds capture limit")
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"window.png"
        img.save(path)
        result=preview(path,max_width,max_height,max_bytes)
    result["window_target_verified"]=True
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("path",nargs="?")
    p.add_argument("--window-handle",type=int)
    p.add_argument("--pid",type=int)
    p.add_argument("--confirm-capture",action="store_true")
    p.add_argument("--width",type=int,default=1000)
    p.add_argument("--height",type=int,default=700)
    p.add_argument("--bytes",type=int,default=MAX_PREVIEW)
    a=p.parse_args()
    try:
        if a.window_handle is not None:
            if a.path is not None or a.pid is None:raise ValueError("Specify one window and its process ID")
            result=window_preview(a.window_handle,a.pid,a.confirm_capture,a.width,a.height,a.bytes)
        else:
            if a.path is None:raise ValueError("Image path required")
            result=preview(a.path,a.width,a.height,a.bytes)
        print(json.dumps(result,separators=(",",":")))
        return 0
    except Exception as exc:
        print(json.dumps({"error":type(exc).__name__}))
        return 1
if __name__=="__main__":raise SystemExit(main())
