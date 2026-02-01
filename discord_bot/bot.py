import discord
import os
import asyncio
import json
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_BOT_TOKEN")
intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)

# Paths to the MCP servers
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
QUERY_SERVER_PATH = os.path.join(PROJECT_ROOT, "mcp_query", "main.py")
FORMAT_SERVER_PATH = os.path.join(PROJECT_ROOT, "mcp_format", "main.py")

async def run_mcp_query(query: str):
    server_params = StdioServerParameters(
        command="uv",
        args=["run", QUERY_SERVER_PATH],
        env=os.environ.copy()
    )
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("search_person", arguments={"query": query})
            return result.content[0].text

async def run_mcp_format(json_data: str, user_query: str):
    server_params = StdioServerParameters(
        command="uv",
        args=["run", FORMAT_SERVER_PATH],
        env=os.environ.copy()
    )
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("format_response", arguments={"json_data": json_data, "user_query": user_query})
            return result.content[0].text

@client.event
async def on_ready():
    print(f'Logged in as {client.user}')

@client.event
async def on_message(message):
    if message.author == client.user:
        return

    if message.content.startswith('!search '):
        user_query = message.content[8:]
        await message.channel.send(f"🔍 Searching for: {user_query}...")
        
        try:
            # Step 1: Query MCP Server
            raw_json = await run_mcp_query(user_query)
            
            # Step 2: Format MCP Server
            human_response = await run_mcp_format(raw_json, user_query)
            
            # Step 3: Send result
            await message.channel.send(human_response)
        except Exception as e:
            await message.channel.send(f"❌ Error: {str(e)}")

if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
