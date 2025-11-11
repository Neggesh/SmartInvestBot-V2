import discord
from discord.ext import commands
import yfinance as yf
import json
import asyncio
import os
from datetime import datetime

# ——————————————————————————————
# CONFIG BOT
# ——————————————————————————————
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="/", intents=intents, help_command=None)

# ——————————————————————————————
# FICHIER PORTFOLIO
# ——————————————————————————————
PORTFOLIO_FILE = "portfolio.json"

def load_portfolio():
    if os.path.exists(PORTFOLIO_FILE):
        with open(PORTFOLIO_FILE, "r") as f:
            return json.load(f)
    return {}

def save_portfolio(data):
    with open(PORTFOLIO_FILE, "w") as f:
        json.dump(data, f, indent=4)

portfolio = load_portfolio()

# ——————————————————————————————
# FONCTIONS BOURSE
# ——————————————————————————————
def get_price(ticker):
    try:
        stock = yf.Ticker(ticker)
        return stock.history(period="1d")["Close"].iloc[-1]
    except:
        return None

def predict_trend(ticker):
    try:
        stock = yf.Ticker(ticker)
        hist = stock.history(period="5d")["Close"]
        if len(hist) < 2:
            return "❓"
        change = (hist.iloc[-1] - hist.iloc[-2]) / hist.iloc[-2] * 100
        if change > 1:
            return "Up"
        elif change < -1:
            return "Down"
        else:
            return "Stable"
    except:
        return "❓"

# ——————————————————————————————
# COMMANDES DISCORD
# ——————————————————————————————
@bot.event
async def on_ready():
    print(f"[BOT PRÊT] {bot.user} - v5 IA Prédictive")
    await bot.change_presence(activity=discord.Game(name="Investir avec IA"))

@bot.command()
async def act(ctx):
    """Affiche l'actif en cours"""
    if not portfolio:
        await ctx.send("Aucun investissement actif.")
        return
    msg = "**ACTIFS EN COURS**\n"
    for user_id, data in portfolio.items():
        user = bot.get_user(int(user_id)) or user_id
        price = get_price(data["ticker"]) or "N/A"
        trend = predict_trend(data["ticker"])
        msg += f"• **{user}** → {data['montant']}€ sur `{data['ticker']}` → {price:.2f}€ {trend}\n"
    await ctx.send(msg)

@bot.command()
async def jai_investi(ctx, montant: float, ticker: str):
    """Investir dans un actif"""
    ticker = ticker.upper()
    price = get_price(ticker)
    if not price:
        await ctx.send(f"Actif `{ticker}` non trouvé.")
        return
    portfolio[str(ctx.author.id)] = {
        "montant": montant,
        "ticker": ticker,
        "date": datetime.now().isoformat()
    }
    save_portfolio(portfolio)
    await ctx.send(f"{ctx.author.mention} a investi **{montant}€** sur `{ticker}` à {price:.2f}€ {predict_trend(ticker)}")

@bot.command()
async def re_invest(ctx):
    """Réinvestir automatiquement"""
    if str(ctx.author.id) not in portfolio:
        await ctx.send("Tu n'as rien investi.")
        return
    data = portfolio[str(ctx.author.id)]
    price = get_price(data["ticker"])
    if not price:
        await ctx.send("Erreur prix.")
        return
    nouveau = data["montant"] * (price / get_price(data["ticker"]))  # Simule réinvest
    data["montant"] = round(nouveau, 2)
    save_portfolio(portfolio)
    await ctx.send(f"{ctx.author.mention} → Réinvesti ! Nouveau montant : **{data['montant']}€**")

# ——————————————————————————————
# LANCEMENT BOT
# ——————————————————————————————
import os
bot.run(os.getenv("MTQzNzUzMDEwMDM3MDUwOTkzNg.GcuT2f.0H-iKmJjDWDf4RXbai1x4rhnga8GnT1W0I7cD0"))