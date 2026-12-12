# PowerBridge 3.0 implementation plan
Single additive release; preserve the existing private MCP endpoint and emergency stop.
- Reuse v2 development toolkit and installed executables.
- Add a capability inventory and deterministic advisory routing; do not mistake detection for activation.
- Add explicit scoped project memory with SQLite, bounded retrieval and delete.
- Add checkpointed, manually initiated read-only diagnostic workflows; no persistent scheduler or autonomous execution.
- Add local desktop and browser dependency detection and visible-window inventory; do not auto-install or expose interactive control.
- Add local model gateway health and installed media-tool diagnostics without invoking billed APIs.
- Add local HTML status report, bounded outputs, regression tests and reproducible release manifest.
- Test in staging, deploy additive files only, verify through existing MCP. Keep rollback instructions.
