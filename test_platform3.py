import tempfile
import unittest
from pathlib import Path
import platform3 as p
class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=self.root/"test.sqlite3"
        (self.root/"main.py").write_text("print(1)")
    def tearDown(self): self.tmp.cleanup()
    def test_memory(self):
        self.assertTrue(p.memory(self.db,"save","a","goal","write tests")["saved"])
        self.assertEqual(len(p.memory(self.db,"search","a","tests")["items"]),1)
        self.assertEqual(p.memory(self.db,"search","b","tests")["items"],[])
        self.assertEqual(p.memory(self.db,"forget","a","goal")["removed"],1)
    def test_secret(self):
        with self.assertRaises(ValueError): p.memory(self.db,"save","a","key","password=abc")
    def test_routing(self):
        self.assertEqual(p.route("debug Python")["recommendations"][0]["module"],"coding")
        self.assertTrue(p.route("hello")["advisory_only"])
    def test_capabilities(self): self.assertEqual(p.capabilities()["version"],"3.0")
    def test_workflow(self):
        r=p.workflow(self.root,self.root/"jobs")
        self.assertEqual(r["status"],"finished")
        self.assertTrue((self.root/"jobs"/(r["id"]+".json")).exists())
    def test_dashboard(self):
        output=self.root/"status.html"
        self.assertTrue(p.dashboard(self.root,output)["created"])
        self.assertIn("Static snapshot",output.read_text())
        with self.assertRaises(FileExistsError): p.dashboard(self.root,output)
if __name__=="__main__": unittest.main()
