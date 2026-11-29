
import os
import sqlite3
import discord
from discord import app_commands

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID", "0"))

if not TOKEN or not GUILD_ID:
    raise RuntimeError("DISCORD_TOKEN oder GUILD_ID fehlt!")

GUILD = discord.Object(id=GUILD_ID)

intents = discord.Intents.default()
intents.message_content = True

bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)

db = sqlite3.connect("ok_counter.db")
db.execute("""
CREATE TABLE IF NOT EXISTS scores (
    user_id TEXT PRIMARY KEY,
    username TEXT,
    count INTEGER DEFAULT 0
)
""")
db.commit()


@bot.event
async def on_ready():
    await tree.sync(guild=GUILD)
    print(f"OK Counter online: {bot.user}")


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    if message.guild is None or message.guild.id != GUILD_ID:
        return

    if message.content.strip().casefold() != "ok":
        return

    user_id = str(message.author.id)
    username = message.author.display_name

    db.execute("""
    INSERT INTO scores (user_id, username, count)
    VALUES (?, ?, 1)
    ON CONFLICT(user_id)
    DO UPDATE SET
        username = excluded.username,
        count = count + 1
    """, (user_id, username))
    db.commit()

    count = db.execute(
        "SELECT count FROM scores WHERE user_id = ?",
        (user_id,)
    ).fetchone()[0]

    try:
        await message.add_reaction("👌")
        await message.reply(
            f"👌 **{username}** hat jetzt **{count} OKs**!",
            mention_author=False
        )
    except discord.Forbidden:
        print("Mir fehlen Nachrichten- oder Reaktionsrechte.")


@tree.command(
    name="oktop",
    description="Zeigt das OK-Leaderboard"
)
async def oktop(interaction: discord.Interaction):

    if interaction.guild_id != GUILD_ID:
        return await interaction.response.send_message(
            "Dieser Bot ist nur für seinen Server!",
            ephemeral=True
        )

    rows = db.execute("""
        SELECT user_id, username, count
        FROM scores
        ORDER BY count DESC, username ASC
        LIMIT 10
    """).fetchall()

    own = db.execute(
        "SELECT count FROM scores WHERE user_id = ?",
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

    if rows:
        lines = []
        for i, (user_id, username, count) in enumerate(rows):
            medal = medals[i] if i < 3 else f"**#{i+1}**"
            lines.append(
                f"{medal} **{username}** — {count:,} OKs"
            )

        embed.description = "\n".join(lines)
    else:
        embed.description = "Noch keine OKs gezählt!"

    embed.add_field(
        name="👤 Dein persönlicher Rang",
        value=f"**#{rank}** — {own_count:,} OKs",
        inline=False
    )

    await interaction.response.send_message(embed=embed)


bot.run(TOKEN)
