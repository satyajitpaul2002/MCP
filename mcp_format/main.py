import asyncio
import os
import sys
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from openai import AsyncOpenAI

# Add root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from system_prompts import FORMATTER_PROMPT

load_dotenv()

# Initialize FastMCP server
mcp = FastMCP("JSON Format Server")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")

client = AsyncOpenAI(api_key=OPENAI_API_KEY)

@mcp.tool()
async def format_response(json_data: str, user_query: str):
    """
    Takes JSON data and a user query, and returns a human-readable summary.
    """
    print(f"[MCP-FORMAT] Tool 'format_response' called for query: {user_query}", file=sys.stderr)
    
    user_prompt = f"User asked: '{user_query}'\n\nJSON Data: {json_data}\n\nPlease format this into a clear, human-readable response."
    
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
        print(f"[ERROR] MCP Format failed: {str(e)}", file=sys.stderr)
        return f"Error during formatting: {str(e)}"

if __name__ == "__main__":
    mcp.run()
