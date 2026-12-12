import os
import discord
from discord.ext import commands
from discord.ui import Button, View
from discord import app_commands
import random
import asyncio
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=["!", "/"], intents=intents, help_command=None)

DATA_FILE = "data.json"
message_cooldowns = {}
mafia_games = {}

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_user(uid):
    data = load_data()
    uid = str(uid)
    if uid not in data:
        data[uid] = {"points": 0, "coins": 100, "level": 1, "wins": 0, "daily": None, "name": ""}
        save_data(data)
    return data[uid]

def add_points(user, amount, coins=0):
    data = load_data()
    uid = str(user.id)
    u = get_user(user.id)
    old = u["level"]
    u["points"] += amount
    u["coins"] += coins
    u["name"] = user.display_name
    u["level"] = (u["points"] // 100) + 1
    data[uid] = u
    save_data(data)
    return u["level"] > old, u

def get_rank(p):
    if p >= 2500: return "👑 أسطورة mjrm"
    if p >= 1200: return "🔥 محترف"
    if p >= 600: return "⚡ نشيط"
    if p >= 250: return "🎯 مبتدئ"
    return "🌱 جديد"

# ==================== القوائم ====================
class MainMenu(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="ألعاب", style=discord.ButtonStyle.primary, emoji="🎮", row=0)
    async def games(self, i: discord.Interaction, b):
        await i.response.defer()
        e = discord.Embed(title="🎮 الألعاب", description="اختر نوع اللعبة", color=0x3498db)
        await i.edit_original_response(embed=e, view=GamesMenu())

    @discord.ui.button(label="الاقتصاد", style=discord.ButtonStyle.success, emoji="💰", row=0)
    async def eco(self, i: discord.Interaction, b):
        await i.response.defer()
        d = get_user(i.user.id)
        e = discord.Embed(title="💰 اقتصادك", color=0xf1c40f)
        e.add_field(name="العملات", value=f"**{d['coins']}** 🪙", inline=True)
        e.add_field(name="النقاط", value=f"**{d['points']}**", inline=True)
        e.add_field(name="المستوى", value=f"**{d['level']}**", inline=True)
        e.set_footer(text="!يومية للمكافأة اليومية")
        await i.edit_original_response(embed=e, view=self)

    @discord.ui.button(label="اللفلات", style=discord.ButtonStyle.secondary, emoji="🏆", row=1)
    async def levels(self, i: discord.Interaction, b):
        await i.response.defer()
        data = load_data()
        top = sorted(data.items(), key=lambda x: x[1]["points"], reverse=True)[:10]
        desc = ""
        for idx, (uid, info) in enumerate(top):
            medal = ["🥇","🥈","🥉"][idx] if idx < 3 else f"{idx+1}."
            desc += f"{medal} **{info.get('name','?')}** • Lv.{info['level']}\n"
        e = discord.Embed(title="🏆 المتصدرين", description=desc or "فارغ", color=0xf1c40f)
        await i.edit_original_response(embed=e, view=self)

    @discord.ui.button(label="ملفي", style=discord.ButtonStyle.secondary, emoji="📁", row=1)
    async def profile(self, i: discord.Interaction, b):
        await i.response.defer()
        d = get_user(i.user.id)
        e = discord.Embed(title=i.user.display_name, color=0xe67e22)
        e.set_thumbnail(url=i.user.display_avatar.url)
        e.add_field(name="المستوى", value=d["level"])
        e.add_field(name="النقاط", value=d["points"])
        e.add_field(name="العملات", value=f"{d['coins']} 🪙")
        e.add_field(name="الرتبة", value=get_rank(d["points"]))
        await i.edit_original_response(embed=e, view=self)

class GamesMenu(View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="حجرة", emoji="🪨")
    async def rps(self, i, b):
        await i.response.defer()
        await i.edit_original_response(embed=discord.Embed(title="حجرة ورقة مقص", description="اختر"), view=RPSView(i.user))

    @discord.ui.button(label="نرد", emoji="🎲")
    async def dice(self, i, b):
        await i.response.defer()
        roll = random.randint(1, 6)
        pts = roll * 5
        add_points(i.user, pts, coins=roll)
        e = discord.Embed(title=f"🎲 النرد: {roll}", description=f"+{pts} نقطة و +{roll} عملة", color=0x9b59b6)
        await i.edit_original_response(embed=e, view=self)

    @discord.ui.button(label="مافيا", emoji="🕵️", style=discord.ButtonStyle.danger)
    async def mafia(self, i, b):
        await i.response.send_message("اكتب `!مافيا` لفتح اللوبي", ephemeral=True)

    @discord.ui.button(label="رجوع", emoji="↩️", style=discord.ButtonStyle.secondary, row=1)
    async def back(self, i, b):
        await i.response.defer()
        await i.edit_original_response(embed=discord.Embed(title="🎮 mjrm bot", description="اختر"), view=MainMenu())

class RPSView(View):
    def __init__(self, author):
        super().__init__(timeout=45)
        self.author = author
    async def interaction_check(self, i):
        return i.user.id == self.author.id
    @discord.ui.button(label="حجرة", emoji="🪨")
    async def r(self, i, b): await self.play(i, "حجرة")
    @discord.ui.button(label="ورقة", emoji="📄")
    async def p(self, i, b): await self.play(i, "ورقة")
    @discord.ui.button(label="مقص", emoji="✂️")
    async def s(self, i, b): await self.play(i, "مقص")
    async def play(self, i, c):
        bc = random.choice(["حجرة","ورقة","مقص"])
        win = (c=="حجرة" and bc=="مقص") or (c=="ورقة" and bc=="حجرة") or (c=="مقص" and bc=="ورقة")
        res = "فزت!" if win else ("تعادل" if c==bc else "خسرت")
        pts = 30 if win else 12
        coins = 15 if win else 5
        add_points(i.user, pts, coins)
        e = discord.Embed(title=res, color=0x2ecc71 if win else 0xe74c3c)
        e.add_field(name="أنت", value=c)
        e.add_field(name="البوت", value=bc)
        e.add_field(name="الجائزة", value=f"+{pts} نقطة | +{coins} 🪙")
        await i.response.edit_message(embed=e, view=None)

# ==================== أحداث ====================
@bot.event
async def on_ready():
    print(f"✅ {bot.user} جاهز")
    await bot.change_presence(activity=discord.Game(name="/start • mjrm"))
    try:
        await bot.tree.sync()
    except:
        pass

@bot.event
async def on_member_join(member):
    ch = discord.utils.get(member.guild.text_channels, name="عام") or member.guild.system_channel
    if ch:
        e = discord.Embed(title=f"أهلاً {member.display_name}", description="اكتب `/start` وابدأ اللعب وكسب العملات واللفلات", color=0x2ecc71)
        e.set_thumbnail(url=member.display_avatar.url)
        await ch.send(embed=e)

@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    uid = message.author.id
    now = datetime.now().timestamp()
    if uid not in message_cooldowns or now - message_cooldowns[uid] > 30:
        message_cooldowns[uid] = now
        leveled, d = add_points(message.author, random.randint(5, 12), coins=random.randint(1, 4))
        if leveled:
            await message.channel.send(f"🎉 {message.author.mention} مستوى **{d['level']}** — {get_rank(d['points'])}")
    await bot.process_commands(message)

# ==================== أوامر ====================
@bot.tree.command(name="start", description="القائمة الرئيسية")
async def start(i: discord.Interaction):
    e = discord.Embed(title="🎮 mjrm bot", description="بوت ألعاب واقتصاد مميز", color=0x3498db)
    await i.response.send_message(embed=e, view=MainMenu())

@bot.command(name="العاب", aliases=["start", "قائمة"])
async def menu(ctx):
    e = discord.Embed(title="🎮 mjrm bot", description="بوت ألعاب واقتصاد مميز", color=0x3498db)
    await ctx.send(embed=e, view=MainMenu())

@bot.command(name="يومية", aliases=["daily"])
async def daily(ctx):
    u = get_user(ctx.author.id)
    now = datetime.now()
    if u["daily"]:
        last = datetime.fromisoformat(u["daily"])
        if now - last < timedelta(hours=20):
            await ctx.send("استلمت اليومية قبل. تعال بعدين")
            return
    reward = random.randint(50, 150)
    data = load_data()
    data[str(ctx.author.id)]["coins"] += reward
    data[str(ctx.author.id)]["daily"] = now.isoformat()
    save_data(data)
    await ctx.send(f"🎁 استلمت **{reward}** عملة!")

@bot.command(name="مافيا")
async def mafia(ctx):
    if ctx.channel.id in mafia_games:
        await ctx.send("فيه لوبي مفتوح")
        return
    # لوبي مبسط
    await ctx.send("لوبي المافيا: اكتب `انضم` في الشات خلال دقيقة (قيد التطوير السريع)")

@bot.command(name="ادخل", aliases=["join"])
async def join(ctx):
    if not ctx.author.voice or not ctx.author.voice.channel:
        await ctx.send("ادخل قناة صوتية أولاً ثم اكتب الأمر")
        return
    channel = ctx.author.voice.channel
    try:
        if ctx.voice_client:
            await ctx.voice_client.move_to(channel)
        else:
            await channel.connect(timeout=10, reconnect=True)
        await ctx.send(f"✅ دخلت {channel.name}")
    except Exception as e:
        await ctx.send(f"ما قدرت أدخل: {str(e)[:100]}")

@bot.command(name="اطلع", aliases=["leave", "خروج"])
async def leave(ctx):
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        await ctx.send("طلعت")
    else:
        await ctx.send("مو في مايك")

@bot.command(name="مسح", aliases=["clear", "purge"])
@commands.has_permissions(manage_messages=True)
async def clear(ctx, amount: int = 5):
    await ctx.channel.purge(limit=amount + 1)
    await ctx.send(f"مسحت {amount} رسالة", delete_after=3)

@bot.command(name="ايقاف", aliases=["stop"])
async def stop(ctx):
    if ctx.channel.id in mafia_games:
        del mafia_games[ctx.channel.id]
    await ctx.send("تم الإيقاف")

@bot.command(name="مساعدة", aliases=["help"])
async def helpc(ctx):
    e = discord.Embed(title="أوامر mjrm", color=0x3498db)
    e.add_field(name="القائمة", value="`/start` `!العاب`", inline=False)
    e.add_field(name="اقتصاد", value="`!يومية`", inline=False)
    e.add_field(name="مايك", value="`!ادخل` `!اطلع`", inline=False)
    e.add_field(name="إدارة", value="`!مسح`", inline=False)
    await ctx.send(embed=e)

if __name__ == "__main__":
    bot.run(TOKEN)
