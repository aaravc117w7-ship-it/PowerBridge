# PowerBridge 3.0 — additive platform foundation
Use the existing private PowerBridge MCP connection. Invoke platform3.py through its existing authorized execution tools. No server restart or new native tool registrations are required.

Commands: capabilities, gateway, desktop, route TASK, memory save/search/forget SCOPE KEY VALUE, diagnostics, workflow, dashboard OUTPUT. Use --root PROJECT before the command. Version 2 devkit.py remains available.

Implemented: capability detection, advisory task routing, explicit local scoped SQLite memory, loopback gateway connectivity check, visible window count, bounded diagnostics, checkpointed fixed diagnostic workflow, static HTML report, existing smart editing/search/symbol tools.

Not implemented: screenshot/mouse/keyboard interaction, Windows MCP adapter, Playwright control, actual model delegation or catalog, advanced automatic skill activation, provider media execution, persistent scheduling, interactive dashboard, native MCP tools, performance benchmark or autonomous self-upgrade. Detected tools are not automatically integrated. Memory scope labels are not authorization boundaries; keep private data and credentials out of this store. Secret-pattern checks are best effort. No background worker or paid API calls.

Rollback: remove only platform3.py, test_platform3.py, PLATFORM3.md, PLAN-3.md and PLATFORM3-MANIFEST.json from the additive deployment after confirming their hashes. Existing core files and authentication are unaffected. Explicitly saved memory is separate and is not automatically removed by rollback.
