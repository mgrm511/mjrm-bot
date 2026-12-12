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
        data[uid] = {"points": 0, "level": 1, "wins": 0, "name": ""}
        save_data(data)
    return data[uid]

def add_points(user, amount):
    data = load_data()
    uid = str(user.id)
    u = get_user(user.id)
    old = u["level"]
    u["points"] += amount
    u["name"] = user.display_name
    u["level"] = (u["points"] // 80) + 1
    data[uid] = u
    save_data(data)
    return u["level"] > old, u

def get_rank(p):
    ranks = [(2000, "👑 أسطورة"), (1000, "🔥 محترف"), (500, "⚡ نشيط"), (200, "🎯 مبتدئ"), (0, "🌱 جديد")]
    for pts, r in ranks:
        if p >= pts:
            return r
    return "🌱 جديد"

# ==================== القوائم ====================
class MainMenu(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="ألعاب فردية", style=discord.ButtonStyle.primary, emoji="🎮", row=0)
    async def solo(self, i: discord.Interaction, b):
        await i.response.defer()
        e = discord.Embed(title="🎮 ألعاب فردية", description="اختر لعبة وابدأ فوراً", color=0x3498db)
        await i.edit_original_response(embed=e, view=SoloMenu())

    @discord.ui.button(label="ألعاب جماعية", style=discord.ButtonStyle.success, emoji="👥", row=0)
    async def group(self, i: discord.Interaction, b):
        await i.response.defer()
        e = discord.Embed(title="👥 ألعاب جماعية", description="ألعاب تحتاج أكثر من لاعب", color=0x2ecc71)
        await i.edit_original_response(embed=e, view=GroupMenu())

    @discord.ui.button(label="اللفلات والمتصدرين", style=discord.ButtonStyle.secondary, emoji="🏆", row=1)
    async def levels(self, i: discord.Interaction, b):
        await i.response.defer()
        data = load_data()
        top = sorted(data.items(), key=lambda x: x[1]["points"], reverse=True)[:12]
        desc = ""
        medals = ["🥇", "🥈", "🥉"]
        for idx, (uid, info) in enumerate(top):
            m = medals[idx] if idx < 3 else f"`{idx+1}.`"
            desc += f"{m} **{info.get('name','مجهول')}** • Lv.{info['level']} ({info['points']} نقطة)\n"
        e = discord.Embed(title="🏆 قائمة اللفلات", description=desc or "لا يوجد بيانات بعد", color=0xf1c40f)
        await i.edit_original_response(embed=e, view=self)

    @discord.ui.button(label="ملفي", style=discord.ButtonStyle.secondary, emoji="📁", row=1)
    async def profile(self, i: discord.Interaction, b):
        await i.response.defer()
        d = get_user(i.user.id)
        e = discord.Embed(title=f"ملف {i.user.display_name}", color=0xe67e22)
        e.set_thumbnail(url=i.user.display_avatar.url)
        e.add_field(name="المستوى", value=f"**{d['level']}**", inline=True)
        e.add_field(name="النقاط", value=f"**{d['points']}**", inline=True)
        e.add_field(name="الرتبة", value=get_rank(d["points"]), inline=False)
        await i.edit_original_response(embed=e, view=self)

class SoloMenu(View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="حجرة ورقة مقص", emoji="🪨", style=discord.ButtonStyle.secondary)
    async def rps(self, i, b):
        await i.response.defer()
        await i.edit_original_response(embed=discord.Embed(title="حجرة ورقة مقص", description="اختر خيارك", color=0x9b59b6), view=RPSView(i.user))

    @discord.ui.button(label="تخمين الرقم", emoji="🎯", style=discord.ButtonStyle.primary)
    async def guess(self, i, b):
        await i.response.send_message("اكتب رقم من 1 إلى 50 في الشات", ephemeral=True)

    @discord.ui.button(label="رجوع", emoji="↩️", style=discord.ButtonStyle.danger, row=1)
    async def back(self, i, b):
        await i.response.defer()
        await i.edit_original_response(embed=discord.Embed(title="🎮 mjrm bot", description="اختر القسم", color=0x3498db), view=MainMenu())

class GroupMenu(View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="مافيا", emoji="🕵️", style=discord.ButtonStyle.danger)
    async def mafia(self, i, b):
        await i.response.send_message("اكتب `!مافيا` لفتح لوبي جديد", ephemeral=True)

    @discord.ui.button(label="رجوع", emoji="↩️", style=discord.ButtonStyle.danger, row=1)
    async def back(self, i, b):
        await i.response.defer()
        await i.edit_original_response(embed=discord.Embed(title="🎮 mjrm bot", description="اختر القسم", color=0x3498db), view=MainMenu())

class RPSView(View):
    def __init__(self, author):
        super().__init__(timeout=60)
        self.author = author

    async def interaction_check(self, i):
        return i.user.id == self.author.id

    @discord.ui.button(label="حجرة", emoji="🪨")
    async def rock(self, i, b): await self.play(i, "حجرة")
    @discord.ui.button(label="ورقة", emoji="📄")
    async def paper(self, i, b): await self.play(i, "ورقة")
    @discord.ui.button(label="مقص", emoji="✂️")
    async def scissor(self, i, b): await self.play(i, "مقص")

    async def play(self, i, choice):
        botc = random.choice(["حجرة", "ورقة", "مقص"])
        win = (choice == "حجرة" and botc == "مقص") or (choice == "ورقة" and botc == "حجرة") or (choice == "مقص" and botc == "ورقة")
        result = "🎉 فزت!" if win else ("🤝 تعادل" if choice == botc else "😢 خسرت")
        pts = 25 if win else 10
        add_points(i.user, pts)
        e = discord.Embed(title=result, color=0x2ecc71 if win else 0xe74c3c)
        e.add_field(name="أنت", value=choice, inline=True)
        e.add_field(name="البوت", value=botc, inline=True)
        e.add_field(name="النقاط", value=f"+{pts}", inline=False)
        await i.response.edit_message(embed=e, view=None)

# ==================== مافيا احترافية ====================
class MafiaLobby(View):
    def __init__(self, host, channel):
        super().__init__(timeout=600)
        self.host = host
        self.channel = channel
        self.players = [host]
        self.started = False
        mafia_games[channel.id] = self

    @discord.ui.button(label="انضم للعبة", style=discord.ButtonStyle.success, emoji="➕")
    async def join(self, i: discord.Interaction, b):
        if self.started:
            await i.response.send_message("اللعبة بدأت أصلاً", ephemeral=True)
            return
        if i.user in self.players:
            await i.response.send_message("أنت منضم", ephemeral=True)
            return
        if len(self.players) >= 15:
            await i.response.send_message("العدد مكتمل", ephemeral=True)
            return
        self.players.append(i.user)
        await i.response.send_message(f"تم الانضمام ({len(self.players)} لاعب)", ephemeral=True)
        await self.refresh()

    @discord.ui.button(label="ابدأ اللعبة", style=discord.ButtonStyle.primary, emoji="▶️")
    async def start(self, i: discord.Interaction, b):
        if i.user != self.host:
            await i.response.send_message("فقط المضيف يبدأ", ephemeral=True)
            return
        if len(self.players) < 5:
            await i.response.send_message("تحتاج 5 لاعبين على الأقل", ephemeral=True)
            return
        self.started = True
        await i.response.send_message("اللعبة بدأت! تحقق من الخاص", ephemeral=True)
        await self.run_game()

    @discord.ui.button(label="إلغاء", style=discord.ButtonStyle.danger, emoji="✖️")
    async def cancel(self, i: discord.Interaction, b):
        if i.user != self.host:
            await i.response.send_message("فقط المضيف يلغي", ephemeral=True)
            return
        del mafia_games[self.channel.id]
        await i.response.edit_message(content="تم إلغاء اللوبي", embed=None, view=None)

    async def refresh(self):
        names = "\n".join(f"• {p.display_name}" for p in self.players)
        e = discord.Embed(title="🕵️ لوبي المافيا", description=f"**اللاعبون ({len(self.players)}):**\n{names}\n\nالمضيف: {self.host.mention}", color=0x8e44ad)
        e.set_footer(text="اضغط انضم ثم ابدأ عندما يكتمل العدد")
        try:
            await self.msg.edit(embed=e, view=self)
        except:
            pass

    async def run_game(self):
        roles = {}
        pl = self.players[:]
        random.shuffle(pl)
        mafia_n = max(1, len(pl)//5)
        for idx, p in enumerate(pl):
            if idx < mafia_n:
                roles[p] = "🕵️ مافيا"
            elif idx == mafia_n:
                roles[p] = "💊 طبيب"
            elif idx == mafia_n + 1:
                roles[p] = "🔍 محقق"
            else:
                roles[p] = "👤 مواطن"
        for p, r in roles.items():
            try:
                await p.send(f"**دورك:** {r}\nاللعبة في {self.channel.mention}")
            except:
                await self.channel.send(f"{p.mention} افتح الخاص عشان تشوف دورك")
        await self.channel.send("🌙 **الليل**\nالمافيا تناقشوا في الخاص وتختاروا هدف")
        await asyncio.sleep(25)
        await self.channel.send("☀️ **النهار**\nناقشوا وصوتوا على المشتبه به")
        await asyncio.sleep(20)
        await self.channel.send("انتهت الجولة التجريبية. شكراً للعب!")
        if self.channel.id in mafia_games:
            del mafia_games[self.channel.id]

# ==================== أحداث ====================
@bot.event
async def on_member_join(member):
    # رسالة ترحيب في الشات
    channel = discord.utils.get(member.guild.text_channels, name="عام") or member.guild.system_channel or member.guild.text_channels[0]
    if channel:
        embed = discord.Embed(
            title=f"مرحباً {member.display_name}!",
            description=f"أهلاً بك في السيرفر\nاكتب `/start` أو `!العاب` عشان تبدأ تلعب وتكسب نقاط",
            color=discord.Color.green()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="mjrm bot")
        await channel.send(embed=embed)
    
    # رسالة خاصة (اختياري)
    try:
        await member.send(f"مرحباً {member.name}!\nاكتب `!العاب` في السيرفر عشان تشوف الألعاب وتبدأ تكسب لفلات.")
    except:
        pass
    print(f"✅ {bot.user} Online")
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.playing, name="/start | !العاب"))
    try:
        await bot.tree.sync()
    except Exception as e:
        print(e)

@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    uid = message.author.id
    now = datetime.now().timestamp()
    if uid not in message_cooldowns or (now - message_cooldowns[uid]) > 35:
        message_cooldowns[uid] = now
        leveled, data = add_points(message.author, random.randint(6, 14))
        if leveled:
            await message.channel.send(f"🎉 مبروك {message.author.mention}! وصلت للمستوى **{data['level']}** — {get_rank(data['points'])}")
    await bot.process_commands(message)

# ==================== أوامر ====================
@bot.tree.command(name="start", description="فتح قائمة الألعاب الرئيسية")
async def start_slash(interaction: discord.Interaction):
    e = discord.Embed(title="🎮 mjrm bot", description="اختر القسم اللي تبيه", color=0x3498db)
    e.set_footer(text="أزرار تفاعلية • سريعة ومنظمة")
    await interaction.response.send_message(embed=e, view=MainMenu())

@bot.command(name="العاب", aliases=["start", "قائمة", "menu"])
async def menu_cmd(ctx):
    e = discord.Embed(title="🎮 mjrm bot", description="اختر القسم اللي تبيه", color=0x3498db)
    e.set_footer(text="أزرار تفاعلية • سريعة ومنظمة")
    await ctx.send(embed=e, view=MainMenu())

@bot.command(name="مافيا")
async def mafia_cmd(ctx):
    if ctx.channel.id in mafia_games:
        await ctx.send("فيه لوبي مفتوح في هذا الشات أصلاً")
        return
    view = MafiaLobby(ctx.author, ctx.channel)
    e = discord.Embed(title="🕵️ لوبي المافيا", description=f"المضيف: {ctx.author.mention}\nاضغط **انضم** للدخول", color=0x8e44ad)
    msg = await ctx.send(embed=e, view=view)
    view.msg = msg

@bot.command(name="ايقاف", aliases=["stop"])
async def stop_cmd(ctx):
    if ctx.channel.id in mafia_games:
        del mafia_games[ctx.channel.id]
        await ctx.send("✅ تم إيقاف اللعبة")
    else:
        await ctx.send("ما فيه لعبة شغالة هنا")

@bot.command(name="ادخل", aliases=["join", "تعال"])
async def join_voice(ctx):
    if not ctx.author.voice:
        await ctx.send("ادخل قناة صوتية أول")
        return
    channel = ctx.author.voice.channel
    if ctx.voice_client:
        await ctx.voice_client.move_to(channel)
    else:
        await channel.connect()
    await ctx.send(f"دخلت {channel.name}")

@bot.command(name="اطلع", aliases=["leave", "خروج"])
async def leave_voice(ctx):
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        await ctx.send("طلعت من المايك")
    else:
        await ctx.send("أنا مو في مايك")
async def help_cmd(ctx):
    e = discord.Embed(title="المساعدة", color=0x3498db)
    e.add_field(name="القائمة", value="`/start` أو `!العاب`", inline=False)
    e.add_field(name="مافيا", value="`!مافيا` ثم انضم وابدأ", inline=False)
    e.add_field(name="إيقاف", value="`!ايقاف`", inline=False)
    await ctx.send(embed=e)

if __name__ == "__main__":
    bot.run(TOKEN)

