import os
import json
from typing import Optional, Dict, Any, List, Tuple

import discord
from discord.ext import commands

# ---------------- CONFIG ----------------

intents = discord.Intents.default()
intents.message_content = True  # requires Message Content Intent enabled in Developer Portal
bot = commands.Bot(command_prefix="!", intents=intents)

# 6 stats only
STATS = ["health", "stamina", "oxygen", "food", "weight", "melee"]

ALIASES = {
    # health
    "hp": "health",
    "health": "health",
    # stamina
    "stam": "stamina",
    "stamina": "stamina",
    # oxygen
    "oxy": "oxygen",
    "oxygen": "oxygen",
    # food
    "food": "food",
    # weight
    "wt": "weight",
    "weight": "weight",
    # melee
    "dmg": "melee",
    "melee": "melee",
}

DATA_FILE = "dinos.json"
DASHBOARD_ID_FILE = "dashboard_id.txt"

# ---------------- STORAGE ----------------

def ensure_files():
    if not os.path.exists(DATA_FILE):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)

def load_data() -> Dict[str, Any]:
    ensure_files()
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(data: Dict[str, Any]):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

def normalize_name(name: str) -> str:
    return " ".join(name.strip().split()).lower()

def pretty_name(name: str) -> str:
    return " ".join(w.capitalize() for w in name.split())

def normalize_stat(stat: str) -> Optional[str]:
    return ALIASES.get(stat.strip().lower())

def init_dino_if_needed(data: Dict[str, Any], dino_key: str):
    if dino_key not in data:
        data[dino_key] = {s: False for s in STATS}
    elif data[dino_key] == "complete":
        # keep it complete until someone removes a stat
        pass
    else:
        # ensure all stat keys exist
        for s in STATS:
            data[dino_key].setdefault(s, False)

def mark_complete_if_done(data: Dict[str, Any], dino_key: str) -> bool:
    if isinstance(data.get(dino_key), dict) and all(data[dino_key].get(s) for s in STATS):
        data[dino_key] = "complete"
        return True
    return False

# ---------------- DASHBOARD ----------------

def dino_progress(entry: Any) -> Tuple[int, int]:
    """Returns (merged_count, total_count=6)."""
    if entry == "complete":
        return (len(STATS), len(STATS))
    if isinstance(entry, dict):
        merged = sum(1 for s in STATS if entry.get(s))
        return (merged, len(STATS))
    return (0, len(STATS))

def build_dashboard_embed(data: Dict[str, Any]) -> discord.Embed:
    e = discord.Embed(
        title="🧬 Dino Merge Dashboard",
        description="Live breeding merge progress",
        color=0x2ecc71
    )

    total_entries = len(data)
    completed = sum(1 for v in data.values() if v == "complete")
    e.add_field(
        name="Stats Tracked",
        value="Health • Stamina • Oxygen • Food • Weight • Melee",
        inline=False
    )
    e.add_field(
        name="Summary",
        value=f"Entries: **{total_entries}**\nFully merged: **{completed}**",
        inline=True
    )

    if not data:
        e.add_field(
            name="No dinos tracked yet",
            value="Use `!bulkadd` to load your list, then `!add` / `!batch` to update merges.",
            inline=False
        )
        return e

    rows = []
    for dino_key, entry in data.items():
        merged, total = dino_progress(entry)
        pct = int((merged / total) * 100) if total else 0
        is_complete = (entry == "complete")
        rows.append((is_complete, pct, dino_key, merged))

    # complete first, then pct desc, then name
    rows.sort(key=lambda x: (-int(x[0]), -x[1], x[2]))

    lines = []
    for is_complete, pct, dino_key, merged in rows[:25]:
        name = pretty_name(dino_key)
        if is_complete:
            lines.append(f"**{name}** — ✅ **FULLY MERGED**")
        else:
            lines.append(f"**{name}** — **{pct}%** ({merged}/6)")

    e.add_field(name="Overview (top 25)", value="\n".join(lines), inline=False)
    if len(rows) > 25:
        e.set_footer(text=f"Showing 25 of {len(rows)}. Use !info for refresh. Use !overview <dino> for a specific one.")
    return e

async def update_dashboard(channel: discord.TextChannel):
    data = load_data()
    embed = build_dashboard_embed(data)

    # edit existing dashboard if possible
    if os.path.exists(DASHBOARD_ID_FILE):
        with open(DASHBOARD_ID_FILE, "r", encoding="utf-8") as f:
            raw = f.read().strip()
        if raw.isdigit():
            msg_id = int(raw)
            try:
                msg = await channel.fetch_message(msg_id)
                await msg.edit(embed=embed)
                return
            except Exception:
                pass

    # otherwise create a new dashboard
    msg = await channel.send(embed=embed)
    with open(DASHBOARD_ID_FILE, "w", encoding="utf-8") as f:
        f.write(str(msg.id))

# ---------------- EVENTS ----------------

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (id={bot.user.id})")

    # Choose the first channel the bot can speak in for each guild
    for guild in bot.guilds:
        channel = None
        for ch in guild.text_channels:
            perms = ch.permissions_for(guild.me)
            if perms.send_messages and perms.embed_links:
                channel = ch
                break
        if channel is None:
            continue

        welcome = discord.Embed(
            title="🦖 Dino Tracker Online",
            description=(
                "**Tracking breeding merges for these stats:**\n\n"
                "• **Health** (hp)\n"
                "• **Stamina** (stam)\n"
                "• **Oxygen** (oxy)\n"
                "• **Food**\n"
                "• **Weight** (wt)\n"
                "• **Melee** (dmg)\n\n"
                "**Commands:**\n"
                "`!bulkadd` – paste all dinos (new lines or commas)\n"
                "`!add <dino> <stat>` – mark a stat merged\n"
                "`!remove <dino> <stat>` – remove a merged stat\n"
                "`!batch` – update many dinos + stats at once\n"
                "`!overview <dino>` – view one dino’s progress\n"
                "`!dashboard` / `!info` – refresh the dashboard"
            ),
            color=0x3498db
        )

        await channel.send(embed=welcome)
        await update_dashboard(channel)

# ---------------- COMMANDS ----------------

@bot.command()
async def info(ctx: commands.Context):
    """Refresh the dashboard embed in the current channel."""
    await update_dashboard(ctx.channel)

@bot.command()
async def dashboard(ctx: commands.Context):
    """Alias for !info (refresh dashboard)."""
    await update_dashboard(ctx.channel)

@bot.command()
async def bulkadd(ctx: commands.Context, *, names: str):
    """
    Bulk add dinos. Paste new lines or comma-separated.
    Example:
      !bulkadd
      Rex
      Giga
      Rock Drake
    """
    data = load_data()
    raw = [x.strip() for x in names.replace("\n", ",").split(",")]
    items = [normalize_name(x) for x in raw if x.strip()]

    if not items:
        return await ctx.send("Paste dino names separated by **new lines** or **commas**.")

    added = 0
    for d in items:
        if d not in data:
            data[d] = {s: False for s in STATS}
            added += 1

    save_data(data)
    await ctx.send(f"✅ Added **{added}** new dinos. (Ignored duplicates: {len(items) - added})")
    await update_dashboard(ctx.channel)

@bot.command()
async def add(ctx: commands.Context, *, args: str):
    """
    Mark ONE stat merged for ONE dino.
    Usage:
      !add Rex hp
      !add "Rock Drake" wt
    """
    parts = args.strip().split()
    if len(parts) < 2:
        return await ctx.send("Usage: `!add <dino name> <stat>` (example: `!add Rex hp`)")

    stat_raw = parts[-1]
    name_raw = " ".join(parts[:-1])

    stat = normalize_stat(stat_raw)
    if not stat:
        return await ctx.send("Invalid stat. Use: `hp stam oxy food wt dmg` (or full names).")

    dino_key = normalize_name(name_raw)
    data = load_data()

    if data.get(dino_key) == "complete":
        return await ctx.send(f"✅ **{pretty_name(dino_key)}** is already **FULLY MERGED**.")

    init_dino_if_needed(data, dino_key)
    data[dino_key][stat] = True

    done = mark_complete_if_done(data, dino_key)
    save_data(data)

    if done:
        await ctx.send(f"🟢 **{pretty_name(dino_key)}** is now ✅ **FULLY MERGED**")
    else:
        await ctx.send(f"Added **{stat.title()}** to **{pretty_name(dino_key)}**")

    await update_dashboard(ctx.channel)

@bot.command()
async def remove(ctx: commands.Context, *, args: str):
    """
    Remove ONE merged stat from ONE dino.
    Usage:
      !remove Rex hp
      !remove "Rock Drake" wt
    """
    parts = args.strip().split()
    if len(parts) < 2:
        return await ctx.send("Usage: `!remove <dino name> <stat>`")

    stat_raw = parts[-1]
    name_raw = " ".join(parts[:-1])

    stat = normalize_stat(stat_raw)
    if not stat:
        return await ctx.send("Invalid stat. Use: `hp stam oxy food wt dmg` (or full names).")

    dino_key = normalize_name(name_raw)
    data = load_data()

    if dino_key not in data:
        return await ctx.send(f"❌ **{pretty_name(dino_key)}** not found.")

    if data[dino_key] == "complete":
        # reopen completed dino to all true then remove one
        data[dino_key] = {s: True for s in STATS}
        data[dino_key][stat] = False
    else:
        init_dino_if_needed(data, dino_key)
        data[dino_key][stat] = False

    save_data(data)
    await ctx.send(f"❌ Removed **{stat.title()}** from **{pretty_name(dino_key)}**")
    await update_dashboard(ctx.channel)

@bot.command()
async def batch(ctx: commands.Context, *, lines: str):
    """
    Batch update many dinos in one message.
    Format (one per line):
      Dino Name | stats...

    Example:
      !batch
      Rex | hp dmg
      Rock Drake | hp wt
      Theri | stam food oxy
    """
    data = load_data()
    items = [ln.strip() for ln in lines.splitlines() if ln.strip()]
    if not items:
        return await ctx.send("Usage:\n```\n!batch\nRex | hp dmg\nRock Drake | hp wt\n```")

    updated = 0
    completed_now = 0
    bad_lines = 0
    skipped_complete = 0

    for ln in items:
        if "|" not in ln:
            bad_lines += 1
            continue

        left, right = ln.split("|", 1)
        dino_key = normalize_name(left)
        if not dino_key:
            bad_lines += 1
            continue

        if data.get(dino_key) == "complete":
            skipped_complete += 1
            continue

        init_dino_if_needed(data, dino_key)

        tokens = [t.strip() for t in right.replace(",", " ").split() if t.strip()]
        valid_stats: List[str] = []
        for t in tokens:
            s = normalize_stat(t)
            if s:
                valid_stats.append(s)

        valid_stats = sorted(set(valid_stats))
        if not valid_stats:
            bad_lines += 1
            continue

        for s in valid_stats:
            data[dino_key][s] = True

        updated += 1
        if mark_complete_if_done(data, dino_key):
            completed_now += 1

    save_data(data)

    msg = f"✅ Batch updated **{updated}** dinos."
    if completed_now:
        msg += f" Newly FULLY MERGED: **{completed_now}**."
    if skipped_complete:
        msg += f" Skipped already-complete: **{skipped_complete}**."
    if bad_lines:
        msg += f" Ignored bad lines: **{bad_lines}**."
    await ctx.send(msg)
    await update_dashboard(ctx.channel)

@bot.command()
async def overview(ctx: commands.Context, *, dino_name: str):
    """
    Show progress for one specific dino (with fuzzy matching if not exact).
    Usage:
      !overview Rex
      !overview "Rock Drake"
    """
    key = normalize_name(dino_name)
    data = load_data()

    if key not in data:
        # fuzzy "contains" matches
        matches = [k for k in data.keys() if key in k]
        if not matches:
            return await ctx.send(f"❌ No dino found matching **{dino_name}**.")
        matches = matches[:10]
        e = discord.Embed(
            title="🔎 Dino Search Results",
            description="No exact match. Close matches:",
            color=0xf1c40f
        )
        e.add_field(name="Matches", value="\n".join(f"• {pretty_name(m)}" for m in matches), inline=False)
        e.set_footer(text='Try: !overview "Exact Name"')
        return await ctx.send(embed=e)

    entry = data[key]

    if entry == "complete":
        e = discord.Embed(
            title=f"✅ {pretty_name(key)}",
            description="**FULLY MERGED**",
            color=0x2ecc71
        )
        e.add_field(
            name="Stats",
            value="• Health\n• Stamina\n• Oxygen\n• Food\n• Weight\n• Melee",
            inline=False
        )
        return await ctx.send(embed=e)

    merged = [s for s in STATS if entry.get(s)]
    missing = [s for s in STATS if not entry.get(s)]
    pct = int((len(merged) / 6) * 100)

    e = discord.Embed(
        title=f"🦖 {pretty_name(key)} — {pct}%",
        description=f"**Merged:** {len(merged)}/6",
        color=0x3498db
    )
    e.add_field(name="✅ Merged", value="\n".join(f"• {s.title()}" for s in merged) if merged else "None yet", inline=True)
    e.add_field(name="❌ Missing", value="\n".join(f"• {s.title()}" for s in missing) if missing else "None", inline=True)
    e.set_footer(text="Use !add / !remove to update. Use !dashboard to refresh the main embed.")
    await ctx.send(embed=e)

# ---------------- RUN ----------------

token = os.getenv("DISCORD_TOKEN")
if not token:
    raise SystemExit("Missing DISCORD_TOKEN env var. Set it, then run again.")
bot.run(token)
