"""Run the MCP server with the fake Gemini client (used by tests/regress.py)."""
import fake_gemini

fake_gemini.install()
import mcp_server  # noqa: E402

mcp_server.main()
