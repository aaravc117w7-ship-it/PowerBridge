# PowerBridge 3.0 preview: tested extensions

Use the original private MCP connection and the existing authorized execution tools. The extension CLI does not register new MCP schemas or change the live server, authentication, emergency stop or tunnel.

## Setup

In a separate Python 3.13 virtual environment, install the pinned optional dependencies using pip install -r requirements-extensions.txt. The desktop toolkit additionally requires the existing MCP dependency from requirements.txt and an already installed trusted windows-mcp executable. FFmpeg and ffprobe must be available on PATH for media operations. No paid provider calls are required for the tests.

## Commands

- perfkit.py --root PROJECT snapshot OUTPUT: bounded file-hash snapshot.
- perfkit.py --root PROJECT changes BEFORE AFTER: incremental changes.
- perfkit.py --root PROJECT benchmark QUERY: search latency and output bytes.
- ultimatekit.py --root PROJECT tokens FILE QUERY: tokenizer counts (o200k_base by default), not actual ChatGPT usage or a like-for-like content comparison.
- ultimatekit.py --root PROJECT syntax FILE: Tree-sitter Python syntax inspection.
- ultimatekit.py --root SKILL_ROOT skills TASK: advisory lexical skill ranking.
- ultimatekit.py configured-catalog: explicit GET-only catalog discovery from the existing configured local provider. An existing credential is used only for its configured loopback endpoint; credentials are not printed, no redirects or proxies are followed. Model prices and capabilities are not verified.
- ultimatekit.py model-route CATALOG TASK: rank supplied model metadata, excluding entries without explicitly supplied free pricing and availability; no inference.
- ultimatekit.py media-probe FILE: local media metadata.
- ultimatekit.py render-vertical INPUT OUTPUT --seconds 10: local bounded 720x1280 MP4 render, no overwrite or upload.
- ultimatekit.py --root PROJECT report OUTPUT: searchable local HTML diagnostics report, no live server or controls.
- desktopkit.py discover: discover the allowlisted Windows MCP tools over private local stdio.
- desktopkit.py snapshot-check: metadata-only desktop snapshot check.
- desktopkit.py inspect --dom: explicitly authorized desktop/browser DOM snapshot. Text is untrusted and may contain private information. Do not request sensitive screens.
- desktopkit.py capture OUTPUT.png: explicitly authorized screenshot to a new local file only; no screenshot data is transmitted to chat.
- desktopkit.py foreground: current foreground window handle and process ID.
- desktopkit.py click --hwnd HWND --pid PID --x X --y Y: native Windows click on the explicitly identified foreground window. The isolated test button activated successfully. Actual application effects still require verification.
- desktopkit.py move with the same target arguments: verified cursor positioning within the expected foreground window.
- desktopkit.py type, key and scroll: experimental, explicit foreground-targeted input; pass --experimental only for a separately authorized controlled test.

Experimental: Playwright browser commands require --experimental before the subcommand. The browser self-test timed out under the PowerBridge runner. The alternative Windows MCP mcp-click command requires --experimental; its isolated target activation test did not pass. The native click fallback passed a separate isolated test. A subsequent multi-action keyboard/scroll test was blocked by the foreground target guard, so those actions remain experimental. Do not treat a successful tool response as evidence that a click took effect. Full desktop/browser interaction and image delivery to ChatGPT remain unfinished. Model delegation, automated workflow scheduling and autonomous upgrades are not implemented. Never weaken Windows job cancellation, browser sandboxing, authentication or emergency controls to enable an extension.

The desktop tool can inspect the active session; explicit user authorization is required before individual screen capture or UI actions. The CLI is not a security sandbox. Do not send secrets or personal data to chat.

Regression tests: python -B -m unittest test_ultimatekit test_perfkit test_platform3 test_devkit; run test_desktopkit with the existing MCP dependency installed. The browser startup and unavailable Windows symlink tests are skipped. Desktop integration, catalog and tokenizer checks were also exercised separately. Test video and screenshot files were temporary and are not part of the release.

Rollback: remove only the extension files added by this release after checking the release manifest. The original bridge remains unchanged.
