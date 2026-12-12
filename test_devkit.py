import hashlib
import tempfile
import unittest
from pathlib import Path
import devkit

class DevKitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "main.py").write_text("alpha\nbeta\nalpha\n", encoding="utf-8")
        (self.root / ".env").write_text("secret alpha", encoding="utf-8")
        (self.root / ".git").mkdir()
        (self.root / ".git" / "config").write_text("alpha")
    def tearDown(self):
        self.tmp.cleanup()
    def test_read(self):
        result = devkit.read(self.root, "main.py", 2, 1)
        self.assertEqual(result["lines"], [{"line": 2, "text": "beta"}])
        self.assertEqual(result["next_line"], 3)
    def test_search(self):
        result = devkit.search(self.root, "alpha", 1)
        self.assertEqual(len(result["matches"]), 1)
        self.assertTrue(result["limited"])
    def test_inventory(self):
        self.assertEqual(devkit.inventory(self.root, 10)["files"], ["main.py"])
    def test_guard(self):
        for path in ("../outside.py", ".env", ".git/config"):
            with self.assertRaises(ValueError):
                devkit.read(self.root, path, 1, 1)
    def test_edit(self):
        p = self.root / "main.py"
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        with self.assertRaises(ValueError):
            devkit.edit(self.root, "main.py", "beta", "gamma", "0"*64)
        self.assertIn("beta", p.read_text())
        result = devkit.edit(self.root, "main.py", "beta", "gamma", digest)
        self.assertIn("gamma", p.read_text())
        self.assertNotEqual(digest, result["sha256"])
    def test_ambiguous_edit(self):
        p = self.root / "main.py"
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        with self.assertRaises(ValueError):
            devkit.edit(self.root, "main.py", "alpha", "gamma", digest)
    def test_large_file(self):
        (self.root / "huge.py").write_bytes(b"x" * (devkit.MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            devkit.read(self.root, "huge.py", 1, 1)
    def test_symbols(self):
        (self.root / "main.py").write_text("class A:\n    def method(self):\n        pass\nasync def job():\n    pass\n", encoding="utf-8")
        result = devkit.symbols(self.root, "main.py")
        self.assertEqual([x["name"] for x in result["symbols"]], ["A", "A.method", "job"])
        self.assertEqual(result["symbols"][1]["line"], 2)
    def test_skill_index(self):
        folder = self.root / "example"
        folder.mkdir()
        (folder / "SKILL.md").write_text("---\nname: example\ndescription: useful metadata\n---\nprivate body", encoding="utf-8")
        self.assertEqual(devkit.skills(self.root)["skills"], [{"path": "example/SKILL.md", "name": "example", "description": "useful metadata"}])
    def test_bounded_output(self):
        (self.root / "long.py").write_text("a" * 600, encoding="utf-8")
        self.assertTrue(devkit.read(self.root, "long.py")["lines"][0]["text"].endswith("[truncated]"))
        with self.assertRaises(ValueError):
            devkit.read(self.root, "main.py", count=10000)
    def test_preserve_crlf(self):
        p = self.root / "main.py"
        p.write_bytes(b"alpha\r\nbeta\r\n")
        devkit.edit(self.root, "main.py", "beta", "gamma", hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(p.read_bytes(), b"alpha\r\ngamma\r\n")
    def test_symlink(self):
        p = self.root / "link.py"
        try:
            p.symlink_to(Path(self.tmp.name).parent / "outside.py")
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            devkit.read(self.root, "link.py", 1, 1)

if __name__ == "__main__":
    unittest.main()
