import tempfile
import unittest
from pathlib import Path
import ultimatekit as u

class Tests(unittest.TestCase):
    def test_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"a.py"
            p.write_text("def f():\n    return 1\n",encoding="utf-8")
            self.assertFalse(u.syntax(root,"a.py")["has_errors"])
            p.write_text("def f(:\n",encoding="utf-8")
            self.assertTrue(u.syntax(root,"a.py")["has_errors"])
    def test_model_route(self):
        catalog=[{"id":"paid","available":True,"cost":"paid","capabilities":["coding"],"quality":100},
                 {"id":"free","available":True,"cost":"free","capabilities":["coding"],"quality":80},
                 {"id":"unknown","available":True,"cost":"unknown","capabilities":["coding"],"quality":99}]
        self.assertEqual([x["id"] for x in u.rank_models(catalog,"coding")["candidates"]],["free"])
    def test_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"a").mkdir()
            (root/"a"/"SKILL.md").write_text("---\nname: python\ndescription: coding and tests\n---\nbody")
            self.assertEqual(u.select_skills(root,"python coding")["recommendations"][0]["name"],"python")
    def test_configured_catalog(self):
        import json
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"settings.json"
            p.write_text(json.dumps({"env":{"ANTHROPIC_BASE_URL":"http://127.0.0.1:31415","ANTHROPIC_AUTH_TOKEN":"fake-test-value"}}))
            with patch.object(u,"fetch_catalog",return_value={"total":1}) as fetch:
                self.assertEqual(u.configured_catalog(p)["total"],1)
                fetch.assert_called_once_with(31415,{"Authorization":"Bearer fake-test-value"})
            p.write_text(json.dumps({"env":{"ANTHROPIC_BASE_URL":"https://example.org"}}))
            with self.assertRaises(ValueError):u.configured_catalog(p)
    def test_invalid_browser_url(self):
        with self.assertRaises(ValueError):u.browser_inspect("file:///private")
    @unittest.skip("Browser startup not verified under the PowerBridge runner; run browser-selftest explicitly")
    def test_browser(self):
        self.assertTrue(u.browser_selftest()["passed"])
    def test_media(self):
        self.assertTrue(u.media_selftest()["passed"])
    def test_render_vertical(self):
        import subprocess,shutil
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/"input.mp4";dst=root/"vertical.mp4"
            subprocess.run([shutil.which("ffmpeg"),"-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=5","-t","1","-c:v","mpeg4",str(src)],check=True,timeout=20)
            result=u.render_vertical(src,dst,1)
            self.assertEqual((result["width"],result["height"]),(720,1280))
            self.assertTrue(dst.exists())
            with self.assertRaises(ValueError):u.render_vertical(src,dst,1)
    def test_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"dashboard.html"
            self.assertTrue(u.report(root,path)["interactive_filter"])
            self.assertIn("type=\"search\"",path.read_text(encoding="utf-8"))
    def test_desktop(self):
        self.assertTrue(u.desktop_windows()["available"])
if __name__=="__main__":unittest.main()
