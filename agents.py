"""Register Sift's MCP server with coding and work agents on this computer.

Each target is a config file the agent already reads. Writing keeps the rest of the file intact and leaves
a .bak copy next to it first.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

HOME = Path.home()
APPDATA = Path(os.environ.get("APPDATA", HOME / "AppData" / "Roaming"))
NAME = "sift"
TIMEOUT = 1800


def _claude_desktop() -> Path:
    if sys.platform == "darwin":
        return HOME / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    if os.name == "nt":
        return APPDATA / "Claude" / "claude_desktop_config.json"
    return HOME / ".config" / "Claude" / "claude_desktop_config.json"


TARGETS = {
    "codex": {"name": "Codex", "file": HOME / ".codex" / "config.toml", "kind": "toml",
              "hint": {"zh": "Codex 命令行、IDE 插件和桌面版共用这个配置。", "en": "Shared by the Codex CLI, IDE extension and desktop app."}},
    "antigravity": {"name": "Antigravity", "file": HOME / ".gemini" / "config" / "mcp_config.json", "kind": "json",
                    "extra": {"timeoutSeconds": TIMEOUT},
                    "hint": {"zh": "Antigravity 应用、IDE 和 CLI 共用这个配置。", "en": "Shared by the Antigravity app, IDE and CLI."}},
    "workbuddy": {"name": "WorkBuddy", "file": HOME / ".workbuddy" / "mcp.json", "kind": "json",
                  "extra": {"type": "stdio"},
                  "hint": {"zh": "写入后在 WorkBuddy 桌面端「连接器 > 自定义连接器」里打开 sift 的开关。", "en": "Then turn on sift under Connectors > Custom connectors in the WorkBuddy desktop app."}},
    "claude_desktop": {"name": "Claude Desktop", "file": _claude_desktop(), "kind": "json",
                       "hint": {"zh": "Claude 桌面版的本地 MCP 配置。", "en": "The Claude desktop app's local MCP config."}},
    "claude_code": {"name": "Claude Code", "file": None, "kind": "command",
                    "hint": {"zh": "在终端运行下面这行命令。", "en": "Run this command in a terminal."}},
}


def server_entry(command: list[str]) -> dict:
    return {"command": command[0], "args": [*command[1:], "--mcp"]}


def _toml_str(value: str) -> str:
    return "'" + value + "'" if "'" not in value else json.dumps(value)


def toml_block(command: list[str]) -> str:
    entry = server_entry(command)
    args = ", ".join(_toml_str(a) for a in entry["args"])
    return f"[mcp_servers.{NAME}]\ncommand = {_toml_str(entry['command'])}\nargs = [{args}]\ntool_timeout_sec = {TIMEOUT}\n"


def json_block(target: dict, command: list[str]) -> dict:
    return {"mcpServers": {NAME: {**server_entry(command), **target.get("extra", {})}}}


def snippet(key: str, command: list[str]) -> str:
    target = TARGETS[key]
    if target["kind"] == "toml":
        return toml_block(command)
    if target["kind"] == "json":
        return json.dumps(json_block(target, command), ensure_ascii=False, indent=2)
    quoted = " ".join(f'"{c}"' for c in server_entry(command)["args"])
    return f'claude mcp add --scope user {NAME} -- "{server_entry(command)["command"]}" {quoted}'


def _registered(key: str) -> bool:
    target = TARGETS[key]
    path = target["file"]
    if path is None or not path.is_file():
        return False
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    if target["kind"] == "toml":
        return re.search(rf"^\[mcp_servers\.{NAME}\]", text, re.M) is not None
    try:
        return NAME in (json.loads(text or "{}").get("mcpServers") or {})
    except json.JSONDecodeError:
        return False


def status(command: list[str]) -> list[dict]:
    out = []
    for key, target in TARGETS.items():
        path = target["file"]
        out.append({"id": key, "name": target["name"], "hint": target["hint"], "kind": target["kind"],
                    "file": str(path) if path else "", "detected": bool(path and path.parent.exists()),
                    "registered": _registered(key), "snippet": snippet(key, command),
                    "installable": target["kind"] != "command"})
    return out


def install(key: str, command: list[str]) -> dict:
    target = TARGETS[key]
    path: Path = target["file"]
    if path is None:
        raise ValueError("manual_only")
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    if text:
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    if target["kind"] == "toml":
        block = toml_block(command)
        pattern = re.compile(rf"^\[mcp_servers\.{NAME}\]\n(?:(?!^\[).*\n?)*", re.M)
        if pattern.search(text):
            text = pattern.sub(lambda _: block + "\n", text, count=1)
        else:
            text = (text.rstrip() + "\n\n" if text.strip() else "") + block
        path.write_text(text, encoding="utf-8")
    else:
        try:
            data = json.loads(text) if text.strip() else {}
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path} 不是有效的 JSON，请先手动修好：{exc}") from exc
        data.setdefault("mcpServers", {})[NAME] = json_block(target, command)["mcpServers"][NAME]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"file": str(path), "registered": _registered(key)}


def test(command: list[str]) -> dict:
    """Start Sift's MCP server exactly as the agents will, and ask it which tools it offers."""
    import subprocess
    entry = server_entry(command)
    messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    try:
        proc = subprocess.run([entry["command"], *entry["args"]], input="\n".join(json.dumps(m) for m in messages) + "\n",
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    tools = []
    for line in proc.stdout.splitlines():
        try:
            reply = json.loads(line)
        except ValueError:
            continue
        if reply.get("id") == 2:
            tools = [t["name"] for t in reply.get("result", {}).get("tools", [])]
    if not tools:
        return {"ok": False, "error": (proc.stderr or proc.stdout or "no reply")[-400:]}
    return {"ok": True, "tools": tools}
