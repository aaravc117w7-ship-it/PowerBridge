"""Bounded developer utilities for use through the existing PowerBridge execution tools.

This is a convenience layer, not a sandbox or additional authorization mechanism.
It does not change the bridge, its credentials, permissions or tunnel.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

MAX_BYTES = 512 * 1024
MAX_LINES = 120
MAX_MATCHES = 50
MAX_FILES = 200
MAX_SCAN_FILES = 4000
MAX_LINE = 320
SKIP = {".git", ".powerbridge", ".venv", "venv", "node_modules",
        "__pycache__", "dist", "build", "vendor", "coverage"}
EXTENSIONS = {".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".css",
              ".html", ".md", ".rst", ".txt", ".toml", ".json",
              ".yaml", ".yml", ".ps1", ".sh", ".rs", ".go", ".java",
              ".cpp", ".c", ".h", ".hpp", ".cs", ".lua", ".sql"}
SENSITIVE = ("secret", "credential", "password", "private_key", "private-key",
             "api_key", "api-key", "access_token", "auth_token")
def eligible_name(name):
    low = name.casefold()
    return not low.startswith(".") and low not in SKIP and not any(
        marker in low for marker in SENSITIVE
    )

def is_link(path):
    st = path.lstat()
    return path.is_symlink() or bool(
        getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
    )

def root_path(root):
    root = Path(root).absolute()
    if not root.is_dir() or is_link(root):
        raise ValueError("Root must be an existing ordinary directory")
    return root.resolve(strict=True)

def file_path(root, relative):
    root = root_path(root)
    rel = Path(relative)
    if rel.anchor or not rel.parts or any(
        part in (".", "..") or not eligible_name(part) or ":" in part
        for part in rel.parts
    ):
        raise ValueError("Use a permitted project-relative file path")
    p = root
    for part in rel.parts:
        p = p / part
        if is_link(p):
            raise ValueError("Links and reparse points are not supported")
    if not p.is_file() or p.suffix.casefold() not in EXTENSIONS:
        raise ValueError("Expected an eligible source text file")
    if not p.resolve().is_relative_to(root):
        raise ValueError("Path escapes root")
    return p

def bounded_bytes(p):
    if p.stat().st_size > MAX_BYTES:
        raise ValueError("File too large for this tool")
    with p.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or b"\x00" in raw:
        raise ValueError("File too large or binary")
    return raw

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def clamp(value, maximum):
    if not 1 <= value <= maximum:
        raise ValueError(f"Limit must be 1..{maximum}")
    return value

def clip(text):
    return text if len(text) <= MAX_LINE else text[:MAX_LINE] + " [truncated]"

def read(root, path, start=1, count=60):
    if start < 1:
        raise ValueError("Start must be positive")
    clamp(count, MAX_LINES)
    p = file_path(root, path)
    raw = bounded_bytes(p)
    lines = raw.decode("utf-8-sig").splitlines()
    end = min(start - 1 + count, len(lines))
    return {"path": str(path), "sha256": digest(raw), "total_lines": len(lines),
            "lines": [{"line": i + 1, "text": clip(lines[i])}
                      for i in range(start - 1, end)],
            "next_line": end + 1 if end < len(lines) else None}

def candidates(root):
    root = root_path(root)
    for directory, dirs, files in os.walk(root, topdown=True, followlinks=False):
        base = Path(directory)
        dirs[:] = sorted(d for d in dirs if eligible_name(d)
                         and not is_link(base / d))
        for name in sorted(files):
            if eligible_name(name) and Path(name).suffix.casefold() in EXTENSIONS:
                p = base / name
                if not is_link(p):
                    yield p.relative_to(root).as_posix()

def inventory(root, limit=100):
    clamp(limit, MAX_FILES)
    found = []
    for path in candidates(root):
        if len(found) == limit:
            return {"files": found, "limited": True}
        found.append(path)
    return {"files": found, "limited": False}

def search(root, query, limit=20):
    clamp(limit, MAX_MATCHES)
    if not query or len(query) > 200 or "\n" in query or "\r" in query:
        raise ValueError("Query must be 1..200 characters, one line")
    matches = []
    scanned = skipped = 0
    for path in candidates(root):
        if scanned >= MAX_SCAN_FILES:
            return {"matches": matches, "scanned": scanned, "skipped": skipped, "limited": True}
        scanned += 1
        try:
            lines = bounded_bytes(file_path(root, path)).decode("utf-8-sig").splitlines()
        except (OSError, UnicodeError, ValueError):
            skipped += 1
            continue
        for i, line in enumerate(lines, 1):
            if query.casefold() in line.casefold():
                if len(matches) >= limit:
                    return {"matches": matches, "scanned": scanned, "skipped": skipped, "limited": True}
                matches.append({"path": path, "line": i, "text": clip(line)})
    return {"matches": matches, "scanned": scanned, "skipped": skipped, "limited": False}

def edit(root, path, old, new, expected_sha256):
    if not old or len(old) > 16000 or len(new) > 32000:
        raise ValueError("Invalid replacement size")
    p = file_path(root, path)
    raw = bounded_bytes(p)
    if digest(raw) != expected_sha256:
        raise ValueError("File changed; read again before editing")
    before, after = old.encode("utf-8"), new.encode("utf-8")
    raw.decode("utf-8-sig")
    if raw.count(before) != 1:
        raise ValueError("Old text must match exactly once")
    updated = raw.replace(before, after, 1)
    if len(updated) > MAX_BYTES or b"\x00" in updated:
        raise ValueError("Updated file exceeds supported bounds")
    fd, temporary = tempfile.mkstemp(prefix=".pb-edit-", dir=p.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(updated)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(temporary, stat.S_IMODE(p.stat().st_mode))
        if digest(bounded_bytes(file_path(root, path))) != expected_sha256:
            raise ValueError("File changed during edit")
        os.replace(temporary, p)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {"path": str(path), "sha256": digest(updated), "bytes": len(updated)}

def symbols(root, path, limit=60):
    """Return Python definitions without importing or executing the source."""
    clamp(limit, MAX_FILES)
    p = file_path(root, path)
    if p.suffix.casefold() not in (".py", ".pyi"):
        raise ValueError("Symbol indexing currently supports Python source")
    tree = ast.parse(bounded_bytes(p).decode("utf-8-sig"), filename=str(path))
    result = []
    def walk(nodes, prefix=""):
        for node in nodes:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                result.append({"name": name, "kind": "class" if isinstance(node, ast.ClassDef)
                               else "async_function" if isinstance(node, ast.AsyncFunctionDef)
                               else "function", "line": node.lineno,
                               "end_line": node.end_lineno})
                if isinstance(node, ast.ClassDef):
                    walk(node.body, name + ".")
    walk(tree.body)
    return {"path": str(path), "symbols": result[:limit], "limited": len(result) > limit}

def skills(root, limit=30):
    """Read only skill frontmatter, never execute or load its instructions."""
    clamp(limit, MAX_MATCHES)
    rows, scanned = [], 0
    for rel in candidates(root):
        scanned += 1
        if scanned > MAX_SCAN_FILES:
            return {"skills": rows, "limited": True}
        if Path(rel).name.casefold() != "skill.md":
            continue
        try:
            p = file_path(root, rel)
            with p.open("rb") as f:
                head = f.read(8192).decode("utf-8-sig", errors="replace")
        except (OSError, ValueError):
            continue
        lines = head.splitlines()
        if not lines or lines[0].strip() != "---":
            continue
        meta = {}
        for line in lines[1:]:
            if line.strip() == "---":
                break
            key, sep, value = line.partition(":")
            if sep and key.strip() in ("name", "description"):
                meta[key.strip()] = clip(value.strip().strip("'\""))
        if not meta.get("name"):
            continue
        if len(rows) >= limit:
            return {"skills": rows, "limited": True}
        rows.append({"path": rel, **meta})
    return {"skills": rows, "limited": False}

def git_status(root):
    root = root_path(root)
    proc = subprocess.run(["git", "--no-optional-locks", "-C", str(root), "status", "--porcelain=v1",
                           "--untracked-files=normal"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=15)
    lines = proc.stdout.splitlines()
    return {"exit_code": proc.returncode, "changes": [clip(x) for x in lines[:MAX_FILES]],
            "limited": len(lines) > MAX_FILES, "error": clip(proc.stderr.strip())}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("read"); p.add_argument("path"); p.add_argument("--start", type=int, default=1); p.add_argument("--count", type=int, default=60)
    p = sub.add_parser("search"); p.add_argument("query"); p.add_argument("--limit", type=int, default=20)
    p = sub.add_parser("inventory"); p.add_argument("--limit", type=int, default=100)
    p = sub.add_parser("edit"); p.add_argument("path"); p.add_argument("--old", required=True); p.add_argument("--new", required=True); p.add_argument("--sha256", required=True)
    p = sub.add_parser("symbols"); p.add_argument("path"); p.add_argument("--limit", type=int, default=60)
    p = sub.add_parser("skills"); p.add_argument("--limit", type=int, default=30)
    sub.add_parser("git-status")
    a = parser.parse_args()
    try:
        if a.action == "read": result = read(a.root, a.path, a.start, a.count)
        elif a.action == "search": result = search(a.root, a.query, a.limit)
        elif a.action == "inventory": result = inventory(a.root, a.limit)
        elif a.action == "edit": result = edit(a.root, a.path, a.old, a.new, a.sha256)
        elif a.action == "symbols": result = symbols(a.root, a.path, a.limit)
        elif a.action == "skills": result = skills(a.root, a.limit)
        else: result = git_status(a.root)
        print(json.dumps(result, ensure_ascii=True, separators=(",", ":")))
        return 0
    except (ValueError, OSError, UnicodeError, SyntaxError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": clip(str(exc))}, ensure_ascii=True))
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
