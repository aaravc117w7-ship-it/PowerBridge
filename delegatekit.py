"""One-shot, explicitly authorized model delegation. No autonomous execution."""
import argparse,json,re,urllib.parse,urllib.request,urllib.error
from pathlib import Path

MAX_CATALOG=2*1024*1024
MAX_PROMPT=12_000
MAX_RESPONSE=64*1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def local_config(path=None):
    p=Path(path) if path else Path.home()/".claude"/"settings.json"
    if p.stat().st_size>MAX_CATALOG:raise ValueError("Configuration too large")
    env=json.loads(p.read_text(encoding="utf-8-sig")).get("env",{})
    u=urllib.parse.urlsplit(env.get("ANTHROPIC_BASE_URL",""))
    if u.scheme!="http" or u.hostname not in ("127.0.0.1","localhost") or u.username or u.password or u.query or u.fragment:
        raise ValueError("Only the existing loopback provider is supported")
    headers={"Accept":"application/json"}
    if env.get("ANTHROPIC_AUTH_TOKEN"):
        headers["Authorization"]="Bearer "+env["ANTHROPIC_AUTH_TOKEN"]
    elif env.get("ANTHROPIC_API_KEY"):
        headers["x-api-key"]=env["ANTHROPIC_API_KEY"]
    return "http://127.0.0.1:"+str(u.port or 80),headers

def request_json(base,headers,path,body=None,limit=MAX_CATALOG,timeout=8):
    u=urllib.parse.urlsplit(base)
    if u.scheme!="http" or u.hostname!="127.0.0.1" or u.username or u.password or u.path or u.query or u.fragment:
        raise ValueError("Invalid loopback origin")
    if path not in ("/v1/models","/v1/chat/completions"):raise ValueError("Unsupported endpoint")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    data=None if body is None else json.dumps(body,ensure_ascii=False).encode("utf-8")
    req=urllib.request.Request(base+path,data=data,headers={**headers,**({"Content-Type":"application/json"} if data else {})})
    with opener.open(req,timeout=timeout) as response:
        raw=response.read(limit+1)
    if len(raw)>limit:raise ValueError("Response exceeds limit")
    return json.loads(raw)

def catalog(base,headers):
    rows=request_json(base,headers,"/v1/models").get("data",[])
    if not isinstance(rows,list) or len(rows)>2000:raise ValueError("Unexpected catalog")
    return {r["id"]:r for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str) and 1<=len(r["id"])<=200}

def choose(rows,task,preferred=None,policy=None):
    if task not in ("coding","reasoning","general","vision","media"):raise ValueError("Unsupported task category")
    # The provider does not attest to pricing. Names are not capability certifications.
    # Only explicit, caller-supplied model preference or a visible free-router alias is used.
    if preferred:
        model=preferred
        routing="explicit preference"
    elif policy is not None:
        from ultimatekit import rank_models
        ranked=rank_models(policy,task)["candidates"]
        model=next((item["id"] for item in ranked if item["id"] in rows and rows[item["id"]].get("available") is not False),None)
        if not model:raise ValueError("No available model matches supplied routing policy")
        routing="caller-supplied task ranking"
    else:
        model="free-router"
        routing="provider free-router alias"
    row=rows.get(model)
    if not row or row.get("available") is False:raise ValueError("Selected model is not available in the catalog")
    return {"model":model,"task":task,"provider_cost_verified":False,
            "capabilities_verified":False,"routing":routing,
            "inference_performed":False}

def delegate(base,headers,rows,task,prompt,preferred=None,max_tokens=256,confirm_send=False,confirm_cost=False,policy=None):
    plan=choose(rows,task,preferred,policy)
    if not confirm_send or not confirm_cost:raise ValueError("Explicit permission to send the prompt and accept provider cost is required")
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt.encode("utf-8"))>MAX_PROMPT:
        raise ValueError("Prompt too large or empty")
    if not 1<=max_tokens<=1024:raise ValueError("Invalid completion limit")
    body={"model":plan["model"],"messages":[{"role":"user","content":prompt}],"max_tokens":max_tokens,"stream":False}
    obj=request_json(base,headers,"/v1/chat/completions",body,MAX_RESPONSE,timeout=35)
    choices=obj.get("choices")
    if not isinstance(choices,list) or not choices:raise ValueError("No completion")
    message=choices[0].get("message",{})
    if message.get("tool_calls") or message.get("function_call"):raise ValueError("Tool calls are not supported")
    text=message.get("content")
    if not isinstance(text,str):raise ValueError("Unsupported completion content")
    usage=obj.get("usage",{})
    usage={k:v for k,v in usage.items() if k in ("prompt_tokens","completion_tokens","total_tokens") and type(v) is int} if isinstance(usage,dict) else {}
    return {**plan,"inference_performed":True,"text":text[:6000],"truncated":len(text)>6000,
            "usage":usage,"output_untrusted":True,"tool_calls_executed":False}

def main():
    p=argparse.ArgumentParser()
    q=p.add_subparsers(dest="action",required=True)
    for name in ("plan","run"):
        a=q.add_parser(name);a.add_argument("task",choices=("coding","reasoning","general","vision","media"));a.add_argument("--model");a.add_argument("--routing-catalog")
        if name=="run":
            a.add_argument("--prompt-file",required=True);a.add_argument("--max-tokens",type=int,default=256)
            a.add_argument("--confirm-send",action="store_true");a.add_argument("--confirm-provider-cost",action="store_true")
    a=p.parse_args()
    try:
        if a.action=="run" and not (a.confirm_send and a.confirm_provider_cost):
            raise ValueError("Model delegation requires explicit authorization")
        base,headers=local_config();rows=catalog(base,headers)
        policy=None
        if a.routing_catalog:
            path=Path(a.routing_catalog)
            if not path.is_file() or path.stat().st_size>MAX_CATALOG:raise ValueError("Invalid routing catalog")
            policy=json.loads(path.read_text(encoding="utf-8-sig"))
        if a.action=="plan":r=choose(rows,a.task,a.model,policy)
        else:
            path=Path(a.prompt_file)
            if not path.is_file() or path.stat().st_size>MAX_PROMPT:raise ValueError("Invalid prompt file")
            r=delegate(base,headers,rows,a.task,path.read_text(encoding="utf-8-sig"),a.model,a.max_tokens,a.confirm_send,a.confirm_provider_cost,policy)
        print(json.dumps(r,ensure_ascii=True,separators=(",",":")))
        return 0
    except urllib.error.HTTPError as exc:
        print(json.dumps({"error":"HTTPError","status":exc.code}))
        return 1
    except Exception as exc:
        print(json.dumps({"error":type(exc).__name__}))
        return 1
if __name__=="__main__":raise SystemExit(main())
