import base64,hashlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import visualkit as v
import delegatekit as d

class Tests(unittest.TestCase):
    def test_preview_roundtrip(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"fixture.png"
            Image.new("RGB",(800,600),"blue").save(p)
            r=v.preview(p,200,200,2000)
            raw=base64.b64decode(r["data"],validate=True)
            self.assertEqual(hashlib.sha256(raw).hexdigest(),r["sha256"])
            self.assertLessEqual(len(raw),2000)
            self.assertEqual(Image.open(io.BytesIO(raw)).size,(200,150))
    def test_preview_bounds(self):
        with self.assertRaises(ValueError):v.preview("unused",9999)
    def test_choose(self):
        rows={"free-router":{"available":True},"x":{"available":False}}
        self.assertEqual(d.choose(rows,"coding")["model"],"free-router")
        with self.assertRaises(ValueError):d.choose(rows,"coding","x")
    def test_window_consent(self):
        with self.assertRaises(ValueError):v.window_preview(1,1)
    def test_policy(self):
        rows={"a":{"available":True},"b":{"available":True}}
        policy=[{"id":"a","available":True,"cost":"free","capabilities":["coding"],"quality":90},
                {"id":"b","available":True,"cost":"free","capabilities":["vision"],"quality":100}]
        self.assertEqual(d.choose(rows,"coding",policy=policy)["model"],"a")
    def test_delegate_consent(self):
        rows={"free-router":{"available":True}}
        with patch.object(d,"request_json") as req:
            with self.assertRaises(ValueError):d.delegate("http://127.0.0.1:1234",{},rows,"coding","hello")
            req.assert_not_called()
    def test_delegate_mock(self):
        rows={"free-router":{"available":True}}
        response={"choices":[{"message":{"content":"CONNECTION_OK"}}],"usage":{"total_tokens":9}}
        with patch.object(d,"request_json",return_value=response) as req:
            r=d.delegate("http://127.0.0.1:1234",{},rows,"coding","hello",confirm_send=True,confirm_cost=True)
            self.assertEqual(r["text"],"CONNECTION_OK")
            self.assertFalse(r["tool_calls_executed"])
            self.assertEqual(req.call_count,1)
            self.assertEqual(req.call_args.args[3]["messages"],[{"role":"user","content":"hello"}])
    def test_tool_call_rejected(self):
        rows={"free-router":{"available":True}}
        with patch.object(d,"request_json",return_value={"choices":[{"message":{"tool_calls":[{}]}}]}):
            with self.assertRaises(ValueError):d.delegate("http://127.0.0.1:1234",{},rows,"coding","hello",confirm_send=True,confirm_cost=True)
    def test_delegate_http(self):
        import threading
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        requests=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def send_json(self,obj):
                data=json.dumps(obj).encode("utf-8")
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
            def do_GET(self):
                requests.append(("GET",self.path))
                self.send_json({"data":[{"id":"free-router","available":True}]})
            def do_POST(self):
                requests.append(("POST",self.path))
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if body.get("model")=="free-router" and body["messages"][0]["content"]=="fixture":
                    self.send_json({"choices":[{"message":{"content":"OK"}}],"usage":{"total_tokens":7}})
                else:self.send_error(400)
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            url="http://127.0.0.1:"+str(server.server_port)
            rows=d.catalog(url,{})
            r=d.delegate(url,{},rows,"general","fixture",confirm_send=True,confirm_cost=True)
            self.assertEqual(r["text"],"OK")
            self.assertEqual(requests,[("GET","/v1/models"),("POST","/v1/chat/completions")])
        finally:server.shutdown();server.server_close()
    def test_reject_nonloopback(self):
        with self.assertRaises(ValueError):d.request_json("https://example.org",{},"/v1/models")
    def test_local_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"settings.json"
            p.write_text(json.dumps({"env":{"ANTHROPIC_BASE_URL":"http://localhost:1234","ANTHROPIC_AUTH_TOKEN":"fixture-value"}}))
            base,headers=d.local_config(p)
            self.assertEqual(base,"http://127.0.0.1:1234")
            self.assertEqual(headers["Authorization"],"Bearer fixture-value")
            p.write_text(json.dumps({"env":{"ANTHROPIC_BASE_URL":"https://example.org"}}))
            with self.assertRaises(ValueError):d.local_config(p)
if __name__=="__main__":unittest.main()
