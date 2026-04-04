import discord
from discord.ext import commands
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')

# Set up intents
intents = discord.Intents.default()
intents.message_content = True  # Enable access to message content

# Create bot instance
bot = commands.Bot(command_prefix='!', intents=intents)

# Event: Bot is ready
@bot.event
async def on_ready():
    print(f'Logado como {bot.user.name} - {ID: bot.user.id}')
    print('------')

# Command: Ping
@bot.command(name='ping', help='Pong!')
async def ping(ctx):
    await ctx.send('Latência: {0}ms'.format(round(bot.latency * 1000)))

# Run the bot
if __name__ == '__main__':
    bot.run(TOKEN)