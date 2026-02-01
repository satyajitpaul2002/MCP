import asyncio
import os
import sys
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

# Add root to sys.path to import services
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from services.rocketreach_service import RocketReachService
load_dotenv()

# Initialize FastMCP server
mcp = FastMCP("RocketReach Query Server")
service = RocketReachService()

@mcp.tool()
async def search_person(query: str):
    """
    Search for a person on RocketReach by name.
    Returns JSON data with matching profiles.
    """
    print(f"[MCP-QUERY] Tool 'search_person' called with query: {query}", file=sys.stderr)
    result = await service.search_person(query)
    return result

if __name__ == "__main__":
    mcp.run()
