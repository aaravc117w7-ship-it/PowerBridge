"""Bounded, isolated Playwright action sequences; no authenticated profile or writes."""
import argparse,json,urllib.parse
from pathlib import Path
from ultimatekit import browser_engine,browser_launch

def origin(url):
    u=urllib.parse.urlsplit(url)
    if u.scheme not in ("http","https") or not u.hostname or u.username or u.password:
        raise ValueError("Expected an explicit HTTP(S) URL without credentials")
    return u.scheme,u.hostname,u.port or (443 if u.scheme=="https" else 80)

def validate(steps):
    if not isinstance(steps,list) or not 1<=len(steps)<=12:
        raise ValueError("Expected 1..12 actions")
    allowed={"fill":{"action","selector","text"},"click":{"action","selector"},
             "read":{"action","selector"},"assert-text":{"action","selector","text"},
             "assert-value":{"action","selector","text"}}
    for step in steps:
        if not isinstance(step,dict) or step.get("action") not in allowed:
            raise ValueError("Unsupported browser action")
        action=step["action"]
        if set(step)!=allowed[action]:raise ValueError("Unexpected action fields")
        selector=step["selector"]
        if not isinstance(selector,str) or not selector.strip() or len(selector)>300 or any(ord(c)<32 for c in selector):
            raise ValueError("Invalid locator")
        if "text" in step and (not isinstance(step["text"],str) or len(step["text"])>1000):
            raise ValueError("Invalid action text")
    return steps

def run(url,steps,confirm_actions=False):
    allowed=origin(url)
    validate(steps)
    if not confirm_actions:raise ValueError("Explicit authorization for browser actions required")
    with browser_engine() as p:
        browser=browser_launch(p)
        try:
            ctx=browser.new_context(accept_downloads=False,service_workers="block")
            ctx.set_default_timeout(5000)
            blocked=[]
            def route(r):
                try:
                    allowed_request=r.request.method in ("GET","HEAD") and origin(r.request.url)==allowed
                except ValueError:allowed_request=False
                if not allowed_request:
                    blocked.append("method_or_origin")
                    r.abort()
                    return
                try:
                    response=r.fetch(max_redirects=0,timeout=8000)
                    if 300<=response.status<400 and response.status!=304:
                        blocked.append("redirect");r.abort()
                    else:r.fulfill(response=response)
                except Exception:
                    blocked.append("request_failed");r.abort()
            ctx.route("**/*",route)
            ctx.route_web_socket("**/*",lambda ws:ws.close())
            page=ctx.new_page()
            def on_page(extra):
                if extra!=page:extra.close()
            ctx.on("page",on_page)
            response=page.goto(url,wait_until="domcontentloaded",timeout=12000)
            if not response or response.status>=400:
                raise ValueError("Initial navigation failed")
            results=[]
            for i,step in enumerate(steps):
                if origin(page.url)!=allowed:raise ValueError("Navigation left approved origin")
                action=step["action"]
                loc=page.locator(step["selector"])
                if action=="fill":loc.fill(step["text"],timeout=5000)
                elif action=="click":loc.click(timeout=5000)
                elif action=="read":
                    value=loc.inner_text(timeout=5000)
                    results.append({"step":i+1,"action":action,"text":value[:1000],"truncated":len(value)>1000});continue
                elif action=="assert-text":
                    if step["text"] not in loc.inner_text(timeout=5000):
                        raise ValueError("Text assertion failed")
                elif action=="assert-value":
                    if step["text"]!=loc.input_value(timeout=5000):
                        raise ValueError("Value assertion failed")
                results.append({"step":i+1,"action":action,"passed":True})
            return {"completed":True,"actions":results,"blocked_requests":len(blocked),
                    "isolated":True,"network_policy":"same-origin GET/HEAD; no redirects or WebSockets",
                    "output_untrusted":True}
        finally:browser.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("url");p.add_argument("plan");p.add_argument("--confirm-actions",action="store_true")
    a=p.parse_args()
    try:
        if not a.confirm_actions:raise ValueError("Explicit authorization required")
        plan=Path(a.plan)
        if not plan.is_file() or plan.stat().st_size>20_000:raise ValueError("Invalid plan file")
        result=run(a.url,json.loads(plan.read_text(encoding="utf-8-sig")),a.confirm_actions)
        print(json.dumps(result,ensure_ascii=True,separators=(",",":")));return 0
    except Exception as exc:
        print(json.dumps({"error":type(exc).__name__}));return 1
if __name__=="__main__":raise SystemExit(main())
