import discord
import os
import json
import re
from discord import app_commands
from discord.ext import commands
from openai import AsyncOpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from system_prompts import SELECTOR_PROMPT, EXECUTOR_PROMPT
from dotenv import load_dotenv

# Load environment variables at the very beginning
load_dotenv()

class DiscordBotClient(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        # Set command_prefix even if only using slash commands
        super().__init__(command_prefix="!", intents=intents)
        
        # Initialize OpenAI
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            print("[CRITICAL] OPENAI_API_KEY not found in environment!")
        self.openai_client = AsyncOpenAI(api_key=api_key)
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o")
        
        # Paths to MCP servers
        self.script_dir = os.path.dirname(os.path.abspath(__file__))
        self.query_server_path = os.path.join(self.script_dir, "mcp_query", "main.py")
        self.format_server_path = os.path.join(self.script_dir, "mcp_format", "main.py")
        self.unified_server_path = os.path.join(self.script_dir, "mcp_unified", "main.py")

    async def setup_hook(self):
        """Called when the bot is starting up."""
        print("Syncing slash commands...")
        try:
            # Sync commands to Discord
            synced = await self.tree.sync()
            print(f"Synced {len(synced)} command(s): {[c.name for c in synced]}")
        except Exception as e:
            print(f"Failed to sync commands: {e}")

    def clean_json_response(self, text):
        """Extracts JSON from markdown code blocks or raw text."""
        match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if match:
            return match.group(1).strip()
        return text.strip()

    async def run_selector(self, user_query):
        print(f"[BOT] Selector LLM -> tool selection for: {user_query}")
        response = await self.openai_client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": SELECTOR_PROMPT}, {"role": "user", "content": user_query}]
        )
        return response.choices[0].message.content.strip()

    async def run_executor(self, user_query, tool_name):
        print(f"[BOT] Executor LLM -> parameter generation for: {tool_name}")
        response = await self.openai_client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": EXECUTOR_PROMPT}, {"role": "user", "content": f"Tool: {tool_name}\nQuery: {user_query}"}]
        )
        raw_content = response.choices[0].message.content
        cleaned_content = self.clean_json_response(raw_content)
        try:
            return json.loads(cleaned_content)
        except json.JSONDecodeError as e:
            print(f"[CRITICAL] JSON Parsing failed: {e}. Raw content: {raw_content}")
            raise e

    async def call_mcp_query(self, tool_name, params):
        print(f"[BOT] Executing MCP Tool: {tool_name}")
        server_params = StdioServerParameters(command="uv", args=["run", self.query_server_path], env=os.environ.copy())
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments=params)
                return result.content[0].text

    async def call_mcp_format(self, raw_json, user_query):
        print(f"[BOT] Executing Format Tool")
        server_params = StdioServerParameters(command="uv", args=["run", self.format_server_path], env=os.environ.copy())
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool("format_response", arguments={"json_data": str(raw_json), "user_query": user_query})
                return result.content[0].text
    
    async def call_mcp_unified(self, query):
        """Calls the Unified MCP server which does both search and formatting."""
        print(f"[BOT] Executing Unified MCP Tool")
        server_params = StdioServerParameters(command="uv", args=["run", self.unified_server_path], env=os.environ.copy())
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool("search_and_summarize", arguments={"query": query})
                return result.content[0].text

    async def on_ready(self):
        print(f'Logged in as {self.user} (ID: {self.user.id})')
        print("Bot is ready and listening for /ask and /ask_fast commands.")

# Create the bot instance
bot = DiscordBotClient()

# --- Slash Command Definition (Visible) ---

@bot.tree.command(name="ask", description="Search using the standard Dual-Agent process (Slower, Modular)")
@app_commands.describe(query="What you want the AI to find or do")
async def ask(interaction: discord.Interaction, query: str):
    """
    Handles the /ask command (Dual-MCP).
    """
    deferred = False
    try:
        await interaction.response.defer(thinking=True)
        deferred = True
    except Exception as e:
        print(f"[ERROR] Defer failed: {e}")
        # Proceeding anyway
        
    print(f"[BOT] Processing /ask: {query}")
    start_time = discord.utils.utcnow()
    
    try:
        # 2. Selector Agent
        tool = await bot.run_selector(query)
        if tool == "NO_TOOL_REQUIRED":
            msg = f"I'm sorry, I couldn't find a specific tool to handle: `{query}`"
            if deferred:
                await interaction.followup.send(msg)
            elif interaction.channel:
                await interaction.channel.send(msg)
            return
        
        # 3. Executor Agent
        params = await bot.run_executor(query, tool)
        
        # 4. Call MCP Query
        raw_result = await bot.call_mcp_query(tool, params)
        
        # 5. Call MCP Format
        final_response = await bot.call_mcp_format(raw_result, query)
        
        end_time = discord.utils.utcnow()
        duration = (end_time - start_time).total_seconds()
        footer = f"\n\n⚡ *Response time: {duration:.2f}s (Dual-Agent System)*"
        
        full_response = final_response + footer
        
        # 6. Send Final Result (Split if too long)
        chunks = []
        if len(full_response) > 2000:
            chunks = [full_response[i:i+1900] for i in range(0, len(full_response), 1900)]
        else:
            chunks = [full_response]
            
        for chunk in chunks:
            if deferred:
                try:
                    await interaction.followup.send(chunk)
                except Exception as e:
                    print(f"[ERROR] Followup failed, trying channel: {e}")
                    if interaction.channel:
                        await interaction.channel.send(chunk)
            elif interaction.channel:
                await interaction.channel.send(chunk)
        
    except Exception as e:
        print(f"[CRITICAL] Command execution failed: {e}")
        error_msg = f"⚠️ **An error occurred**: {str(e)}"
        if deferred:
            await interaction.followup.send(error_msg)
        elif interaction.channel:
            await interaction.channel.send(error_msg)

@bot.tree.command(name="ask_fast", description="Search using the Unified process (Faster, Optimized)")
@app_commands.describe(query="What you want the AI to find")
async def ask_fast(interaction: discord.Interaction, query: str):
    """
    Handles the /ask_fast command (Unified MCP).
    """
    deferred = False
    try:
        await interaction.response.defer(thinking=True)
        deferred = True
    except Exception as e:
        print(f"[ERROR] Defer failed: {e}")
        # Proceeding anyway, will use channel.send instead of followup
        
    print(f"[BOT] Processing /ask_fast: {query}")
    start_time = discord.utils.utcnow()
    
    try:
        # Direct call to Unified MCP
        final_response = await bot.call_mcp_unified(query)
        
        end_time = discord.utils.utcnow()
        duration = (end_time - start_time).total_seconds()
        footer = f"\n\n⚡ *Response time: {duration:.2f}s (Unified System)*"
        
        full_response = final_response + footer
        
        # Send Final Result (Split if too long)
        chunks = []
        if len(full_response) > 2000:
            chunks = [full_response[i:i+1900] for i in range(0, len(full_response), 1900)]
        else:
            chunks = [full_response]
            
        for chunk in chunks:
            if deferred:
                try:
                    await interaction.followup.send(chunk)
                except Exception as e:
                    print(f"[ERROR] Followup failed, trying channel: {e}")
                    if interaction.channel:
                        await interaction.channel.send(chunk)
            else:
                if interaction.channel:
                    await interaction.channel.send(chunk)
            
    except Exception as e:
        print(f"[CRITICAL] Fast command execution failed: {e}")
        error_msg = f"⚠️ **An error occurred**: {str(e)}"
        if deferred:
            await interaction.followup.send(error_msg)
        elif interaction.channel:
            await interaction.channel.send(error_msg)
