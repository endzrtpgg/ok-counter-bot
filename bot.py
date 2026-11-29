
import os
import sqlite3
import discord
from discord import app_commands

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID", "0"))

if not TOKEN or not GUILD_ID:
    raise RuntimeError("DISCORD_TOKEN oder Server-ID fehlt!")

GUILD = discord.Object(id=GUILD_ID)

intents = discord.Intents.default()
intents.message_content = True

bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)

db = sqlite3.connect("ok_counter.db")

db.execute("""
CREATE TABLE IF NOT EXISTS scores (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    count INTEGER DEFAULT 0
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS settings (
    name TEXT PRIMARY KEY,
    value TEXT
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS spam_protection (
    name TEXT PRIMARY KEY,
    user_id TEXT
)
""")

db.commit()


def get_channel():
    row = db.execute(
        "SELECT value FROM settings WHERE name='channel'"
    ).fetchone()

    return int(row[0]) if row else None


def get_last_user():
    row = db.execute(
        "SELECT user_id FROM spam_protection WHERE name='last_ok'"
    ).fetchone()

    return row[0] if row else None


def set_last_user(user_id):
    db.execute("""
        INSERT INTO spam_protection (name, user_id)
        VALUES ('last_ok', ?)
        ON CONFLICT(name)
        DO UPDATE SET user_id=excluded.user_id
    """, (user_id,))
    db.commit()


@bot.event
async def on_ready():
    await tree.sync(guild=GUILD)
    print(f"OK Counter online: {bot.user}")


@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if not message.guild or message.guild.id != GUILD_ID:
        return

    channel_id = get_channel()

    if channel_id is None:
        return

    if message.channel.id != channel_id:
        return

    if message.content.strip().casefold() != "ok":
        return

    uid = str(message.author.id)

    # Spam-Schutz
    if get_last_user() == uid:
        try:
            await message.add_reaction("❌")
        except discord.Forbidden:
            print("Fehlende Rechte für Reaktionen.")

        try:
            await message.author.send(
                "❌ Du musst auf ein anderes OK warten!"
            )
        except discord.Forbidden:
            print("DM konnte nicht gesendet werden.")

        return

    username = message.author.display_name

    # OK zählen
    db.execute("""
        INSERT INTO scores (user_id, username, count)
        VALUES (?, ?, 1)
        ON CONFLICT(user_id)
        DO UPDATE SET
            username=excluded.username,
            count=count+1
    """, (uid, username))

    db.commit()

    # Letzten OK-Nutzer speichern
    set_last_user(uid)

    # Reaktion setzen
    try:
        await message.add_reaction("👌")
    except discord.Forbidden:
        print("Fehlende Rechte für Reaktionen.")


@tree.command(
    name="setchannel",
    description="Legt den OK-Zähl-Channel fest",
    guild=GUILD
)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(channel="Channel für den OK Counter")
async def setchannel(
    interaction: discord.Interaction,
    channel: discord.TextChannel
):

    db.execute("""
        INSERT INTO settings (name, value)
        VALUES ('channel', ?)
        ON CONFLICT(name)
        DO UPDATE SET value=excluded.value
    """, (str(channel.id),))

    db.commit()

    await interaction.response.send_message(
        f"✅ OK Counter ist jetzt in {channel.mention} aktiv!",
        ephemeral=True
    )


@setchannel.error
async def setchannel_error(interaction, error):

    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message(
            "❌ Nur Administratoren dürfen das!",
            ephemeral=True
        )


@tree.command(
    name="oktop",
    description="Zeigt das OK Leaderboard",
    guild=GUILD
)
async def oktop(interaction: discord.Interaction):

    channel_id = get_channel()

    if channel_id is None:
        return await interaction.response.send_message(
            "❌ Ein Admin muss zuerst /setchannel verwenden.",
            ephemeral=True
        )

    if interaction.channel_id != channel_id:
        return await interaction.response.send_message(
            "❌ Dieser Befehl funktioniert nur im OK-Channel!",
            ephemeral=True
        )

    rows = db.execute("""
        SELECT user_id, username, count
        FROM scores
        ORDER BY count DESC, username ASC
        LIMIT 10
    """).fetchall()

    own = db.execute(
        "SELECT count FROM scores WHERE user_id=?",
        (str(interaction.user.id),)
    ).fetchone()

    own_count = own[0] if own else 0

    rank = db.execute(
        "SELECT COUNT(*) FROM scores WHERE count > ?",
        (own_count,)
    ).fetchone()[0] + 1

    embed = discord.Embed(
        title="🏆 OK LEADERBOARD",
        color=discord.Color.green()
    )

    medals = ["🥇", "🥈", "🥉"]
    lines = []

    for i, (uid, username, count) in enumerate(rows):
        medal = medals[i] if i < 3 else f"#{i+1}"
        lines.append(
            f"{medal} **{username}** — {count:,} OKs"
        )

    embed.description = "\n".join(lines) or "Noch keine OKs!"

    embed.add_field(
        name="👤 Dein persönlicher Rang",
        value=(
            f"**#{rank}** — {own_count:,} OKs"
            if own else "Du hast noch keine OKs gesammelt!"
        ),
        inline=False
    )

    await interaction.response.send_message(embed=embed)


bot.run(TOKEN)
