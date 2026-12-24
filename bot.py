import os
import random
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from ai_engine import generate_trivia_ai
from config import MjrmTheme
from database import Database
from games import BombDefuseView, RPSView, TriviaView
from multiplayer_games import DuelInviteView, MafiaGameView, run_speed_race
from welcome_card import create_welcome_card

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

db = Database()


class MjrmBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        await self.tree.sync()
        print(f"✅ تم تشغيل ومزامنة أوامر {MjrmTheme.NAME} بنجاح!")

    async def on_ready(self):
        await self.change_presence(
            activity=discord.Game(name="🎮 /مساعدة | MJRM Server")
        )
        print(f"🟢 متصل باسم: {self.user}")


bot = MjrmBot()


def resolve_welcome_channel(guild: discord.Guild) -> discord.TextChannel | None:
    saved_id = db.get_welcome_channel(guild.id)
    if saved_id:
        ch = guild.get_channel(saved_id)
        if isinstance(ch, discord.TextChannel):
            return ch

    for ch in guild.text_channels:
        if "welcome" in ch.name.lower() or "ترحيب" in ch.name:
            return ch
    return None


async def send_welcome_card(member: discord.Member, channel: discord.TextChannel):
    card_buffer = await create_welcome_card(
        avatar_url=member.display_avatar.url,
        username=member.name,
        server_name="MJRM Server",
        member_count=member.guild.member_count or 1,
    )
    file = discord.File(fp=card_buffer, filename="welcome_mjrm.png")

    emb = MjrmTheme.embed(
        "🎉 أهلاً وسهلاً في MJRM Server!",
        f"نورت السيرفر يا {member.mention}!\n"
        f"أنت العضو رقم **{member.guild.member_count}** في مجتمعنا.\n\n"
        f"🎮 ابدأ اللعب الآن باستخدام أمر `/مساعدة`!",
        MjrmTheme.PRIMARY,
    )
    emb.set_image(url="attachment://welcome_mjrm.png")

    await channel.send(content=f"أهلاً بك يا {member.mention} 👋", embed=emb, file=file)


class GuessView(discord.ui.View):
    def __init__(self, author_id: int, secret_number: int):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.secret_number = secret_number

        for i in range(1, 6):
            button = discord.ui.Button(
                label=str(i),
                style=discord.ButtonStyle.secondary,
                custom_id=f"guess_{i}",
            )
            button.callback = self.make_callback(i)
            self.add_item(button)

    def make_callback(self, chosen: int):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await interaction.response.send_message(
                    embed=MjrmTheme.embed(
                        "⛔ تنبيه",
                        "هذه الجولة ليست لك! ابدأ جولتك بأمر `/خمن`.",
                        MjrmTheme.DANGER,
                    ),
                    ephemeral=True,
                )
                return

            for item in self.children:
                item.disabled = True

            if chosen == self.secret_number:
                new_pts = db.add_points(interaction.user.id, 25, is_win=True)
                emb = MjrmTheme.embed(
                    "🎉 إجابة صحيحة!",
                    f"أحسنت يا {interaction.user.mention}!\n"
                    f"الرقم السري كان **{self.secret_number}**.\n\n"
                    f"🪙 حصلت على **+25 نقطة**.\n"
                    f"📊 رصيدك الحالي: **{new_pts} نقطة**.",
                    MjrmTheme.SUCCESS,
                )
            else:
                emb = MjrmTheme.embed(
                    "💥 حظاً أوفر!",
                    f"اخترت **{chosen}**، لكن الرقم السري كان **{self.secret_number}**.\n"
                    "حاول مرة أخرى بأمر `/خمن`!",
                    MjrmTheme.DANGER,
                )

            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return callback


@bot.event
async def on_member_join(member: discord.Member):
    channel = resolve_welcome_channel(member.guild)
    if channel is None:
        return
    await send_welcome_card(member, channel)


@bot.tree.command(name="مساعدة", description="عرض قائمة أوامر وهوية بوت Mjrm")
async def help_cmd(interaction: discord.Interaction):
    emb = MjrmTheme.embed(
        f"🎮 أهلاً بك في {MjrmTheme.NAME}",
        "بوت ألعاب عربي متكامل بقاعدة بيانات دائمة وذكاء اصطناعي. اختر لعبتك!",
        MjrmTheme.PRIMARY,
        thumbnail=interaction.client.user.display_avatar.url,
    )
    emb.add_field(
        name="🕹️ الألعاب الفردية والذكية",
        value="`/خمن` — تخمين الرقم السري (+25)\n"
              "`/حجر` — حجر ورقة مقص ضد البوت (+20)\n"
              "`/قنبلة` — تفكيك القنبلة (+30)\n"
              "`/سؤال_ذكي` — سؤال مولّد بالذكاء الاصطناعي (+35)\n"
              "`/روليت` — روليت الحظ بالمضاعفات",
        inline=False,
    )
    emb.add_field(
        name="👥 الألعاب الجماعية",
        value="`/تحدي` — تحدي ثنائي 1v1 برهان سري\n"
              "`/سباق` — سباق سرعة جماعي (+40)\n"
              "`/مافيا` — مافيا كاملة بالأدوار والتصويت",
        inline=False,
    )
    emb.add_field(
        name="🏆 النقاط والترتيب",
        value="`/رصيدي` — عرض رصيدك وانتصاراتك\n`/المتصدرين` — أفضل اللاعبين",
        inline=False,
    )
    emb.add_field(
        name="⚙️ الإدارة والترحيب",
        value="`/تعيين_الترحيب` — تحديد روم الترحيب\n"
              "`/تجربة_الترحيب` — معاينة بطاقة الترحيب\n"
              "`/تعديل_نقاط` — ضبط نقاط لاعب (إدارة)",
        inline=False,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="خمن", description="تحدي تخمين الرقم السري من 1 إلى 5")
async def guess_cmd(interaction: discord.Interaction):
    secret = random.randint(1, 5)
    emb = MjrmTheme.embed(
        "🎲 لعبة خمّن الرقم",
        f"{interaction.user.mention} اختر رقماً من **1 إلى 5** خلال **30 ثانية**!",
        MjrmTheme.PRIMARY,
    )
    await interaction.response.send_message(
        embed=emb, view=GuessView(interaction.user.id, secret)
    )


@bot.tree.command(name="حجر", description="لعبة حجر ورقة مقص ضد بوت Mjrm (+20 نقطة)")
async def rps_cmd(interaction: discord.Interaction):
    emb = MjrmTheme.embed(
        "✂️ حجر - ورقة - مقص",
        f"{interaction.user.mention} اختر حركتك خلال **30 ثانية**!",
        MjrmTheme.PRIMARY,
    )
    await interaction.response.send_message(
        embed=emb, view=RPSView(interaction.user.id, db)
    )


@bot.tree.command(name="قنبلة", description="اختر السلك الصحيح لتفكيك القنبلة (+30 نقطة)")
async def bomb_cmd(interaction: discord.Interaction):
    emb = MjrmTheme.embed(
        "💣 تفكيك القنبلة",
        f"{interaction.user.mention} أمامك **4 أسلاك**، واحد فقط آمن! (25 ثانية)",
        MjrmTheme.DANGER,