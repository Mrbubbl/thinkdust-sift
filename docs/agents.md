# 在 Agent 里用 Sift / Using Sift from coding agents

最简单：打开 Sift，点「接入 Agent」，在对应应用旁点「一键接入」，然后重启那个应用。下面是手动配置的写法。打包版把 `python.exe` + `mcp_server.py` 换成 `Sift\sift-cli.exe` 加参数 `--mcp`。
Easiest: open Sift, go to the Agents tab and click Connect, then restart that app. Manual setup follows; with the packaged app use `Sift\sift-cli.exe` with the argument `--mcp`.

先按 README 装好依赖（双击一次启动脚本就会建好 `.venv`），然后把 MCP 服务注册到你用的工具里。下面的路径换成你电脑上 Sift 文件夹的实际位置。
Install the dependencies first (running the launcher once creates `.venv`), then register the MCP server. Replace the paths with where Sift lives on your computer.

API Key 写在 Sift 文件夹的 `.env` 里即可，MCP 服务会自动读取。Put the key in the `.env` file inside the Sift folder; the server reads it.

## Codex (CLI, IDE extension, desktop app)

```bash
codex mcp add sift -- "C:\path\to\thinkdust-sift\.venv\Scripts\python.exe" "C:\path\to\thinkdust-sift\mcp_server.py"
```

或者编辑 `~/.codex/config.toml` / or edit `~/.codex/config.toml`:

```toml
[mcp_servers.sift]
command = 'C:\path\to\thinkdust-sift\.venv\Scripts\python.exe'
args = ['C:\path\to\thinkdust-sift\mcp_server.py']
tool_timeout_sec = 1800   # sifting a folder can take a while
```

macOS: `command = "/path/to/thinkdust-sift/.venv/bin/python"`.

## Google Antigravity (app, IDE, CLI)

Edit `~/.gemini/config/mcp_config.json` (all projects) or `<workspace>/.agents/mcp_config.json` (one project):

```json
{
  "mcpServers": {
    "sift": {
      "command": "C:\\path\\to\\thinkdust-sift\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\thinkdust-sift\\mcp_server.py"],
      "timeoutSeconds": 1800
    }
  }
}
```

## WorkBuddy (Tencent)

Desktop app only. Edit `~/.workbuddy/mcp.json` (WorkBuddy opens it from Connectors > Custom connectors > Configure MCP), then turn on `sift` in the list:

```json
{
  "mcpServers": {
    "sift": { "type": "stdio", "command": "C:\\path\\to\\Sift\\sift-cli.exe", "args": ["--mcp"] }
  }
}
```

## Claude Code

```bash
claude mcp add sift -- "C:\path\to\thinkdust-sift\.venv\Scripts\python.exe" "C:\path\to\thinkdust-sift\mcp_server.py"
```

You can also copy this folder into a skills directory so `SKILL.md` sits at its root.

## 试一下 / Try it

> 用 Sift 的 shoot-check 模板，轻度模式，先试 10 条 D:\素材\0813，告诉我哪些失焦、哪些可以用。
>
> Run Sift's privacy template on ~/Videos/vlog at standard depth and list every clip with a readable licence plate, with timestamps.
>
> 把 sift-talking-head.csv 里每组最好的一条导出成 Premiere XML。

## HeyGen and other AI video tools

Download the generated videos into one folder and save each script or prompt next to its video with the same name, for example `intro.mp4` and `intro.script.txt` (or `.prompt.txt`). The `ai-avatar` and `ai-video-qa` templates then also check whether each video matches its script or prompt. An agent that generates videos through the HeyGen API can call `sift_run` on its download folder and regenerate the clips that come back flagged.
