"""Sift by ThinkDust · single entry point for the packaged app and for agents.

    Sift.exe / python app.py          open the workspace in the browser
    sift-cli --mcp                    run the MCP server for Codex, Antigravity, WorkBuddy, Claude
    sift-cli cli <sift.py args>       command line (same options as sift.py)
    sift-cli export <csv> --format …  export for DaVinci Resolve or Premiere
"""
import sys


def _utf8_console():
    """Windows consoles default to a legacy code page; Sift prints Chinese and paths, so use UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main():
    _utf8_console()
    argv = sys.argv[1:]
    if argv[:1] == ["--mcp"]:
        import mcp_server
        mcp_server.main()
    elif argv[:1] == ["--pick"]:
        import workspace
        print(workspace.pick(argv[1] if len(argv) > 1 else "input"))
    elif argv[:1] == ["cli"]:
        import sift
        sys.exit(sift.main(argv[1:]))
    elif argv[:1] == ["export"]:
        import export_nle
        export_nle.main(argv[1:])
    else:
        import workspace
        workspace.main(argv)


if __name__ == "__main__":
    main()
