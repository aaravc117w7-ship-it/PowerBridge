import tempfile
import unittest
from pathlib import Path
import perfkit as p
class Tests(unittest.TestCase):
    def test_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"a.py").write_text("x=1")
            (root/"b.py").write_text("x=2")
            before=p.snapshot(root)
            (root/"a.py").write_text("x=3")
            (root/"b.py").unlink()
            (root/"c.py").write_text("x=4")
            self.assertEqual(p.changes(before,p.snapshot(root)),{"added":["c.py"],"removed":["b.py"],"changed":["a.py"],"incomplete":False})
    def test_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for n in range(2): (root/f"{n}.py").write_text("x=1")
            self.assertTrue(p.snapshot(root,1)["limited"])
            with self.assertRaises(ValueError): p.snapshot(root,5000)
    def test_benchmark(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"a.py").write_text("hello")
            r=p.benchmark(root,"hello")
            self.assertEqual(r["matches"],1)
            self.assertGreater(r["json_bytes"],0)
if __name__=="__main__": unittest.main()
