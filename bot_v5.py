import discord
from discord import app_commands
from discord.ext import commands, tasks
import yfinance as yf
import pandas as pd
import numpy as np
from sklearn.preprocessing import MinMaxScaler
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense
from datetime import datetime, timedelta
import asyncio
import json
import os

# === CONFIG BOT ===
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='/', intents=intents)

# === PORTEFEUILLE ===
PORTFOLIO_FILE = "portfolio.json"
if os.path.exists(PORTFOLIO_FILE):
    try:
        with open(PORTFOLIO_FILE, 'r', encoding='utf-8') as f:
            PORTEFEUILLE = json.load(f)
    except:
        PORTEFEUILLE = {}
else:
    PORTEFEUILLE = {}

ACTIF = True

def save_portfolio():
    with open(PORTFOLIO_FILE, 'w', encoding='utf-8') as f:
        json.dump(PORTEFEUILLE, f, indent=2, ensure_ascii=False)

# === PRÉDICTION IA (LSTM) ===
scaler = MinMaxScaler()
def predict_future(ticker, days=30):
    try:
        data = yf.download(ticker, period="2y", progress=False)['Close']
        if len(data) < 100: return None, None
        scaled = scaler.fit_transform(data.values.reshape(-1, 1))
        X = [scaled[i-60:i] for i in range(60, len(scaled))]
        X = np.array(X).reshape((len(X), 60, 1))
        model = Sequential([
            LSTM(50, return_sequences=True, input_shape=(60,1)),
            LSTM(50),
            Dense(1)
        ])
        model.compile(optimizer='adam', loss='mse')
        model.fit(X, scaled[60:], epochs=1, batch_size=32, verbose=0)
        future = []
        last = scaled[-60:].copy()
        for _ in range(days):
            pred = model.predict(last.reshape(1,60,1), verbose=0)
            future.append(pred[0][0])
            last = np.append(last[1:], pred)
        future = scaler.inverse_transform(np.array(future).reshape(-1,1))
        return future.flatten(), data.iloc[-1]
    except Exception as e:
        print(f"[ERREUR PRÉDICTION] {ticker}: {e}")
        return None, None

# === ANALYSE & EXPLICATION ===
def analyser_et_expliquer(ticker, user_id):
    pred, current = predict_future(ticker)
    if pred is None: return None
    try:
        info = yf.Ticker(ticker).info
    except:
        return None
    per = info.get('trailingPE', 30)
    beta = info.get('beta', 1.2)
    growth = info.get('revenueGrowth', 0) * 100
    target_7d = pred[6]
    multi = target_7d / current
    risque = min(100, beta * 30 + max(0, 30 - growth))
    confiance = max(0, 100 - risque + (multi - 1) * 200)
    best_day = np.argmax(pred[:14])
    vente_date = (datetime.now() + timedelta(days=best_day)).strftime("%d/%m %H:%M")
    raisons = []
    if multi > 1.1: raisons.append(f"Croissance +{(multi-1)*100:.1f}%")
    if per < 25: raisons.append(f"PER {per:.1f}")
    if growth > 8: raisons.append(f"CA +{growth:.1f}%")
    return {
        "ticker": ticker,
        "prix_actuel": round(current, 2),
        "prix_cible": round(target_7d, 2),
        "multiplicateur": round(multi, 2),
        "confiance": round(confiance),
        "risque": round(risque),
        "vente_prevue": vente_date,
        "raisons": raisons[:3],
        "positif": f"Leader dans {info.get('sector','le secteur')}"
    }

# === SURVEILLANCE VENTE ===
@tasks.loop(minutes=1)
async def check_ventes():
    if not ACTIF: return
    now = datetime.now()
    for user_id, invests in list(PORTEFEUILLE.items()):
        for inv in invests[:]:
            vente_str = inv.get("vente_prevue")
            if not vente_str: continue
            try:
                vente_dt = datetime.strptime(vente_str, "%d/%m %H:%M")
                diff = (vente_dt - now).total_seconds() / 60
                if 5 <= diff <= 10:
                    user = bot.get_user(int(user_id))
                    if user:
                        await user.send(f"**10 MIN AVANT VENTE**\nVends **{inv['ticker']}** dans 10 min !\nCible : {inv['prix_cible']} €")
                elif diff <= 0:
                    user = bot.get_user(int(user_id))
                    if user:
                        await user.send(f"**VENDS MAINTENANT !**\n**{inv['ticker']}** a atteint son pic !")
                    invests.remove(inv)
                    save_portfolio()
            except:
                continue

# === COMMANDES SLASH ===
@bot.tree.command(name="act", description="Activer les alertes")
async def activer(interaction: discord.Interaction):
    global ACTIF
    ACTIF = True
    await interaction.response.send_message("**Alertes activées !**")

@bot.tree.command(name="ds", description="Désactiver les alertes")
async def desactiver(interaction: discord.Interaction):
    global ACTIF
    ACTIF = False
    await interaction.response.send_message("**Alertes désactivées.**")

@bot.tree.command(name="jai_investi", description="Ex: /jai_investi 1000 MC.PA")
@app_commands.describe(montant="Montant en €", ticker="Action (ex: MC.PA)")
async def invest(interaction: discord.Interaction, montant: float, ticker: str):
    user_id = str(interaction.user.id)
    if user_id not in PORTEFEUILLE:
        PORTEFEUILLE[user_id] = []
    analyse = analyser_et_expliquer(ticker, user_id)
    if not analyse:
        await interaction.response.send_message(f"Impossible d'analyser **{ticker}**.")
        return
    PORTEFEUILLE[user_id].append({
        "ticker": ticker,
        "montant": montant,
        "achat_prix": analyse["prix_actuel"],
        "prix_cible": analyse["prix_cible"],
        "vente_prevue": analyse["vente_prevue"],
        "date": datetime.now().strftime("%d/%m %Y")
    })
    save_portfolio()
    embed = discord.Embed(title="INVESTISSEMENT ENREGISTRÉ", color=0x00ff00, timestamp=datetime.now())
    embed.add_field(name="Action", value=f"**{ticker}**", inline=False)
    embed.add_field(name="Montant", value=f"{montant} €", inline=True)
    embed.add_field(name="Multiplicateur", value=f"**x{analyse['multiplicateur']}**", inline=True)
    embed.add_field(name="Confiance", value=f"{analyse['confiance']}/100", inline=True)
    embed.add_field(name="Risque", value=f"{analyse['risque']}%", inline=True)
    embed.add_field(name="Vente prévue", value=analyse["vente_prevue"], inline=False)
    embed.add_field(name="Pourquoi ?", value="\n".join(analyse["raisons"]) if analyse["raisons"] else "Analyse en cours...", inline=False)
    embed.set_footer(text="SmartInvestBot v5 – IA Prédictive France 2025")
    await interaction.response.send_message(embed=embed)

# === COMMANDE : RE-INVEST (RAPPEL DERNIER INVESTISSEMENT) ===
@bot.tree.command(name="re_invest", description="Rappel de ton dernier investissement")
async def re_invest(interaction: discord.Interaction):
    user_id = str(interaction.user.id)
    if user_id not in PORTEFEUILLE or not PORTEFEUILLE[user_id]:
        await interaction.response.send_message("Tu n'as **aucun investissement** enregistré.")
        return

    dernier = PORTEFEUILLE[user_id][-1]
    embed = discord.Embed(title="RAPPEL DE TON DERNIER INVESTISSEMENT", color=0x1f8b4c, timestamp=datetime.now())
    embed.add_field(name="Action", value=f"**{dernier['ticker']}**", inline=False)
    embed.add_field(name="Montant investi", value=f"**{dernier['montant']} €**", inline=True)
    embed.add_field(name="Prix d'achat", value=f"**{dernier['achat_prix']} €**", inline=True)
    embed.add_field(name="Prix cible (7j)", value=f"**{dernier['prix_cible']} €**", inline=True)
    embed.add_field(name="Multiplicateur", value=f"**x{round(dernier['prix_cible']/dernier['achat_prix'], 2)}**", inline=True)
    embed.add_field(name="Vente prévue", value=f"**{dernier['vente_prevue']}**", inline=False)
    embed.add_field(name="Statut", value="Alerte 10 min avant active", inline=False)
    embed.set_footer(text="SmartInvestBot v5 – IA Prédictive | /re_invest pour rappel")
    await interaction.response.send_message(embed=embed)

# === COMMANDE ADMIN : SYNCHRONISATION ===
@bot.tree.command(name="sync", description="ADMIN: Forcer la synchronisation des commandes")
async def sync_commands(interaction: discord.Interaction):
    if await bot.is_owner(interaction.user):
        await bot.tree.sync()
        await interaction.response.send_message("**Commandes synchronisées avec succès !**", ephemeral=True)
    else:
        await interaction.response.send_message("**Accès refusé.** Tu n'es pas le propriétaire du bot.", ephemeral=True)

# === LANCEMENT ===
@bot.event
async def on_ready():
    await bot.tree.sync()  # SYNCHRONISATION AUTOMATIQUE AU DÉMARRAGE
    check_ventes.start()
    print(f"[BOT PRÊT] {bot.user} - v5 IA Prédictive - {datetime.now().strftime('%d/%m/%Y %H:%M')}")

# === TON TOKEN ICI ===
import os
bot.run(os.getenv("MTQzNzUzMDEwMDM3MDUwOTkzNg.GE2udL.tDhod6eR3__ain3Be2xMR_3BIQVB4SY_eyVO3Y"))