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

bot = commands.Bot(command_prefix=["!", "mjrm ", "mjrm"], intents=intents, help_command=None)

# ==================== نظام النقاط والمستويات ====================
DATA_FILE = "data.json"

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
        data[uid] = {"points": 0, "level": 1, "wins": 0, "games": 0, "daily": None, "name": ""}
        save_data(data)
    return data[uid]

def add_points(user, amount, win=True):
    data = load_data()
    uid = str(user.id)
    user_data = get_user(user.id)
    old_level = user_data["level"]
    user_data["points"] += amount
    user_data["games"] += 1
    if win:
        user_data["wins"] += 1
    user_data["name"] = user.display_name
    # حساب المستوى (كل 150 نقطة مستوى)
    user_data["level"] = (user_data["points"] // 150) + 1
    data[uid] = user_data
    save_data(data)
    return user_data["level"] > old_level, user_data

def get_rank(points):
    if points >= 2000: return "👑 أسطورة المجرم"
    if points >= 1200: return "🔥 مجرم محترف"
    if points >= 600: return "⚡ مجرم نشيط"
    if points >= 300: return "🎯 مجرم مبتدئ"
    return "🌱 مجرم جديد"

# ==================== قوائم الألعاب الحصرية ====================
arabic_words = [
    "ديسكورد", "مجرم", "لعبة", "سعودي", "القصيم", "بريدة", "حاسوب", "برمجة",
    "صداقة", "عائلة", "مملكة", "خليج", "عربية", "تقنية", "ذكاء", "اصطناعي",
    "سيارة", "طائرة", "جوال", "انترنت", "شات", "بوت", "ألعاب", "متعة",
    "احتراف", "تميز", "قيادة", "إبداع", "سرعة", "دقة", "تحدي", "فوز"
]

trivia_questions = [
    {"q": "ما هي عاصمة المملكة العربية السعودية؟", "a": "الرياض", "options": ["الرياض", "جدة", "مكة", "الدمام"]},
    {"q": "كم عدد مناطق المملكة العربية السعودية؟", "a": "13", "options": ["13", "10", "15", "12"]},
    {"q": "ما هو أطول نهر في العالم؟", "a": "النيل", "options": ["النيل", "الأمازون", "الدانوب", "الفرات"]},
    {"q": "من هو مؤسس شركة تسلا؟", "a": "إيلون ماسك", "options": ["إيلون ماسك", "بيل غيتس", "مارك زوكربيرغ", "جيف بيزوس"]},
    {"q": "ما هي أكبر دولة في العالم من حيث المساحة؟", "a": "روسيا", "options": ["روسيا", "كندا", "الصين", "أمريكا"]},
    {"q": "كم عدد لاعبي فريق كرة القدم؟", "a": "11", "options": ["11", "10", "12", "9"]},
    {"q": "ما هو الكوكب الأقرب إلى الشمس؟", "a": "عطارد", "options": ["عطارد", "الزهرة", "الأرض", "المريخ"]},
    {"q": "في أي سنة تأسست المملكة العربية السعودية؟", "a": "1932", "options": ["1932", "1925", "1945", "1950"]},
    {"q": "ما اسم أطول برج في العالم؟", "a": "برج خليفة", "options": ["برج خليفة", "برج المملكة", "برج إيفل", "برج شنغهاي"]},
    {"q": "كم عدد أيام السنة الكبيسة؟", "a": "366", "options": ["365", "366", "364", "367"]},
]

riddles = [
    {"q": "شيء يمشي بلا أرجل ويبكي بلا عيون، فما هو؟", "a": "السحاب"},
    {"q": "ما هو الشيء الذي كلما أخذت منه كبر؟", "a": "الحفرة"},
    {"q": "له أسنان ولا يعض، فما هو؟", "a": "المشط"},
    {"q": "ما هو الشيء الذي يطير بلا أجنحة؟", "a": "الوقت"},
    {"q": "شيء تأكله ولا يأكلك، فما هو؟", "a": "الطعام"},
    {"q": "ما هو الشيء الذي يكتب ولا يقرأ؟", "a": "القلم"},
]

true_false = [
    {"q": "الرياض عاصمة المملكة العربية السعودية", "a": True},
    {"q": "الشمس تدور حول الأرض", "a": False},
    {"q": "يوجد 7 قارات في العالم", "a": True},
    {"q": "الماء يغلي عند 100 درجة مئوية", "a": True},
    {"q": "الأسد من فصيلة الكلاب", "a": False},
    {"q": "المحيط الهادئ أكبر محيط", "a": True},
]

math_problems = [
    {"q": "كم حاصل 15 × 8 ؟", "a": "120"},
    {"q": "ما هو 144 ÷ 12 ؟", "a": "12"},
    {"q": "كم مجموع 67 + 89 ؟", "a": "156"},
    {"q": "ما هو 25 × 4 ؟", "a": "100"},
    {"q": "كم 200 - 87 ؟", "a": "113"},
    {"q": "ما هو الجذر التربيعي لـ 81 ؟", "a": "9"},
]

emoji_guess = [
    {"emojis": "🍎🍌🍇", "a": "فواكه"},
    {"emojis": "🚗✈️🚢", "a": "مواصلات"},
    {"emojis": "☀️🌙⭐", "a": "سماء"},
    {"emojis": "🇸🇦🇪🇬🇦🇪", "a": "دول عربية"},
    {"emojis": "⚽🏀🎾", "a": "رياضة"},
    {"emojis": "💻📱⌚", "a": "تقنية"},
]

# ==================== أزرار حجرة ورقة مقص ====================
class RPSView(View):
    def __init__(self, author, ctx):
        super().__init__(timeout=30)
        self.author = author
        self.ctx = ctx
        self.choices = ["حجرة", "ورقة", "مقص"]

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user != self.author:
            await interaction.response.send_message("هذا الزر مو لك!", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="حجرة", style=discord.ButtonStyle.secondary, emoji="🪨")
    async def rock(self, interaction: discord.Interaction, button: Button):
        await self.play(interaction, "حجرة")

    @discord.ui.button(label="ورقة", style=discord.ButtonStyle.primary, emoji="📄")
    async def paper(self, interaction: discord.Interaction, button: Button):
        await self.play(interaction, "ورقة")

    @discord.ui.button(label="مقص", style=discord.ButtonStyle.success, emoji="✂️")
    async def scissors(self, interaction: discord.Interaction, button: Button):
        await self.play(interaction, "مقص")

    async def play(self, interaction, player_choice):
        bot_choice = random.choice(self.choices)
        result = ""
        points = 0
        win = False
        if player_choice == bot_choice:
            result = "تعادل! 🤝"
            color = discord.Color.gold()
            points = 10
        elif (player_choice == "حجرة" and bot_choice == "مقص") or \
             (player_choice == "ورقة" and bot_choice == "حجرة") or \
             (player_choice == "مقص" and bot_choice == "ورقة"):
            result = "فزت! 🎉"
            color = discord.Color.green()
            points = 30
            win = True
        else:
            result = "خسرت! 😢"
            color = discord.Color.red()
            points = 5

        leveled, data = add_points(self.author, points, win)
        embed = discord.Embed(title="حجرة ورقة مقص", color=color)
        embed.add_field(name="اختيارك", value=player_choice, inline=True)
        embed.add_field(name="اختيار البوت", value=bot_choice, inline=True)
        embed.add_field(name="النتيجة", value=result, inline=False)
        embed.add_field(name="النقاط", value=f"+{points} نقطة", inline=False)
        embed.set_footer(text="mjrm bot")
        await interaction.response.edit_message(embed=embed, view=None)
        if leveled:
            await self.ctx.send(f"🎉 {self.author.mention} ارتقى للمستوى **{data['level']}**! الرتبة: {get_rank(data['points'])}")

# ==================== أزرار أسرع رد ====================
class SpeedView(View):
    def __init__(self, author, ctx):
        super().__init__(timeout=10)
        self.author = author
        self.ctx = ctx
        self.start_time = None
        self.clicked = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.author

    @discord.ui.button(label="اضغط بسرعة!", style=discord.ButtonStyle.danger, emoji="⚡")
    async def click(self, interaction: discord.Interaction, button: Button):
        if self.clicked:
            return
        self.clicked = True
        elapsed = round((datetime.now().timestamp() - self.start_time) * 1000)
        if elapsed < 800:
            points = 50
            msg = f"⚡ سرعة خارقة! {elapsed}ms"
            color = discord.Color.green()
            win = True
        elif elapsed < 1500:
            points = 25
            msg = f"👍 سريع! {elapsed}ms"
            color = discord.Color.gold()
            win = True
        else:
            points = 10
            msg = f"🐢 بطيء شوي {elapsed}ms"
            color = discord.Color.orange()
            win = False
        leveled, data = add_points(self.author, points, win)
        embed = discord.Embed(title="أسرع رد", description=msg, color=color)
        embed.add_field(name="النقاط", value=f"+{points}")
        embed.set_footer(text="mjrm bot")
        await interaction.response.edit_message(embed=embed, view=None)
        if leveled:
            await self.ctx.send(f"🎉 {self.author.mention} مستوى جديد: **{data['level']}**")

# ==================== أوامر البوت ====================
from discord import app_commands

# ... existing code ...

# نظام الـ XP على الرسائل
message_cooldowns = {}

@bot.event
async def on_ready():
    print(f"✅ تم تشغيل البوت: {bot.user}")
    await bot.change_presence(activity=discord.Game(name="mjrm | /start"))
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"Failed to sync: {e}")

@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    
    # XP على الرسائل (كل 60 ثانية)
    user_id = message.author.id
    now = datetime.now().timestamp()
    if user_id not in message_cooldowns or now - message_cooldowns[user_id] > 60:
        message_cooldowns[user_id] = now
        leveled, data = add_points(message.author, random.randint(5, 15), False)
        if leveled:
            embed = discord.Embed(
                title="🎉 مستوى جديد!",
                description=f"{message.author.mention} ارتقى إلى المستوى **{data['level']}**!\nالرتبة: {get_rank(data['points'])}",
                color=discord.Color.gold()
            )
            embed.set_thumbnail(url=message.author.display_avatar.url)
            await message.channel.send(embed=embed)
    
    await bot.process_commands(message)

@bot.command(name="لفلات", aliases=["levels", "ranks"])
async def levels_list(ctx):
    data = load_data()
    sorted_users = sorted(data.items(), key=lambda x: x[1]["points"], reverse=True)[:15]
    embed = discord.Embed(title="🏆 قائمة اللفلات - السيرفر", color=discord.Color.gold())
    desc = ""
    for i, (uid, info) in enumerate(sorted_users, 1):
        medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"`{i}.`"
        desc += f"{medal} **{info.get('name', 'مجهول')}** — مستوى {info['level']} ({info['points']} نقطة)\n"
    embed.description = desc or "لا يوجد بيانات بعد"
    embed.set_footer(text="mjrm bot • نظام اللفلات")
    await ctx.send(embed=embed)
    print(f"✅ تم تشغيل البوت: {bot.user}")
    await bot.change_presence(activity=discord.Game(name="mjrm | /start"))
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"Failed to sync: {e}")

@bot.tree.command(name="start", description="Start the games menu")
async def slash_start(interaction: discord.Interaction):
    embed = discord.Embed(title="🎮 mjrm Games", description="Choose a game or use the buttons", color=discord.Color.blue())
    embed.add_field(name="Quick Games", value="/rps • /guess • /dice • /coin", inline=False)
    embed.add_field(name="More", value="Type `!العاب` for Arabic menu", inline=False)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="gaming", description="Show gaming status and quick start")
async def slash_gaming(interaction: discord.Interaction):
    embed = discord.Embed(title="🎮 Gaming Mode", description="mjrm bot is ready for games!", color=discord.Color.green())
    embed.add_field(name="Commands", value="`/start` • `!مساعدة` • `!العاب`", inline=False)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="help", description="Show help")
async def slash_help(interaction: discord.Interaction):
    embed = discord.Embed(title="mjrm bot Help", color=discord.Color.blue())
    embed.add_field(name="Slash", value="/start /gaming /help", inline=False)
    embed.add_field(name="Arabic", value="!العاب !مساعدة !حجرة !تخمين", inline=False)
    await interaction.response.send_message(embed=embed)
    print(f"✅ تم تشغيل البوت: {bot.user}")
    await bot.change_presence(activity=discord.Game(name="mjrm Exclusive | !مساعدة"))

class GamesMenu(View):
    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(label="حجرة", style=discord.ButtonStyle.secondary, emoji="🪨")
    async def rps_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("اكتب `!حجرة` لبدء اللعبة", ephemeral=True)

    @discord.ui.button(label="تخمين", style=discord.ButtonStyle.primary, emoji="🎯")
    async def guess_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("اكتب `!تخمين` لبدء اللعبة", ephemeral=True)

    @discord.ui.button(label="مافيا", style=discord.ButtonStyle.danger, emoji="🕵️")
    async def mafia_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("اكتب `!مافيا` لبدء لعبة المافيا", ephemeral=True)

    @discord.ui.button(label="مساعدة كاملة", style=discord.ButtonStyle.success, emoji="📋")
    async def full_help(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("اكتب `!مساعدة` لعرض كل الألعاب", ephemeral=True)

@bot.command(name="العاب", aliases=["قائمة", "menu"])
async def games_menu(ctx):
    embed = discord.Embed(
        title="🎮 قائمة ألعاب mjrm",
        description="اضغط على الزر لمعرفة كيف تبدأ اللعبة\nأو اكتب الأمر مباشرة",
        color=discord.Color.blue()
    )
    embed.add_field(name="ألعاب سريعة", value="🪨 حجرة • 🎯 تخمين • 🎲 نرد • 🪙 عملة", inline=False)
    embed.add_field(name="ألعاب حصرية", value="⚡ أسرع • 🔢 رياضيات • 🔥 تحدي • 🕵️ مافيا", inline=False)
    embed.set_footer(text="mjrm bot • اضغط الزر أو اكتب الأمر")
    view = GamesMenu()
    await ctx.send(embed=embed, view=view)

@bot.command(name="مساعدة", aliases=["help", "اوامر"])
async def help_cmd(ctx):
    embed = discord.Embed(title="🎮 أوامر mjrm bot", color=discord.Color.blue())
    embed.add_field(name="قائمة تفاعلية", value="`!العاب` أو `!قائمة`", inline=False)
    embed.add_field(name="ألعاب", value="`!حجرة` `!تخمين` `!نرد` `!عملة` `!شنق` `!سؤال` `!مافيا` `!اسرع` `!رياضيات` `!تحدي`", inline=False)
    embed.add_field(name="نظام", value="`!ملف` `!متصدرين` `!رتبة` `!يومية`", inline=False)
    embed.set_footer(text="اضغط !العاب للقائمة بالأزرار")
    await ctx.send(embed=embed)
async def mafia_game(ctx):
    embed = discord.Embed(
        title="🕵️ لعبة المافيا",
        description="لعبة مافيا جماعية (تحتاج 4 لاعبين على الأقل)\n\n**كيف تلعب:**\n1. اكتب `!مافيا انضم` للانضمام\n2. لما يكتمل العدد اكتب `!مافيا ابدأ`\n\n(النسخة الكاملة قيد التطوير - حالياً نسخة تجريبية)",
        color=discord.Color.dark_red()
    )
    embed.set_footer(text="mjrm bot • لعبة جماعية")
    await ctx.send(embed=embed)
    # ألعاب كلاسيكية
    classic = discord.Embed(
        title="🟦 الألعاب الكلاسيكية",
        description="ألعاب أساسية ممتعة ومنظمة",
        color=discord.Color.blue()
    )
    classic.add_field(name="🟦 حجرة ورقة مقص", value="`!حجرة`", inline=True)
    classic.add_field(name="🟧 تخمين الرقم", value="`!تخمين`", inline=True)
    classic.add_field(name="🟪 النرد", value="`!نرد`", inline=True)
    classic.add_field(name="🟨 العملة", value="`!عملة`", inline=True)
    classic.add_field(name="🟥 لعبة الشنق", value="`!شنق`", inline=True)
    classic.add_field(name="🟩 أسئلة ثقافية", value="`!سؤال`", inline=True)
    classic.add_field(name="🟫 الألغاز", value="`!لغز`", inline=True)
    classic.add_field(name="⬜ صح أو خطأ", value="`!صحخطأ`", inline=True)
    classic.add_field(name="⬛ أكمل الكلمة", value="`!كلمة`", inline=True)
    classic.add_field(name="🩷 الذاكرة", value="`!ذاكرة`", inline=True)
    classic.add_field(name="💙 سباق الكتابة", value="`!سباق`", inline=True)
    classic.set_footer(text="mjrm bot • منظم ومرتب")

    # ألعاب حصرية
    exclusive = discord.Embed(
        title="🔥 الألعاب الحصرية المميزة",
        description="ألعاب جديدة وما صارت قبل • حصرية لبوت mjrm",
        color=discord.Color.gold()
    )
    exclusive.add_field(name="⚡ أسرع رد", value="`!اسرع`\nقياس سرعتك", inline=True)
    exclusive.add_field(name="🔢 تحدي الرياضيات", value="`!رياضيات`\nحساب سريع", inline=True)
    exclusive.add_field(name="😊 خمن الإيموجي", value="`!ايموجي`\nمعنى التسلسل", inline=True)
    exclusive.add_field(name="🔗 سلسلة الكلمات", value="`!سلسلة`\nسلسلة حصرية", inline=True)
    exclusive.add_field(name="🔥 تحدي المجرم", value="`!تحدي`\n3 مراحل صعبة", inline=True)
    exclusive.add_field(name="🎨 تخمين اللون", value="`!لون`\nلعبة ألوان جديدة", inline=True)
    exclusive.set_footer(text="mjrm bot • حصري ومميز")

    # نظام النقاط
    system = discord.Embed(
        title="🏆 نظام النقاط والمستويات",
        description="كل شيء منظم ومرتب مع خلفيات ملونة",
        color=discord.Color.purple()
    )
    system.add_field(name="📁 الملف الشخصي", value="`!ملف`\nنقاطك ومستواك", inline=True)
    system.add_field(name="🏆 المتصدرين", value="`!متصدرين`\nأفضل اللاعبين", inline=True)
    system.add_field(name="🎖️ الرتبة", value="`!رتبة`\nرتبتك الحالية", inline=True)
    system.add_field(name="🎁 اليومية", value="`!يومية`\nمكافأة يومية", inline=True)
    system.add_field(name="🏓 بينج", value="`!بينج`\nسرعة البوت", inline=True)
    system.set_footer(text="mjrm bot • احترافي ومرتب")

    await ctx.send(embed=classic)
    await ctx.send(embed=exclusive)
    await ctx.send(embed=system)

@bot.command(name="ملف", aliases=["profile", "بروفايل"])
async def profile(ctx, member: discord.Member = None):
    member = member or ctx.author
    data = get_user(member.id)
    rank = get_rank(data["points"])
    embed = discord.Embed(title=f"📁 ملف {member.display_name}", color=discord.Color.dark_gold())
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="النقاط", value=f"**{data['points']}** نقطة", inline=True)
    embed.add_field(name="المستوى", value=f"**{data['level']}**", inline=True)
    embed.add_field(name="الرتبة", value=rank, inline=False)
    embed.add_field(name="الألعاب", value=str(data["games"]), inline=True)
    embed.add_field(name="الانتصارات", value=str(data["wins"]), inline=True)
    embed.set_footer(text="mjrm bot • نظام حصري")
    await ctx.send(embed=embed)

@bot.command(name="متصدرين", aliases=["top", "leaderboard", "تصنيف"])
async def leaderboard(ctx):
    data = load_data()
    sorted_users = sorted(data.items(), key=lambda x: x[1]["points"], reverse=True)[:10]
    embed = discord.Embed(title="🏆 قائمة المتصدرين", color=discord.Color.gold())
    desc = ""
    for i, (uid, info) in enumerate(sorted_users, 1):
        medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"**{i}.**"
        desc += f"{medal} {info.get('name', 'مجهول')} — **{info['points']}** نقطة (مستوى {info['level']})\n"
    embed.description = desc or "لا يوجد لاعبين بعد"
    embed.set_footer(text="mjrm bot")
    await ctx.send(embed=embed)

@bot.command(name="رتبة", aliases=["rank"])
async def rank_cmd(ctx):
    data = get_user(ctx.author.id)
    rank = get_rank(data["points"])
    next_level = data["level"] * 150
    progress = data["points"] % 150
    embed = discord.Embed(title="🎖️ رتبتك", color=discord.Color.purple())
    embed.add_field(name="الرتبة", value=rank, inline=False)
    embed.add_field(name="التقدم للمستوى التالي", value=f"{progress}/150 نقطة", inline=False)
    embed.set_footer(text="mjrm bot")
    await ctx.send(embed=embed)

@bot.command(name="يومية", aliases=["daily", "مكافأة"])
async def daily(ctx):
    data = load_data()
    uid = str(ctx.author.id)
    user_data = get_user(ctx.author.id)
    now = datetime.now().isoformat()
    last = user_data.get("daily")
    if last:
        last_dt = datetime.fromisoformat(last)
        if datetime.now() - last_dt < timedelta(hours=20):
            await ctx.send("⏳ استلمت المكافأة اليومية مسبقاً. عد بعد 20 ساعة")
            return
    reward = random.randint(40, 80)
    leveled, updated = add_points(ctx.author, reward, False)
    data = load_data()
    data[uid]["daily"] = now
    save_data(data)
    embed = discord.Embed(title="🎁 المكافأة اليومية", description=f"حصلت على **{reward}** نقطة!", color=discord.Color.green())
    embed.set_footer(text="mjrm bot")
    await ctx.send(embed=embed)
    if leveled:
        await ctx.send(f"🎉 مستوى جديد! أنت الآن مستوى **{updated['level']}**")

# ==================== الألعاب القديمة مع نقاط ====================
@bot.command(name="حجرة", aliases=["rps", "حجر"])
async def rps(ctx):
    view = RPSView(ctx.author, ctx)
    embed = discord.Embed(title="حجرة ورقة مقص", description=f"{ctx.author.mention} اختر خيارك:", color=discord.Color.blurple())
    embed.set_footer(text="mjrm bot")
    await ctx.send(embed=embed, view=view)

@bot.command(name="تخمين", aliases=["guess", "رقم"])
async def guess_number(ctx):
    number = random.randint(1, 100)
    embed = discord.Embed(title="🎯 لعبة تخمين الرقم", description="خمن الرقم بين **1** و **100**", color=discord.Color.orange())
    await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and m.content.isdigit()
    attempts = 0
    while attempts < 7:
        try:
            msg = await bot.wait_for("message", check=check, timeout=60)
            guess = int(msg.content)
            attempts += 1
            if guess == number:
                points = max(50 - attempts * 5, 15)
                leveled, data = add_points(ctx.author, points, True)
                win = discord.Embed(title="🎉 فزت!", description=f"الرقم كان **{number}**\n+{points} نقطة", color=discord.Color.green())
                await ctx.send(embed=win)
                if leveled:
                    await ctx.send(f"🎉 مستوى جديد: **{data['level']}**")
                return
            elif guess < number:
                await ctx.send(f"📈 أعلى من {guess}")
            else:
                await ctx.send(f"📉 أقل من {guess}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت! الرقم كان **{number}**")
            return
    add_points(ctx.author, 5, False)
    await ctx.send(f"انتهت المحاولات! الرقم كان **{number}** (+5 نقاط)")

@bot.command(name="نرد", aliases=["dice"])
async def dice(ctx, عدد: int = 1):
    if not 1 <= عدد <= 10:
        await ctx.send("العدد بين 1 و 10")
        return
    results = [random.randint(1, 6) for _ in range(عدد)]
    total = sum(results)
    points = total * 2
    leveled, data = add_points(ctx.author, points, total >= 15)
    embed = discord.Embed(title="🎲 رمي النرد", color=discord.Color.purple())
    embed.add_field(name="النتائج", value=" | ".join(map(str, results)))
    embed.add_field(name="المجموع", value=str(total))
    embed.add_field(name="النقاط", value=f"+{points}")
    embed.set_footer(text="mjrm bot")
    await ctx.send(embed=embed)
    if leveled:
        await ctx.send(f"🎉 مستوى جديد!")

@bot.command(name="عملة", aliases=["coin"])
async def coin(ctx):
    result = random.choice(["وجه 👑", "ظهر 🪙"])
    points = 15
    add_points(ctx.author, points, True)
    embed = discord.Embed(title="رمي العملة", description=f"النتيجة: **{result}**\n+{points} نقطة", color=discord.Color.gold())
    await ctx.send(embed=embed)

@bot.command(name="شنق", aliases=["hangman"])
async def hangman(ctx):
    word = random.choice(arabic_words)
    guessed = ["_" for _ in word]
    wrong = 0
    max_wrong = 6
    used = []
    embed = discord.Embed(title="🪢 لعبة الشنق", description=" ".join(guessed), color=discord.Color.dark_red())
    msg = await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and len(m.content) == 1
    while wrong < max_wrong and "_" in guessed:
        try:
            letter_msg = await bot.wait_for("message", check=check, timeout=45)
            letter = letter_msg.content
            if letter in used:
                continue
            used.append(letter)
            if letter in word:
                for i, char in enumerate(word):
                    if char == letter:
                        guessed[i] = letter
            else:
                wrong += 1
            embed.description = " ".join(guessed)
            embed.clear_fields()
            embed.add_field(name="خاطئة", value=f"{wrong}/{max_wrong}")
            await msg.edit(embed=embed)
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت! الكلمة: **{word}**")
            return
    if "_" not in guessed:
        points = 40
        leveled, data = add_points(ctx.author, points, True)
        await ctx.send(f"🎉 فزت! الكلمة **{word}** (+{points} نقطة)")
        if leveled:
            await ctx.send("🎉 مستوى جديد!")
    else:
        add_points(ctx.author, 8, False)
        await ctx.send(f"💀 خسرت. الكلمة كانت **{word}**")

@bot.command(name="سؤال", aliases=["trivia"])
async def trivia(ctx):
    q = random.choice(trivia_questions)
    options = q["options"][:]
    random.shuffle(options)
    letters = ["أ", "ب", "ج", "د"]
    text = "\n".join([f"**{letters[i]}.** {opt}" for i, opt in enumerate(options)])
    embed = discord.Embed(title="🧠 سؤال ثقافي", description=q["q"], color=discord.Color.teal())
    embed.add_field(name="الخيارات", value=text)
    await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and m.content in letters
    try:
        answer = await bot.wait_for("message", check=check, timeout=30)
        idx = letters.index(answer.content)
        if options[idx] == q["a"]:
            points = 35
            leveled, data = add_points(ctx.author, points, True)
            await ctx.send(f"✅ صحيح! +{points} نقطة")
            if leveled:
                await ctx.send("🎉 مستوى جديد!")
        else:
            add_points(ctx.author, 5, False)
            await ctx.send(f"❌ خطأ! الإجابة: **{q['a']}**")
    except asyncio.TimeoutError:
        await ctx.send(f"انتهى الوقت! الإجابة: **{q['a']}**")

@bot.command(name="لغز", aliases=["riddle"])
async def riddle_cmd(ctx):
    r = random.choice(riddles)
    embed = discord.Embed(title="🧩 لغز", description=r["q"], color=discord.Color.dark_purple())
    await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel
    try:
        ans = await bot.wait_for("message", check=check, timeout=40)
        if ans.content.strip() == r["a"]:
            points = 45
            leveled, _ = add_points(ctx.author, points, True)
            await ctx.send(f"🎉 صحيح! +{points} نقطة")
            if leveled:
                await ctx.send("🎉 مستوى جديد!")
        else:
            add_points(ctx.author, 5, False)
            await ctx.send(f"مو صح. الإجابة: **{r['a']}**")
    except asyncio.TimeoutError:
        await ctx.send(f"انتهى الوقت. الإجابة: **{r['a']}**")

@bot.command(name="صحخطأ", aliases=["tf"])
async def truefalse(ctx):
    item = random.choice(true_false)
    embed = discord.Embed(title="✅❌ صح أو خطأ", description=item["q"], color=discord.Color.light_grey())
    await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and m.content in ["صح", "خطأ"]
    try:
        ans = await bot.wait_for("message", check=check, timeout=20)
        user_ans = ans.content == "صح"
        if user_ans == item["a"]:
            points = 25
            add_points(ctx.author, points, True)
            await ctx.send(f"✅ صحيح! +{points} نقطة")
        else:
            add_points(ctx.author, 5, False)
            correct = "صح" if item["a"] else "خطأ"
            await ctx.send(f"❌ خطأ. الإجابة: **{correct}**")
    except asyncio.TimeoutError:
        await ctx.send("انتهى الوقت")

@bot.command(name="كلمة", aliases=["complete"])
async def complete_word(ctx):
    word = random.choice(arabic_words)
    hide_idx = random.randint(0, len(word)-1)
    display = list(word)
    display[hide_idx] = "＿"
    embed = discord.Embed(title="📝 أكمل الكلمة", description="".join(display), color=discord.Color.dark_teal())
    await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and len(m.content) == 1
    try:
        ans = await bot.wait_for("message", check=check, timeout=25)
        if ans.content == word[hide_idx]:
            points = 30
            add_points(ctx.author, points, True)
            await ctx.send(f"✅ صحيح! **{word}** (+{points})")
        else:
            add_points(ctx.author, 5, False)
            await ctx.send(f"❌ خطأ. الكلمة: **{word}**")
    except asyncio.TimeoutError:
        await ctx.send(f"انتهى الوقت. الكلمة: **{word}**")

@bot.command(name="ذاكرة", aliases=["memory"])
async def memory_game(ctx):
    emojis = ["🍎", "🍌", "🍇", "🍊", "🍓", "🍉", "🥝", "🍑"]
    seq = random.sample(emojis, 4)
    embed = discord.Embed(title="🧠 لعبة الذاكرة", description="احفظ:\n" + " ".join(seq), color=discord.Color.magenta())
    msg = await ctx.send(embed=embed)
    await asyncio.sleep(4)
    await msg.edit(embed=discord.Embed(title="🧠 لعبة الذاكرة", description="اكتب التسلسل", color=discord.Color.magenta()))
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel
    try:
        ans = await bot.wait_for("message", check=check, timeout=20)
        if ans.content.strip() == " ".join(seq):
            points = 40
            add_points(ctx.author, points, True)
            await ctx.send(f"🎉 صح! +{points} نقطة")
        else:
            add_points(ctx.author, 8, False)
            await ctx.send(f"❌ خطأ. كان: {' '.join(seq)}")
    except asyncio.TimeoutError:
        await ctx.send("انتهى الوقت")

@bot.command(name="سباق", aliases=["type"])
async def typing_race(ctx):
    sentences = ["مرحبا بك في بوت مجرم", "السعودية بلد جميل", "أحب الألعاب كثير", "البرمجة ممتعة جدا", "ديسكورد منصة رائعة", "mjrm bot حصري ومميز"]
    text = random.choice(sentences)
    embed = discord.Embed(title="⌨️ سباق الكتابة", description=f"اكتب:\n**{text}**", color=discord.Color.dark_blue())
    await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel
    try:
        start = asyncio.get_event_loop().time()
        ans = await bot.wait_for("message", check=check, timeout=30)
        end = asyncio.get_event_loop().time()
        if ans.content.strip() == text:
            time_taken = round(end - start, 2)
            points = max(50 - int(time_taken * 5), 15)
            add_points(ctx.author, points, True)
            await ctx.send(f"✅ أحسنت! الوقت: **{time_taken}** ثانية (+{points})")
        else:
            await ctx.send("❌ النص غير مطابق")
    except asyncio.TimeoutError:
        await ctx.send("انتهى الوقت")

# ==================== ألعاب حصرية جديدة ====================
@bot.command(name="اسرع", aliases=["speed", "سرعة"])
async def speed_game(ctx):
    view = SpeedView(ctx.author, ctx)
    embed = discord.Embed(title="⚡ أسرع رد", description="استعد... الزر راح يظهر بعد ثواني", color=discord.Color.red())
    msg = await ctx.send(embed=embed)
    await asyncio.sleep(random.uniform(1.5, 3.5))
    view.start_time = datetime.now().timestamp()
    embed.description = "اضغط الآن!"
    await msg.edit(embed=embed, view=view)

@bot.command(name="رياضيات", aliases=["math", "حساب"])
async def math_game(ctx):
    problem = random.choice(math_problems)
    embed = discord.Embed(title="🔢 تحدي الرياضيات", description=problem["q"], color=discord.Color.dark_green())
    embed.set_footer(text="اكتب الرقم فقط")
    await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and m.content.isdigit()
    try:
        ans = await bot.wait_for("message", check=check, timeout=25)
        if ans.content == problem["a"]:
            points = 40
            leveled, data = add_points(ctx.author, points, True)
            await ctx.send(f"✅ صحيح! +{points} نقطة")
            if leveled:
                await ctx.send("🎉 مستوى جديد!")
        else:
            add_points(ctx.author, 5, False)
            await ctx.send(f"❌ خطأ. الإجابة: **{problem['a']}**")
    except asyncio.TimeoutError:
        await ctx.send(f"انتهى الوقت. الإجابة: **{problem['a']}**")

@bot.command(name="ايموجي", aliases=["emoji", "ايموجيات"])
async def emoji_game(ctx):
    item = random.choice(emoji_guess)
    embed = discord.Embed(title="😊 خمن الإيموجي", description=f"ما معنى هذا التسلسل؟\n{item['emojis']}", color=discord.Color.pink())
    embed.set_footer(text="اكتب الكلمة المناسبة")
    await ctx.send(embed=embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel
    try:
        ans = await bot.wait_for("message", check=check, timeout=30)
        if ans.content.strip() == item["a"]:
            points = 35
            add_points(ctx.author, points, True)
            await ctx.send(f"✅ ذكي! +{points} نقطة")
        else:
            add_points(ctx.author, 5, False)
            await ctx.send(f"❌ الإجابة: **{item['a']}**")
    except asyncio.TimeoutError:
        await ctx.send(f"انتهى الوقت. الإجابة: **{item['a']}**")

@bot.command(name="سلسلة", aliases=["chain", "كلمات"])
async def word_chain(ctx):
    start = random.choice(arabic_words)
    embed = discord.Embed(title="🔗 سلسلة الكلمات", description=f"ابدأ بكلمة تبدأ بحرف **{start[-1]}**\nالكلمة الأولى: **{start}**", color=discord.Color.dark_magenta())
    await ctx.send(embed=embed)
    current = start
    turns = 0
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and len(m.content) > 1
    for _ in range(5):
        try:
            msg = await bot.wait_for("message", check=check, timeout=30)
            word = msg.content.strip()
            if word[0] == current[-1]:
                current = word
                turns += 1
                await ctx.send(f"✅ ممتاز! التالي يبدأ بـ **{word[-1]}**")
            else:
                await ctx.send(f"❌ يجب أن تبدأ بـ **{current[-1]}**")
                break
        except asyncio.TimeoutError:
            await ctx.send("انتهى الوقت")
            break
    points = turns * 12
    if points > 0:
        add_points(ctx.author, points, turns >= 3)
        await ctx.send(f"انتهت السلسلة! حصلت على **{points}** نقطة")

@bot.command(name="تحدي", aliases=["challenge", "مجرم"])
async def exclusive_challenge(ctx):
    embed = discord.Embed(title="🔥 تحدي المجرم الحصري", description="تحدي من 3 مراحل. استعد!", color=discord.Color.dark_red())
    await ctx.send(embed=embed)
    await asyncio.sleep(2)
    # مرحلة 1: رياضيات سريعة
    p1 = random.choice(math_problems)
    await ctx.send(f"**المرحلة 1:** {p1['q']}")
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel
    try:
        a1 = await bot.wait_for("message", check=check, timeout=15)
        if a1.content != p1["a"]:
            await ctx.send("❌ فشلت في المرحلة الأولى")
            return
    except:
        await ctx.send("انتهى الوقت")
        return
    # مرحلة 2: كلمة
    word = random.choice(arabic_words)
    hide = random.randint(0, len(word)-1)
    disp = list(word)
    disp[hide] = "_"
    await ctx.send(f"**المرحلة 2:** أكمل: {''.join(disp)}")
    try:
        a2 = await bot.wait_for("message", check=check, timeout=15)
        if a2.content != word[hide]:
            await ctx.send("❌ فشلت في المرحلة الثانية")
            return
    except:
        await ctx.send("انتهى الوقت")
        return
    # مرحلة 3: إيموجي
    e = random.choice(emoji_guess)
    await ctx.send(f"**المرحلة 3:** {e['emojis']}")
    try:
        a3 = await bot.wait_for("message", check=check, timeout=15)
        if a3.content.strip() != e["a"]:
            await ctx.send("❌ فشلت في المرحلة الأخيرة")
            return
    except:
        await ctx.send("انتهى الوقت")
        return
    points = 120
    leveled, data = add_points(ctx.author, points, True)
    win_embed = discord.Embed(title="🏆 أتممت تحدي المجرم!", description=f"مبروك! حصلت على **{points}** نقطة", color=discord.Color.gold())
    await ctx.send(embed=win_embed)
    if leveled:
        await ctx.send(f"🎉 مستوى أسطوري: **{data['level']}** — {get_rank(data['points'])}")

@bot.command(name="لون", aliases=["color", "ألوان"])
async def color_game(ctx):
    colors = {
        "أحمر": "🟥",
        "أزرق": "🟦",
        "أخضر": "🟩",
        "أصفر": "🟨",
        "بنفسجي": "🟪",
        "برتقالي": "🟧",
        "أسود": "⬛",
        "أبيض": "⬜"
    }
    color_name = random.choice(list(colors.keys()))
    emoji = colors[color_name]
    embed = discord.Embed(
        title="🎨 تخمين اللون",
        description=f"ما اسم هذا اللون؟\n{emoji} {emoji} {emoji}",
        color=discord.Color.random()
    )
    embed.set_footer(text="اكتب اسم اللون بالعربية")
    await ctx.send(embed=embed)

    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel

    try:
        ans = await bot.wait_for("message", check=check, timeout=20)
        if ans.content.strip() == color_name:
            points = 30
            leveled, data = add_points(ctx.author, points, True)
            await ctx.send(f"✅ صحيح! +{points} نقطة")
            if leveled:
                await ctx.send("🎉 مستوى جديد!")
        else:
            add_points(ctx.author, 5, False)
            await ctx.send(f"❌ خطأ. اللون كان: **{color_name}**")
    except asyncio.TimeoutError:
        await ctx.send(f"انتهى الوقت. اللون: **{color_name}**")

@bot.command(name="بينج", aliases=["ping"])
async def ping(ctx):
    embed = discord.Embed(title="🏓 بينج", description=f"**{round(bot.latency * 1000)}ms**", color=discord.Color.green())
    await ctx.send(embed=embed)

if __name__ == "__main__":
    if not TOKEN:
        print("❌ ضع التوكن في ملف .env")
    else:
        bot.run(TOKEN)
