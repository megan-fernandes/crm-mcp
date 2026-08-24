from fastmcp import FastMCP

mcp: FastMCP = FastMCP(name="CRM MCP Gateway")

# POC has no auth/session layer (see mcp-instructions.md scope), so every tool call is attributed
# to this fixed actor for audit purposes.
DEFAULT_ACTOR = "mcp-agent"
