# main.py
import discord
from discord.ext import commands
import os

# ------------------------------
# Intents
# ------------------------------
intents = discord.Intents.default()
intents.message_content = True  # needed to read messages for leveling
intents.members = True     

# ------------------------------
# Bot setup
# ------------------------------
bot = commands.Bot(command_prefix="!", intents=intents)

# ------------------------------
# On ready
# ------------------------------
@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print("------")
    
# ------------------------------
# Load your leveling cog
# ------------------------------
try:
    bot.load_extension("cogs.leveling")
    print("Leveling cog loaded successfully!")
except Exception as e:
    print(f"Failed to load leveling cog: {e}")

# ------------------------------
# Run the bot
# ------------------------------
# Option 1: Environment variable (recommended)
token = os.getenv("DISCORD_TOKEN")

# Option 2: Hardcode temporarily for testing
# token = "PASTE_YOUR_REAL_BOT_TOKEN_HERE"

if not token:
    print("Error: DISCORD_TOKEN not set!")
else:
    bot.run(token)