import os
from dotenv import load_dotenv
from discord_bot_client import bot

load_dotenv()

def run():
    print("Starting Discord Bot...")
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        print("ERROR: DISCORD_BOT_TOKEN not found in .env")
        return
    bot.run(token)

if __name__ == "__main__":
    run()
