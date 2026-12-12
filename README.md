# PowerBridge

## PowerBridge 3.0 preview

### Tested extension pack

See [EXTENSIONS.md](EXTENSIONS.md) for setup, commands and limitations. Adds Tree-sitter Python syntax diagnostics, tokenizer-based retrieval measurements, local model catalog discovery, advisory model/skill ranking, Windows MCP snapshots and screenshots, a verified native desktop click fallback, FFmpeg vertical video rendering and a searchable diagnostics report. Optional dependencies are pinned in requirements-extensions.txt. Screenshots are saved locally; browser startup, typing, keyboard navigation and scrolling are still experimental. No autonomous background agent or model inference is included.


The latest development release extends the original private Windows MCP bridge with optional local Python toolkits. The original remote execution service, private tunnel setup and authentication remain unchanged.

- [Developer toolkit](DEVKIT.md): bounded source reads, exact hash-guarded edits, repository search, Python symbol indexing and skill metadata discovery.
- [Platform toolkit](PLATFORM3.md): capability checks, advisory task routing, explicitly scoped local memory, fixed checkpointed diagnostics, gateway reachability checks and a static HTML status report.
- Performance toolkit: file-hash snapshots, incremental change reports, compact Git diff statistics and search timing/output-byte measurements.

The additions are invoked through existing authorized PowerShell or Python execution tools; they are not additional native MCP tools. They do not bypass ChatGPT or provider usage limits. Measured output bytes are not model token counts.

This is a preview, not the finished Ultimate Edition. Browser and interactive desktop control, model delegation, autonomous workflows and provider-based media generation are not implemented in this release.

From the extracted repository, using Python 3.11 or newer:

    python devkit.py --root . inventory --limit 20
    python platform3.py --root . capabilities
    python perfkit.py --root . benchmark "PowerBridge"
    python -B -m unittest test_devkit test_platform3 test_perfkit -v

Use only on explicitly authorized project directories. Never send credentials, tunnel settings, private memory databases or sensitive command output into chat. Existing safeguards are not a filesystem sandbox.


Run PowerShell commands and Python scripts on your Windows PC from a compatible MCP client. PowerBridge is a small, authenticated Windows service that returns stdout, stderr and exit codes. It supports persistent working directories, paged output, timeouts and a local emergency stop.

PowerBridge runs commands with your Windows account's permissions. Anyone who can invoke the execution tools can access files, modify settings and run other programs as that account. Use a private connection under your control. The service listens only on loopback. Do not expose or forward its port to the public internet.

## 1. Install PowerBridge on Windows

1. [Download the latest source ZIP](https://github.com/aaravc117w7-ship-it/PowerBridge/archive/refs/heads/main.zip) and extract it, or clone this repository with Git. The original v0.1.0 release remains available under Tags.
2. Install Python 3.11 or newer and make it available on PATH. PowerBridge supports x64 and ARM64 Windows.
3. Open PowerShell as your regular Windows user, change to the extracted repository folder, and run:

   ```powershell
   .\PowerBridge.ps1 install
   .\PowerBridge.ps1 start
   .\PowerBridge.ps1 status
   ```

   Continue when status shows `PowerBridge ready`.

The installer creates a Python environment, a local database and random credentials under `.powerbridge`. It restricts access to the state directory to the current Windows user and SYSTEM. Run `enable-startup` if you want the service started at Windows sign-in. The outbound tunnel runs separately.

## 2. Create and connect your private ChatGPT plugin

Each user needs their own private [OpenAI Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels). Your ChatGPT account or workspace must allow custom MCP plugins, and your OpenAI Platform organization must allow you to create and use a tunnel.

1. Run `.\PowerBridge.ps1 install-tunnel`. This downloads the official Windows tunnel client and checks the archive's SHA-256 digest.
2. In [OpenAI Platform Tunnels](https://platform.openai.com/settings/organization/tunnels), create a dedicated tunnel and associate the intended ChatGPT workspace. Limit tunnel access to the intended user or trusted workspace members. In [OpenAI Platform API keys](https://platform.openai.com/settings/organization/api-keys), create a restricted runtime key with Tunnels **Read + Use** only.
3. From the repository folder, run the setup helper with your own tunnel ID and enter the runtime key at the masked Windows prompt. The helper starts the service, saves the key with Windows DPAPI, checks the profile and starts the tunnel. Keep the terminal open while using the connection.

   ```powershell
   .\Connect-PowerBridge.ps1 -TunnelId 'tunnel_YOUR_ID'
   ```

4. Open [ChatGPT Plugins](https://chatgpt.com/plugins) in your browser. Select **Add → Add custom MCP server**, choose **Tunnel**, and enter your tunnel ID. Select **No authentication** for upstream OAuth in this dialog. OpenAI checks access to the private tunnel, and the tunnel client independently authenticates to the loopback service with a local credential. Review the risk notice, create the plugin privately, then select **Connect PowerBridge** if shown. [OpenAI's custom MCP setup guide](https://developers.openai.com/api/docs/guides/custom-mcp-server)

## 3. Use PowerBridge after connecting it

1. Open a regular ChatGPT web conversation.
2. Type `@` and select **PowerBridge** from the picker.
3. Send a first test such as:

   > Run `Get-Date` on my Windows PC and show the command output and exit code.

4. Check for your PC's date and time and exit code `0`. Then describe the work you want in plain language. For example, ask PowerBridge to run a Python script in a specific project folder and summarize any errors.

PowerBridge itself has no per-command approval prompt. ChatGPT can ask for confirmation because the execution tools can change the PC. Keep the computer awake and both processes running. After a reboot, run `.\PowerBridge.ps1 start` and `.\PowerBridge.ps1 tunnel-run` with your saved configuration. Native desktop and iPad behavior may vary with account and workspace features. This project has been tested end to end in a regular ChatGPT web conversation.

### Local MCP clients

Codex, Claude Code and other local Streamable HTTP clients can connect to `http://127.0.0.1:8765/mcp` with a bearer token read locally from `.powerbridge/state/local.key`. Use your client's credential store or environment-variable support. Clients with stdio support, including OpenJarvis, can launch `.powerbridge/.venv/Scripts/python.exe` with the full path to `stdio_client.py` as an argument. The adapter reads the credential locally. Keep both its command and script paths absolute if the client runs from another folder.

### What you can do

- Run PowerShell with `execute_powershell` or Python with `execute_python`. Poll the returned ID using `get_execution_result`. Request another page with the returned stdout or stderr offset.
- Set a session's directory with `set_working_directory`, read it with `get_working_directory`, or list sessions with `list_active_sessions`.
- Use `cancel_execution` to stop a job, `get_execution_history` to browse results, and `health_check` or `get_system_status` to check readiness.

PowerBridge retains result metadata and bounded, scrubbed output in its private state directory. It restricts inherited environment variables and redacts common secret patterns. A command can still read or transmit data available to its Windows account. Treat command output as untrusted and keep secrets out of chat and command arguments.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| PowerBridge is absent from the ChatGPT picker | Confirm that the private plugin was created and connected in the same account or workspace. Try a new regular chat. |
| Tunnel unavailable | Run `.\PowerBridge.ps1 tunnel-doctor`, then `.\PowerBridge.ps1 tunnel-run`. Check `http://127.0.0.1:8766/readyz` for HTTP 200 with `ready`. |
| Doctor reports HTTP 401 from loopback | Doctor's reachability probe is unauthenticated. The running tunnel uses its configured local header. Check readiness and run the ChatGPT smoke test. |
| Doctor reports missing OAuth metadata | This project uses static upstream credentials. Confirm that the generated profile contains `mcp.oauth_discovery: disabled`. |
| Local connection is refused | Run `.\PowerBridge.ps1 status` and `start`. Check whether another instance uses port 8765. |
| Stop access now | Run `.\PowerBridge.ps1 stop`. This cancels work and rejects new calls. Run `resume` locally to re-enable it. If a credential was exposed, revoke the OpenAI runtime key and rotate the appropriate PowerBridge key with `rotate-tunnel` or `rotate-local`. |

## Test and license

```powershell
.\.powerbridge\.venv\Scripts\python.exe -B .\test_e2e.py
```

The Windows test suite uses a temporary service and covers authentication, PowerShell and Python execution, output, timeouts, descendant cancellation, persistence and credential rotation. The end-to-end ChatGPT test above requires your own tunnel and account authorization.

Released under the [MIT License](LICENSE).
