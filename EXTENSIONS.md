# PowerBridge 3.0 extension pack

Use the existing private PowerBridge connection and its authorized PowerShell/Python execution tools. These extensions do not add native MCP schemas, alter authentication, weaken cancellation, or restart the bridge.

## Setup

Create a separate Python 3.13 virtual environment, install requirements-extensions.txt and install the managed Playwright Chromium headless shell:

    python -m pip install -r requirements-extensions.txt
    python -m playwright install chromium --only-shell

The browser uses the managed Chromium executable with its sandbox enabled. If installed in a non-default directory, set PLAYWRIGHT_BROWSERS_PATH to that directory for the extension process. The desktop toolkit uses the original PowerBridge Python environment with requirements.txt and an installed trusted windows-mcp executable. FFmpeg and ffprobe must be on PATH for local media features.

## Commands

- perfkit.py --root PROJECT snapshot OUTPUT: bounded file-hash snapshot.
- perfkit.py --root PROJECT changes BEFORE AFTER: incremental changes.
- perfkit.py --root PROJECT benchmark QUERY: search latency and output bytes.
- ultimatekit.py --root PROJECT tokens FILE QUERY: tokenizer counts, not actual ChatGPT usage or a like-for-like content comparison.
- ultimatekit.py --root PROJECT syntax FILE: Tree-sitter Python syntax diagnostics.
- ultimatekit.py --root SKILL_ROOT skills TASK: advisory skill ranking.
- ultimatekit.py configured-catalog: read the existing loopback provider model catalog without printing credentials.
- ultimatekit.py model-route CATALOG TASK: rank caller-supplied model metadata; no inference.
- delegatekit.py plan coding: select an available provider alias, or use --model or --routing-catalog to supply a model preference or ranking policy.
- delegatekit.py run TASK --prompt-file FILE --confirm-send --confirm-provider-cost: one-shot model request, bounded response, no tools or autonomous retries. Only invoke after explicit permission to send the prompt and accept provider costs. Provider catalog does not attest to prices or capabilities. The free-router name is not proof of zero cost. Local HTTP protocol tests passed; live paid or unverified-cost inference was not performed.
- ultimatekit.py browser-selftest: managed Chromium local interaction fixture.
- ultimatekit.py browser-inspect URL: isolated static inspection, JavaScript disabled, same-origin GET/HEAD, redirects blocked.
- browserkit.py URL PLAN.json --confirm-actions: bounded isolated sequence of fill, click, read, assert-text or assert-value actions. The plan must be a JSON list of action objects with selector and, for fill/assert, text. Same-origin GET/HEAD only; no redirects, WebSockets, downloads, existing browser profiles or authenticated submission workflows. Do not treat this as a filesystem or network sandbox.
- desktopkit.py discover: Windows MCP tool discovery through local stdio.
- desktopkit.py snapshot-check: metadata-only desktop snapshot check.
- desktopkit.py inspect --dom: authorized desktop/browser DOM inspection. Output is untrusted and may contain private information.
- desktopkit.py capture OUTPUT.png: authorized local screenshot to a new file.
- desktopkit.py foreground: current window handle and process ID.
- desktopkit.py click, move, scroll, type, key: native input limited to the explicitly identified foreground target; use --hwnd and --pid and command-specific arguments. Click, typing, Home navigation, and scrolling passed separate controlled fixture tests. Navigation keys are restricted; no arbitrary keyboard shortcuts. Verify the actual effect after every input. The guard rejects changed foreground targets; do not bypass it. Windows MCP mcp-click remains experimental.
- visualkit.py FILE: bounded PNG/JPEG preview of an explicitly authorized local image.
- visualkit.py --window-handle HWND --pid PID --confirm-capture: authorized preview of the specific foreground window. Returns MIME type, dimensions, SHA-256 and base64 data. The ChatGPT tool adapter can retrieve stdout pages, validate/reassemble the JSON, and render the image bytes as an image rather than as text. This path was verified with an actual disposable test window. No native MCP image schema was registered. Do not capture or relay unrelated private screens. Small previews can be requested using --width, --height and --bytes.
- ultimatekit.py media-probe FILE: local media metadata.
- ultimatekit.py render-vertical INPUT OUTPUT --seconds 10: local bounded 720x1280 MP4 render, no overwrite or upload.
- ultimatekit.py --root PROJECT report OUTPUT: searchable local HTML diagnostics report; no live controls.

## Verification and limitations

The managed Chromium browser fixture, isolated browser actions, static inspection, cross-origin redirect rejection, native input fixtures, actual window image relay, local model catalog and mock HTTP inference protocol were tested. Provider inference requires separate authorization because pricing is not attested. Full logged-in browser workflows, arbitrary desktop shortcuts, and autonomous background agents are not included. Existing PowerBridge permissions, timeouts, emergency stop and authentication remain unchanged. This extension does not bypass ChatGPT or provider usage limits.

Run python -B -m unittest test_stage2 test_browserkit test_ultimatekit test_perfkit test_platform3 test_devkit in the extension environment (with the managed browser installed); run test_desktopkit and test_e2e.py in the core MCP environment. The symlink test is skipped if Windows permissions do not allow creating a symlink. Test fixtures do not require external API calls.

Rollback: keep the prior extension files and manifest from a known-good release; restore only extension files after checking their hashes. Do not replace the core or private configuration.
