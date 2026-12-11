import os
import discord
from discord.ext import commands
from discord.ui import Button, View, Select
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

# ==================== نظام النقاط ====================
DATA_FILE = "data.json"
message_cooldowns = {}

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
    user_data = get_user(user.id)
    old_level = user_data["level"]
    user_data["points"] += amount
    user_data["games"] += 1
    user_data["name"] = user.display_name
    user_data["level"] = (user_data["points"] // 100) + 1
    data[uid] = user_data
    save_data(data)
    return user_data["level"] > old_level, user_data

def get_rank(points):
    if points >= 1500: return "👑 أسطورة"
    if points >= 800: return "🔥 محترف"
    if points >= 400: return "⚡ نشيط"
    if points >= 150: return "🎯 مبتدئ"
    return "🌱 جديد"

# ==================== القوائم التفاعلية ====================
class MainMenu(View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="ألعاب كلاسيكية", style=discord.ButtonStyle.primary, emoji="🎮", row=0)
    async def classic(self, interaction: discord.Interaction, button: Button):
        view = ClassicGames()
        embed = discord.Embed(title="🎮 الألعاب الكلاسيكية", description="اختر لعبة للبدء فوراً", color=discord.Color.blue())
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="ألعاب حصرية", style=discord.ButtonStyle.success, emoji="✨", row=0)
    async def exclusive(self, interaction: discord.Interaction, button: Button):
        view = ExclusiveGames()
        embed = discord.Embed(title="✨ الألعاب الحصرية", description="اختر لعبة للبدء فوراً", color=discord.Color.gold())
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="اللفلات", style=discord.ButtonStyle.secondary, emoji="🏆", row=1)
    async def levels(self, interaction: discord.Interaction, button: Button):
        data = load_data()
        sorted_users = sorted(data.items(), key=lambda x: x[1]["points"], reverse=True)[:10]
        desc = ""
        for i, (uid, info) in enumerate(sorted_users, 1):
            medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"{i}."
            desc += f"{medal} **{info.get('name','مجهول')}** • مستوى {info['level']}\n"
        embed = discord.Embed(title="🏆 قائمة اللفلات", description=desc or "لا يوجد بيانات", color=discord.Color.gold())
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="ملفي", style=discord.ButtonStyle.secondary, emoji="📁", row=1)
    async def profile(self, interaction: discord.Interaction, button: Button):
        data = get_user(interaction.user.id)
        embed = discord.Embed(title=f"ملف {interaction.user.display_name}", color=discord.Color.dark_gold())
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        embed.add_field(name="المستوى", value=str(data["level"]), inline=True)
        embed.add_field(name="النقاط", value=str(data["points"]), inline=True)
        embed.add_field(name="الرتبة", value=get_rank(data["points"]), inline=False)
        await interaction.response.edit_message(embed=embed, view=self)

class ClassicGames(View):
    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(label="حجرة ورقة مقص", style=discord.ButtonStyle.secondary, emoji="🪨")
    async def rps(self, interaction: discord.Interaction, button: Button):
        view = RPSView(interaction.user)
        embed = discord.Embed(title="حجرة ورقة مقص", description="اختر خيارك", color=discord.Color.blurple())
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="تخمين الرقم", style=discord.ButtonStyle.primary, emoji="🎯")
    async def guess(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("اكتب رقم بين 1 و 100 في الشات خلال 60 ثانية", ephemeral=True)
        # يمكن توسيعها لاحقاً

    @discord.ui.button(label="رجوع", style=discord.ButtonStyle.danger, emoji="↩️", row=1)
    async def back(self, interaction: discord.Interaction, button: Button):
        view = MainMenu()
        embed = discord.Embed(title="🎮 mjrm bot", description="اختر القسم", color=discord.Color.blue())
        await interaction.response.edit_message(embed=embed, view=view)

class ExclusiveGames(View):
    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(label="أسرع رد", style=discord.ButtonStyle.danger, emoji="⚡")
    async def speed(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("اكتب `!اسرع` لبدء اللعبة", ephemeral=True)

    @discord.ui.button(label="تحدي", style=discord.ButtonStyle.primary, emoji="🔥")
    async def challenge(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("اكتب `!تحدي` لبدء التحدي", ephemeral=True)

    @discord.ui.button(label="رجوع", style=discord.ButtonStyle.danger, emoji="↩️", row=1)
    async def back(self, interaction: discord.Interaction, button: Button):
        view = MainMenu()
        embed = discord.Embed(title="🎮 mjrm bot", description="اختر القسم", color=discord.Color.blue())
        await interaction.response.edit_message(embed=embed, view=view)

class RPSView(View):
    def __init__(self, author):
        super().__init__(timeout=30)
        self.author = author

    async def interaction_check(self, interaction):
        return interaction.user == self.author

    @discord.ui.button(label="حجرة", emoji="🪨")
    async def rock(self, interaction, button):
        await self.play(interaction, "حجرة")

    @discord.ui.button(label="ورقة", emoji="📄")
    async def paper(self, interaction, button):
        await self.play(interaction, "ورقة")

    @discord.ui.button(label="مقص", emoji="✂️")
    async def scissors(self, interaction, button):
        await self.play(interaction, "مقص")

    async def play(self, interaction, choice):
        bot_choice = random.choice(["حجرة", "ورقة", "مقص"])
        if choice == bot_choice:
            result = "تعادل"
            color = discord.Color.gold()
            pts = 10
        elif (choice == "حجرة" and bot_choice == "مقص") or (choice == "ورقة" and bot_choice == "حجرة") or (choice == "مقص" and bot_choice == "ورقة"):
            result = "فزت!"
            color = discord.Color.green()
            pts = 25
        else:
            result = "خسرت"
            color = discord.Color.red()
            pts = 5
        add_points(interaction.user, pts)
        embed = discord.Embed(title="النتيجة", color=color)
        embed.add_field(name="أنت", value=choice, inline=True)
        embed.add_field(name="البوت", value=bot_choice, inline=True)
        embed.add_field(name="النتيجة", value=f"{result}\n+{pts} نقطة", inline=False)
        await interaction.response.edit_message(embed=embed, view=None)

# ==================== الأحداث ====================
@bot.event
async def on_ready():
    print(f"✅ {bot.user} جاهز")
    await bot.change_presence(activity=discord.Game(name="/start أو !العاب"))
    try:
        await bot.tree.sync()
    except:
        pass

@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    uid = message.author.id
    now = datetime.now().timestamp()
    if uid not in message_cooldowns or now - message_cooldowns[uid] > 45:
        message_cooldowns[uid] = now
        leveled, data = add_points(message.author, random.randint(4, 12))
        if leveled:
            await message.channel.send(f"🎉 {message.author.mention} وصل للمستوى **{data['level']}**!")
    await bot.process_commands(message)

# ==================== الأوامر ====================
@bot.tree.command(name="start", description="Open the main games menu")
async def start(interaction: discord.Interaction):
    embed = discord.Embed(title="🎮 mjrm bot", description="اختر القسم الذي تريده", color=discord.Color.blue())
    embed.set_footer(text="اضغط على الأزرار للعب مباشرة")
    await interaction.response.send_message(embed=embed, view=MainMenu())

@bot.command(name="العاب", aliases=["start", "قائمة", "menu"])
async def menu_cmd(ctx):
    embed = discord.Embed(title="🎮 mjrm bot", description="اختر القسم الذي تريده", color=discord.Color.blue())
    embed.set_footer(text="اضغط على الأزرار للعب مباشرة")
    await ctx.send(embed=embed, view=MainMenu())

@bot.command(name="مساعدة", aliases=["help"])
async def help_cmd(ctx):
    embed = discord.Embed(title="المساعدة", color=discord.Color.blue())
    embed.add_field(name="القائمة الرئيسية", value="`/start` أو `!العاب`", inline=False)
    embed.add_field(name="أوامر سريعة", value="`!حجرة` `!تخمين` `!لفلات` `!ملف`", inline=False)
    await ctx.send(embed=embed)

if __name__ == "__main__":
    bot.run(TOKEN)
