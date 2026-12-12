# PowerBridge developer toolkit — v2 milestone 1

The dependency-free devkit is a local CLI invoked via existing authorized PowerBridge PowerShell or Python execution. It does not add native MCP schemas, restart the bridge, change authentication, or bypass permissions.

Run python devkit.py --root <project-directory> <action>. Actions:
- inventory --limit 100: bounded source-file listing.
- read <relative-path> --start 1 --count 60: numbered source lines, file hash and next line.
- search <literal-query> --limit 20: bounded literal case-insensitive code search.
- symbols <relative-python-path> --limit 60: static Python class/function/method map.
- skills --limit 30: name and single-line description from SKILL.md frontmatter; metadata only, not instructions.
- git-status: bounded read-only Git status.
- edit <relative-path> --old <exact-text> --new <replacement> --sha256 <expected-file-hash>: atomically replace one exact match after checking the expected content hash. Use only for authorized project edits; inspect the diff and run tests.

Skip hidden directories, common build/cache folders, sensitive filenames, reparse points, non-source extensions and oversized files. Output is capped and passes through the bridge's existing redaction and paging. These exclusions are convenience safeguards, not a filesystem security boundary; source files can still contain secrets. Do not point this tool at sensitive directories or disclose secrets.

Use an explicit project root. This first release indexes Python definitions only, and supports simple skill frontmatter rather than full YAML. Concurrent external edits cannot be ruled out completely; use Git checkpoints and review diffs. Rollback of this additive deployment consists of removing the three devkit files from the deployment, with the original server unchanged.

Validation: run python -B -m unittest test_devkit -v and the existing test_e2e.py against its isolated temporary state.
