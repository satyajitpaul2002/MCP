import asyncio
import os
import sys
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from openai import AsyncOpenAI

# Add root to sys.path to import services and prompts
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from services.rocketreach_service import RocketReachService
from system_prompts import FORMATTER_PROMPT

load_dotenv()

# Initialize FastMCP server
mcp = FastMCP("Unified Search & Format Server")
service = RocketReachService()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
client = AsyncOpenAI(api_key=OPENAI_API_KEY)

@mcp.tool()
async def search_and_summarize(query: str):
    """
    Combines searching RocketReach and formatting the result into one step.
    Significantly faster than separate calls.
    """
    print(f"[MCP-UNIFIED] Tool 'search_and_summarize' called for: {query}", file=sys.stderr)
    
    # 1. Search (Internal function call, no process overhead)
    print(f"[MCP-UNIFIED] Searching...", file=sys.stderr)
    json_result = await service.search_person(query)
    
    # 2. Format (Internal function call)
    print(f"[MCP-UNIFIED] Formatting...", file=sys.stderr)
    
    user_prompt = f"User asked: '{query}'\n\nJSON Data: {json_result}\n\nPlease format this into a clear, human-readable response."
    
    try:
        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": FORMATTER_PROMPT},
                {"role": "user", "content": user_prompt}
            ]
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"[ERROR] Unified Format failed: {str(e)}", file=sys.stderr)
        return f"Error during formatting: {str(e)}"

if __name__ == "__main__":
    mcp.run()
