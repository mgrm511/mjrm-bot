import os
import random
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
from config import MjrmTheme

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

# قاعدة بيانات مؤقتة في الذاكرة (يمكن ترقيتها لاحقاً لـ SQLite / PostgreSQL)
player_points = {}

class MjrmBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        await self.tree.sync()
        print(f"✅ تم تشغيل ومزامنة أوامر {MjrmTheme.NAME} بنجاح!")

    async def on_ready(self):
        await self.change_presence(
            activity=discord.Game(name="🎮 /مساعدة | بوت Mjrm للألعاب")
        )
        print(f"🟢 متصل باسم: {self.user}")

bot = MjrmBot()

# ---------------- أزرار تفاعلية (لعبة خمن الرقم) ----------------
class GuessView(discord.ui.View):
    def __init__(self, author_id: int, secret_number: int):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.secret_number = secret_number

        for i in range(1, 6):
            button = discord.ui.Button(
                label=str(i),
                style=discord.ButtonStyle.secondary,
                custom_id=f"guess_{i}"
            )
            button.callback = self.make_callback(i)
            self.add_item(button)

    def make_callback(self, chosen: int):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await interaction.response.send_message(
                    embed=MjrmTheme.embed("⛔ تنبيه", "هذه الجولة ليست لك! ابدأ جولتك بأمر `/خمن`.", MjrmTheme.DANGER),
                    ephemeral=True
                )
                return

            # تعطيل الأزرار بعد الاختيار
            for item in self.children:
                item.disabled = True

            if chosen == self.secret_number:
                uid = interaction.user.id
                player_points[uid] = player_points.get(uid, 0) + 25
                emb = MjrmTheme.embed(
                    "🎉 إجابة صحيحة!",
                    f"أحسنت يا {interaction.user.mention}!\nالرقم السري كان **{self.secret_number}**.\n\n🪙 حصلت على **+25 نقطة**.\n📊 رصيدك الحالي: **{player_points[uid]} نقطة**.",
                    MjrmTheme.SUCCESS
                )
            else:
                emb = MjrmTheme.embed(
                    "💥 حظاً أوفر!",
                    f"اخترت **{chosen}**، لكن الرقم السري كان **{self.secret_number}**.\nحاول مرة أخرى بأمر `/خمن`!",
                    MjrmTheme.DANGER
                )

            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()
        return callback

# ---------------- الأوامر (Slash Commands) ----------------
@bot.tree.command(name="مساعدة", description="عرض قائمة أوامر وهوية بوت Mjrm")
async def help_cmd(interaction: discord.Interaction):
    emb = MjrmTheme.embed(
        f"🎮 أهلاً بك في {MjrmTheme.NAME}",
        "بوت ألعاب عربي بتجربة تفاعلية وسريعة. اختر لعبتك وابدأ التحدي!",
        MjrmTheme.PRIMARY,
        thumbnail=interaction.client.user.display_avatar.url
    )
    emb.add_field(
        name="🕹️ الألعاب",
        value="`/خمن` — لعبة تخمين الرقم السري بالأزرار (+25 نقطة)",
        inline=False
    )
    emb.add_field(
        name="🏆 النقاط والترتيب",
        value="`/رصيدي` — عرض نقاطك الحالية\n`/المتصدرين` — أفضل اللاعبين في السيرفر",
        inline=False
    )
    await interaction.response.send_message(embed=emb)

@bot.tree.command(name="خمن", description="تحدي تخمين الرقم السري من 1 إلى 5")
async def guess_cmd(interaction: discord.Interaction):
    secret = random.randint(1, 5)
    emb = MjrmTheme.embed(
        "🎲 لعبة خمّن الرقم",
        f"{interaction.user.mention} اختر رقماً من **1 إلى 5** بالضغط على الأزرار بالأسفل.\nلديك **30 ثانية** فقط!",
        MjrmTheme.PRIMARY
    )
    await interaction.response.send_message(embed=emb, view=GuessView(interaction.user.id, secret))

@bot.tree.command(name="رصيدي", description="عرض رصيدك من النقاط في بوت Mjrm")
async def balance_cmd(interaction: discord.Interaction):
    pts = player_points.get(interaction.user.id, 0)
    emb = MjrmTheme.embed(
        "💳 بطاقة اللاعب",
        f"**اللاعب:** {interaction.user.mention}\n**النقاط الحالية:** `{pts}` 🪙",
        MjrmTheme.GOLD,
        thumbnail=interaction.user.display_avatar.url
    )
    await interaction.response.send_message(embed=emb)

@bot.tree.command(name="المتصدرين", description="عرض قائمة أعلى اللاعبين نقاطاً")
async def leaderboard_cmd(interaction: discord.Interaction):
    if not player_points:
        await interaction.response.send_message(
            embed=MjrmTheme.embed("🏆 لوحة المتصدرين", "لا يوجد نقاط مسجلة بعد. ابدأ باللعب عبر `/خمن`!", MjrmTheme.DARK)
        )
        return

    top = sorted(player_points.items(), key=lambda x: x[1], reverse=True)[:10]
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for idx, (uid, pts) in enumerate(top):
        badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
        lines.append(f"{badge} <@{uid}> — **{pts}** نقطة")

    emb = MjrmTheme.embed(
        f"🏆 متصدرو {MjrmTheme.NAME}",
        "\n".join(lines),
        MjrmTheme.GOLD
    )
    await interaction.response.send_message(embed=emb)

if __name__ == "__main__":
    if not TOKEN:
        raise ValueError("❌ تأكد من إضافة DISCORD_TOKEN في متغيرات البيئة (Environment Variables).")
    bot.run(TOKEN)