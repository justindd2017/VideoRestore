"""Optional stdio MCP: read Resolve metadata and generate marker proposals.
Mutations deliberately excluded; use explicit local approval via resolve_automation.
Install mcp separately in the backend environment.
"""
from mcp.server.fastmcp import FastMCP
from resolve_automation import project_info,marker_plan
mcp=FastMCP('VideoRestore')
@mcp.tool()
def inspect_resolve()->dict:
    """Read current project and timeline metadata without changing it."""
    return project_info()
@mcp.tool()
def propose_damage_markers(report:dict,min_pixels:int=1,clip_offset:int=0)->list:
    """Return relative timeline marker proposals from a completed report. No project changes."""
    return marker_plan(report,min_pixels,clip_offset)
if __name__=='__main__':mcp.run(transport='stdio')
