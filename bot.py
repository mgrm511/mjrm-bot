import os
import random
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from ai_engine import generate_trivia_ai
from arena_games import run_photo_quiz, run_trivia_marathon, run_where_is_game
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
        (
            f"نورت السيرفر يا {member.mention}!\n"
            f"أنت العضو رقم **{member.guild.member_count}** في مجتمعنا.\n\n"
            "🎮 ابدأ اللعب الآن باستخدام أمر `/مساعدة`!"
        ),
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
                    (
                        f"أحسنت يا {interaction.user.mention}!\n"
                        f"الرقم السري كان **{self.secret_number}**.\n\n"
                        "🪙 حصلت على **+25 نقطة**.\n"
                        f"📊 رصيدك الحالي: **{new_pts} نقطة**."
                    ),
                    MjrmTheme.SUCCESS,
                )
            else:
                emb = MjrmTheme.embed(
                    "💥 حظاً أوفر!",
                    (
                        f"اخترت **{chosen}**، لكن الرقم السري كان **{self.secret_number}**.\n"
                        "حاول مرة أخرى بأمر `/خمن`!"
                    ),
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
        value=(
            "`/خمن` — تخمين الرقم السري (+25)\n"
            "`/حجر` — حجر ورقة مقص ضد البوت (+20)\n"
            "`/قنبلة` — تفكيك القنبلة (+30)\n"
            "`/سؤال_ذكي` — سؤال مولّد بالذكاء الاصطناعي (+35)\n"
            "`/روليت` — روليت الحظ بالمضاعفات"
        ),
        inline=False,
    )
    emb.add_field(
        name="👥 الألعاب الجماعية والفعاليات",
        value=(
            "`/ماراثون` — أسئلة متتالية جماعية ثقافية وعالمية\n"
            "`/اين` — تخمين الأماكن والمعالم بتلميحات (+45)\n"
            "`/صورة` — تحدي صور ومعالم/ظواهر سريع (+40)\n"
            "`/تحدي` — تحدي ثنائي 1v1 برهان سري\n"
            "`/سباق` — سباق سرعة جماعي (+40)\n"
            "`/مافيا` — مافيا كاملة بالأدوار والتصويت"
        ),
        inline=False,
    )
    emb.add_field(
        name="🏆 النقاط والترتيب",
        value="`/رصيدي` — عرض رصيدك وانتصاراتك\n`/المتصدرين` — أفضل اللاعبين",
        inline=False,
    )
    emb.add_field(
        name="⚙️ الإدارة والترحيب",
        value=(
            "`/تعيين_الترحيب` — تحديد روم الترحيب\n"
            "`/تجربة_الترحيب` — معاينة بطاقة الترحيب\n"
            "`/تعديل_نقاط` — ضبط نقاط لاعب (إدارة)"
        ),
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
    await interaction.response.send_message(embed=emb, view=RPSView(interaction.user.id, db))


@bot.tree.command(name="قنبلة", description="اختر السلك الصحيح لتفكيك القنبلة (+30 نقطة)")
async def bomb_cmd(interaction: discord.Interaction):
    emb = MjrmTheme.embed(
        "💣 تفكيك القنبلة",
        f"{interaction.user.mention} أمامك **4 أسلاك**، واحد فقط آمن! (25 ثانية)",
        MjrmTheme.DANGER,
    )
    await interaction.response.send_message(
        embed=emb, view=BombDefuseView(interaction.user.id, db)
    )


@bot.tree.command(name="سؤال_ذكي", description="سؤال متجدد بالذكاء الاصطناعي (+35 نقطة)")
async def ai_trivia_cmd(interaction: discord.Interaction):
    await interaction.response.defer()
    question = await generate_trivia_ai()
    emb = MjrmTheme.embed(
        "🤖 تحدي الأسئلة الذكي",
        f"**{question['q']}**\n\nاختر الإجابة الصحيحة خلال **30 ثانية**.",
        MjrmTheme.PRIMARY,
    )
    await interaction.followup.send(
        embed=emb, view=TriviaView(interaction.user.id, question, db, reward=35)
    )


@bot.tree.command(name="روليت", description="راهن بجزء من نقاطك في روليت الحظ")
@app_commands.describe(bet="عدد النقاط التي تريد المراهنة بها (الحد الأدنى 10)")
async def roulette_cmd(interaction: discord.Interaction, bet: int):
    uid = interaction.user.id
    current = db.get_points(uid)
    if bet < 10 or bet > current:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "⚠️ رهان غير صالح",
                f"يجب أن يكون رهانك بين **10** و**{current}** نقطة.",
                MjrmTheme.DANGER,
            ),
            ephemeral=True,
        )
        return

    multiplier = random.choices(
        [0.0, 0.5, 1.5, 2.0, 3.0], weights=[25, 20, 25, 20, 10]
    )[0]
    delta = int(bet * multiplier) - bet
    new_points = db.add_points(uid, delta, is_win=multiplier >= 1.5)

    color = MjrmTheme.SUCCESS if multiplier >= 1.5 else MjrmTheme.DANGER
    emb = MjrmTheme.embed(
        "🎡 روليت MJRM",
        (
            f"**اللاعب:** {interaction.user.mention}\n"
            f"**الرهان:** `{bet}` 🪙\n"
            f"**المضاعف:** `x{multiplier}`\n"
            f"**الرصيد الجديد:** `{new_points}` 🪙"
        ),
        color,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="ماراثون", description="أسئلة متتالية جماعية ثقافية وعالمية مع لوحة صدارة")
@app_commands.describe(rounds="عدد الجولات (3 إلى 6، الافتراضي 5)")
async def marathon_cmd(interaction: discord.Interaction, rounds: int = 5):
    if interaction.channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmTheme.embed("🔥 تم تجهيز الماراثون", "الجولة الأولى ستبدأ الآن!", MjrmTheme.SUCCESS),
        ephemeral=True,
    )
    await run_trivia_marathon(interaction.channel, bot, db, rounds=rounds)


@bot.tree.command(name="اين", description="لعبة تخمين الأماكن والمعالم بتلميحات متدرجة (+45)")
async def where_is_cmd(interaction: discord.Interaction):
    if interaction.channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmTheme.embed("🗺️ جاري إعداد التحدي", "استعدوا للتلميح الأول!", MjrmTheme.SUCCESS),
        ephemeral=True,
    )
    await run_where_is_game(interaction.channel, bot, db)


@bot.tree.command(name="صورة", description="تحدي صور ومعالم/ظواهر سريع للجماعة (+40)")
async def photo_quiz_cmd(interaction: discord.Interaction):
    if interaction.channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmTheme.embed("🖼️ جاري إطلاق التحدي", "أسرع إجابة في الشات تفوز!", MjrmTheme.SUCCESS),
        ephemeral=True,
    )
    await run_photo_quiz(interaction.channel, bot, db)


@bot.tree.command(name="تحدي", description="تحدي لاعب آخر (1v1) في حجر ورقة مقص برهان نقاط")
@app_commands.describe(opponent="اللاعب الذي تريد تحديه", wager="نقاط الرهان (الافتراضي 20)")
async def duel_cmd(
    interaction: discord.Interaction, opponent: discord.Member, wager: int = 20
):
    if not isinstance(interaction.user, discord.Member):
        return
    if opponent.bot or opponent.id == interaction.user.id:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "⚠️ اختيار غير صالح", "اختر لاعباً حقيقياً غير نفسك.", MjrmTheme.DANGER
            ),
            ephemeral=True,
        )
        return
    if wager < 10:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "⚠️ رهان منخفض", "الحد الأدنى للرهان 10 نقاط.", MjrmTheme.DANGER
            ),
            ephemeral=True,
        )
        return
    if (
        db.get_points(interaction.user.id) < wager
        or db.get_points(opponent.id) < wager
    ):
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "⚠️ رصيد غير كافٍ",
                "يجب أن يملك كلا اللاعبين نقاطاً كافية.",
                MjrmTheme.DANGER,
            ),
            ephemeral=True,
        )
        return

    view = DuelInviteView(interaction.user, opponent, wager, db)
    emb = MjrmTheme.embed(
        "⚔️ دعوة تحدٍ جماعي",
        (
            f"{interaction.user.mention} يتحدى {opponent.mention} على **{wager}** نقطة!\n"
            "لديك **60 ثانية** للقبول أو الرفض."
        ),
        MjrmTheme.PRIMARY,
    )
    await interaction.response.send_message(content=opponent.mention, embed=emb, view=view)


@bot.tree.command(name="سباق", description="إطلاق سباق سرعة جماعي في الروم (+40 نقطة للأسرع)")
async def speed_race_cmd(interaction: discord.Interaction):
    if interaction.channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmTheme.embed(
            "⚡ تم إطلاق السباق", "استعدوا... السؤال سيظهر الآن!", MjrmTheme.SUCCESS
        ),
        ephemeral=True,
    )
    await run_speed_race(interaction.channel, bot, db)


@bot.tree.command(name="مافيا", description="فتح لوبي لعبة مافيا جماعية كاملة")
async def mafia_cmd(interaction: discord.Interaction):
    view = MafiaGameView(interaction.user.id, db)
    await interaction.response.send_message(embed=view.lobby_embed(), view=view)
    view.message = await interaction.original_response()


@bot.tree.command(name="رص