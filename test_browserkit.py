import threading,unittest
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
import browserkit as b
import ultimatekit as u
class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path=="/redirect":
            self.send_response(302);self.send_header("Location","http://127.0.0.1:1/");self.end_headers();return
        body=b"""<html><title>PowerBridge fixture</title><body><label for="name">Name</label><input id="name"><button id="go" onclick="document.getElementById('result').textContent=document.getElementById('name').value">Apply</button><p id="result">Ready</p></body></html>"""
        self.send_response(200);self.send_header("Content-Type","text/html");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
class Tests(unittest.TestCase):
    def test_validation(self):
        with self.assertRaises(ValueError):b.validate([{"action":"eval","selector":"body"}])
        with self.assertRaises(ValueError):b.run("https://example.org",[{"action":"read","selector":"body"}])
    def test_browser_flow_and_inspect(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),Fixture)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        base="http://127.0.0.1:"+str(server.server_port)
        try:
            result=b.run(base+"/",[{"action":"fill","selector":"#name","text":"PowerBridge"},
                {"action":"assert-value","selector":"#name","text":"PowerBridge"},
                {"action":"click","selector":"#go"},{"action":"assert-text","selector":"#result","text":"PowerBridge"},
                {"action":"read","selector":"#result"}],True)
            self.assertTrue(result["completed"])
            self.assertEqual(result["actions"][-1]["text"],"PowerBridge")
            self.assertEqual(u.browser_inspect(base+"/")["title"],"PowerBridge fixture")
            with self.assertRaises(Exception):u.browser_inspect(base+"/redirect")
        finally:server.shutdown();server.server_close()
if __name__=="__main__":unittest.main()
