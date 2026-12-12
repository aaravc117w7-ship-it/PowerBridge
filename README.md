# PowerBridge

Run PowerShell commands and Python scripts on your Windows PC from a compatible MCP client. PowerBridge is a small, authenticated Windows service that returns stdout, stderr and exit codes. It supports persistent working directories, paged output, timeouts and a local emergency stop.

PowerBridge runs commands with your Windows account's permissions. Anyone who can invoke the execution tools can access files, modify settings and run other programs as that account. Use a private connection under your control. The service listens only on loopback. Do not expose or forward its port to the public internet.

## Start locally

You need Windows on x64 or ARM64, Python 3.11 or newer on PATH, and a regular PowerShell window. Run these commands from the repository folder.

```powershell
.\PowerBridge.ps1 install
.\PowerBridge.ps1 start
.\PowerBridge.ps1 status
```

The installer creates a Python environment, a local database and random credentials under `.powerbridge`. It restricts access to the state directory to the current Windows user and SYSTEM. Run `enable-startup` if you want the service started at Windows sign-in. The outbound tunnel runs separately.

## Use with regular ChatGPT

Each user needs their own private [OpenAI Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels). Your ChatGPT account or workspace must allow custom MCP plugins, and your OpenAI Platform organization must allow you to create and use a tunnel.

1. Run `.\PowerBridge.ps1 install-tunnel`. This downloads the official Windows tunnel client and checks the archive's SHA-256 digest.
2. In [OpenAI Platform Tunnels](https://platform.openai.com/settings/organization/tunnels), create a dedicated tunnel and associate the intended ChatGPT workspace. Limit tunnel access to the intended user or trusted workspace members. In [OpenAI Platform API keys](https://platform.openai.com/settings/organization/api-keys), create a restricted runtime key with Tunnels **Read + Use** only.
3. From the repository folder, run the setup helper with your own tunnel ID and enter the runtime key at the masked Windows prompt. The helper starts the service, saves the key with Windows DPAPI, checks the profile and starts the tunnel. Keep the terminal open while using the connection.

   ```powershell
   .\Connect-PowerBridge.ps1 -TunnelId 'tunnel_YOUR_ID'
   ```

4. Open [ChatGPT Plugins](https://chatgpt.com/plugins) in your browser. Select **Add → Add custom MCP server**, choose **Tunnel**, and enter your tunnel ID. Select **No authentication** for upstream OAuth in this dialog. OpenAI checks access to the private tunnel, and the tunnel client independently authenticates to the loopback service with a local credential. Review the risk notice, create the plugin privately, then select **Connect PowerBridge** if shown. [OpenAI's custom MCP setup guide](https://developers.openai.com/api/docs/guides/custom-mcp-server)
5. In a regular ChatGPT web conversation, type `@`, select **PowerBridge** from the picker, and ask it to run `Get-Date` and retrieve the result. A successful test shows your PC's date and time and exit code `0`.

PowerBridge itself has no per-command approval prompt. ChatGPT can ask for confirmation because the execution tools can change the PC. Keep the computer awake and both processes running. Native desktop and iPad behavior may vary with account and workspace features. This project has been tested end to end in a regular ChatGPT web conversation.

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
