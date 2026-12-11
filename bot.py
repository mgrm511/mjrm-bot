import os
import discord
from discord.ext import commands
from discord.ui import Button, View
from discord import app_commands
import random
import asyncio
import json
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=["!", "/"], intents=intents, help_command=None)

# ==================== بيانات ====================
DATA_FILE = "data.json"
message_cooldowns = {}
mafia_lobbies = {}  # channel_id: {players: [], host: , started: False}

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_user(user_id):
    data = load_data()
    uid = str(user_id)
    if uid not in data:
        data[uid] = {"points": 0, "level": 1, "wins": 0, "games": 0, "name": ""}
        save_data(data)
    return data[uid]

def add_points(user, amount):
    data = load_data()
    uid = str(user.id)
    ud = get_user(user.id)
    old = ud["level"]
    ud["points"] += amount
    ud["games"] += 1
    ud["name"] = user.display_name
    ud["level"] = (ud["points"] // 100) + 1
    data[uid] = ud
    save_data(data)
    return ud["level"] > old, ud

def get_rank(p):
    if p >= 1500: return "👑 أسطورة"
    if p >= 800: return "🔥 محترف"
    if p >= 400: return "⚡ نشيط"
    if p >= 150: return "🎯 مبتدئ"
    return "🌱 جديد"

# ==================== القوائم ====================
class MainMenu(View):
    def __init__(self):
        super().__init__(timeout=300)

    @discord.ui.button(label="ألعاب فردية", style=discord.ButtonStyle.primary, emoji="🎮", row=0)
    async def solo(self, i: discord.Interaction, b: Button):
        await i.response.defer()
        await i.edit_original_response(embed=discord.Embed(title="🎮 ألعاب فردية", description="اختر لعبة", color=discord.Color.blue()), view=SoloMenu())

    @discord.ui.button(label="ألعاب جماعية", style=discord.ButtonStyle.success, emoji="👥", row=0)
    async def group(self, i: discord.Interaction, b: Button):
        await i.response.defer()
        await i.edit_original_response(embed=discord.Embed(title="👥 ألعاب جماعية", description="اختر لعبة", color=discord.Color.green()), view=GroupMenu())

    @discord.ui.button(label="اللفلات", style=discord.ButtonStyle.secondary, emoji="🏆", row=1)
    async def lvls(self, i: discord.Interaction, b: Button):
        data = load_data()
        top = sorted(data.items(), key=lambda x: x[1]["points"], reverse=True)[:10]
        desc = "\n".join([f"{['🥇','🥈','🥉'][n] if n<3 else f'{n+1}.'} **{info.get('name','?')}** • Lv.{info['level']}" for n, (uid, info) in enumerate(top)])
        await i.response.edit_message(embed=discord.Embed(title="🏆 اللفلات", description=desc or "فارغ", color=discord.Color.gold()), view=self)

    @discord.ui.button(label="ملفي", style=discord.ButtonStyle.secondary, emoji="📁", row=1)
    async def me(self, i: discord.Interaction, b: Button):
        d = get_user(i.user.id)
        e = discord.Embed(title=i.user.display_name, color=discord.Color.dark_gold())
        e.set_thumbnail(url=i.user.display_avatar.url)
        e.add_field(name="المستوى", value=d["level"])
        e.add_field(name="النقاط", value=d["points"])
        e.add_field(name="الرتبة", value=get_rank(d["points"]))
        await i.response.edit_message(embed=e, view=self)

class SoloMenu(View):
    def __init__(self):
        super().__init__(timeout=120)
    @discord.ui.button(label="حجرة ورقة مقص", emoji="🪨")
    async def rps(self, i, b):
        await i.response.defer()
        await i.edit_original_response(embed=discord.Embed(title="حجرة ورقة مقص", description="اختر"), view=RPSView(i.user))
    @discord.ui.button(label="رجوع", style=discord.ButtonStyle.danger, emoji="↩️", row=1)
    async def back(self, i, b):
        await i.response.edit_message(embed=discord.Embed(title="🎮 mjrm", description="اختر"), view=MainMenu())

class GroupMenu(View):
    def __init__(self):
        super().__init__(timeout=120)
    @discord.ui.button(label="مافيا", style=discord.ButtonStyle.danger, emoji="🕵️")
    async def mafia(self, i, b):
        await i.response.send_message("اكتب `!مافيا` لفتح لوبي المافيا", ephemeral=True)
    @discord.ui.button(label="رجوع", style=discord.ButtonStyle.danger, emoji="↩️", row=1)
    async def back(self, i, b):
        await i.response.edit_message(embed=discord.Embed(title="🎮 mjrm", description="اختر"), view=MainMenu())

class RPSView(View):
    def __init__(self, author):
        super().__init__(timeout=40)
        self.author = author
    async def interaction_check(self, i):
        return i.user == self.author
    @discord.ui.button(label="حجرة", emoji="🪨")
    async def r(self, i, b): await self.end(i, "حجرة")
    @discord.ui.button(label="ورقة", emoji="📄")
    async def p(self, i, b): await self.end(i, "ورقة")
    @discord.ui.button(label="مقص", emoji="✂️")
    async def s(self, i, b): await self.end(i, "مقص")
    async def end(self, i, c):
        bc = random.choice(["حجرة","ورقة","مقص"])
        win = (c=="حجرة" and bc=="مقص") or (c=="ورقة" and bc=="حجرة") or (c=="مقص" and bc=="ورقة")
        res = "فزت" if win else ("تعادل" if c==bc else "خسرت")
        pts = 20 if win else 8
        add_points(i.user, pts)
        e = discord.Embed(title=res, color=discord.Color.green() if win else discord.Color.red())
        e.add_field(name="أنت", value=c)
        e.add_field(name="البوت", value=bc)
        e.add_field(name="نقاط", value=f"+{pts}")
        await i.response.edit_message(embed=e, view=None)

# ==================== مافيا ====================
class MafiaLobby(View):
    def __init__(self, host, channel):
        super().__init__(timeout=300)
        self.host = host
        self.channel = channel
        self.players = [host]
        mafia_lobbies[channel.id] = self

    @discord.ui.button(label="انضم", style=discord.ButtonStyle.success, emoji="➕")
    async def join(self, i: discord.Interaction, b: Button):
        if i.user in self.players:
            await i.response.send_message("أنت منضم أصلاً", ephemeral=True)
            return
        if len(self.players) >= 12:
            await i.response.send_message("اللعبة ممتلئة", ephemeral=True)
            return
        self.players.append(i.user)
        await i.response.send_message(f"انضممت! العدد الآن: {len(self.players)}", ephemeral=True)
        await self.update()

    @discord.ui.button(label="ابدأ", style=discord.ButtonStyle.primary, emoji="▶️")
    async def start(self, i: discord.Interaction, b: Button):
        if i.user != self.host:
            await i.response.send_message("فقط المضيف يقدر يبدأ", ephemeral=True)
            return
        if len(self.players) < 4:
            await i.response.send_message("تحتاج 4 لاعبين على الأقل", ephemeral=True)
            return
        await i.response.send_message("اللعبة بدأت! تحقق من الرسائل الخاصة", ephemeral=True)
        await self.begin_game()

    async def update(self):
        names = "\n".join([f"• {p.display_name}" for p in self.players])
        e = discord.Embed(title="🕵️ لوبي المافيا", description=f"**اللاعبون ({len(self.players)}/12):**\n{names}\n\nالمضيف: {self.host.mention}", color=discord.Color.dark_red())
        try:
            await self.message.edit(embed=e, view=self)
        except:
            pass

    async def begin_game(self):
        roles = self.assign_roles()
        for p, role in roles.items():
            try:
                await p.send(f"دورك في المافيا: **{role}**")
            except:
                await self.channel.send(f"{p.mention} ما قدرت أرسل لك الخاص، افتح الخاص")
        await self.channel.send("🌙 **الليل حلّ**\nالمافيا اختاروا هدفكم في الخاص")
        # نسخة مبسطة احترافية - يمكن توسيعها
        await asyncio.sleep(30)
        await self.channel.send("☀️ **النهار**\nصوتوا على من تريدون إعدامه")
        del mafia_lobbies[self.channel.id]

    def assign_roles(self):
        players = self.players.copy()
        random.shuffle(players)
        n = len(players)
        mafia_count = max(1, n // 4)
        roles = {}
        for i, p in enumerate(players):
            if i < mafia_count:
                roles[p] = "مافيا"
            elif i == mafia_count:
                roles[p] = "طبيب"
            elif i == mafia_count + 1:
                roles[p] = "محقق"
            else:
                roles[p] = "مواطن"
        return roles

# ==================== أحداث ====================
@bot.event
async def on_ready():
    print(f"✅ {bot.user}")
    await bot.change_presence(activity=discord.Game(name="/start"))
    try: await bot.tree.sync()
    except: pass

@bot.event
async def on_message(m):
    if m.author.bot or not m.guild: return
    uid = m.author.id
    now = datetime.now().timestamp()
    if uid not in message_cooldowns or now - message_cooldowns[uid] > 40:
        message_cooldowns[uid] = now
        leveled, d = add_points(m.author, random.randint(5, 12))
        if leveled:
            await m.channel.send(f"🎉 {m.author.mention} مستوى **{d['level']}**!")
    await bot.process_commands(m)

# ==================== أوامر ====================
@bot.tree.command(name="start", description="Open main menu")
async def slash_start(i: discord.Interaction):
    e = discord.Embed(title="🎮 mjrm bot", description="اختر قسم", color=discord.Color.blue())
    await i.response.send_message(embed=e, view=MainMenu())

@bot.command(name="العاب", aliases=["start", "قائمة"])
async def menu(ctx):
    e = discord.Embed(title="🎮 mjrm bot", description="اختر قسم", color=discord.Color.blue())
    await ctx.send(embed=e, view=MainMenu())

@bot.command(name="مافيا")
async def mafia(ctx):
    if ctx.channel.id in mafia_lobbies:
        await ctx.send("فيه لوبي مفتوح أصلاً في هذا الشات")
        return
    view = MafiaLobby(ctx.author, ctx.channel)
    e = discord.Embed(title="🕵️ لوبي المافيا", description=f"المضيف: {ctx.author.mention}\nاضغط انضم", color=discord.Color.dark_red())
    msg = await ctx.send(embed=e, view=view)
    view.message = msg

@bot.command(name="ايقاف", aliases=["stop", "اوقف"])
async def stop_games(ctx):
    if ctx.channel.id in mafia_lobbies:
        del mafia_lobbies[ctx.channel.id]
        await ctx.send("تم إيقاف لوبي المافيا")
    else:
        await ctx.send("ما فيه لعبة شغالة حالياً في هذا الشات")
async def helpc(ctx):
    e = discord.Embed(title="المساعدة", color=discord.Color.blue())
    e.add_field(name="القائمة", value="`/start` أو `!العاب`")
    e.add_field(name="مافيا", value="`!مافيا`")
    await ctx.send(embed=e)

if __name__ == "__main__":
    bot.run(TOKEN)
