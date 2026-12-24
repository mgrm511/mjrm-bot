import asyncio
import os
import random
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from ai_engine import close_ai_session, generate_trivia_ai
from arena_games import (
    MARATHON_BANK,
    PHOTO_QUIZ_BANK,
    WHERE_IS_BANK,
    close_arena_session,
    run_photo_quiz,
    run_trivia_marathon,
    run_where_is_game,
)
from arena_state import ACTIVE_CHANNELS, STOP_REQUESTS, stop_channel_game
from config import MjrmConfig
from database import Database
from fibbage_game import run_fibbage_game
from games import BombDefuseView, RPSView, TriviaView
from multiplayer_games import (
    ACTIVE_DUEL_USERS,
    DuelInviteView,
    run_mafia_pro,
    run_speed_race,
)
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
        if MjrmConfig.GUILD_SYNC_ID:
            guild = discord.Object(id=MjrmConfig.GUILD_SYNC_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            print(f"✅ تمت مزامنة أوامر {MjrmConfig.NAME} للسيرفر {MjrmConfig.GUILD_SYNC_ID}!")
        else:
            await self.tree.sync()
            print(f"✅ تم تشغيل ومزامنة أوامر {MjrmConfig.NAME} عالمياً بنجاح!")

    async def on_ready(self):
        await self.change_presence(
            activity=discord.Game(name="🎮 /مساعدة | MJRM Server")
        )
        print(f"🟢 متصل باسم: {self.user} | Ping: {round(self.latency * 1000)}ms")

    async def close(self):
        await close_ai_session()
        await close_arena_session()
        await super().close()


bot = MjrmBot()


@bot.tree.error
async def global_app_command_error(
    interaction: discord.Interaction, error: app_commands.AppCommandError
):
    if isinstance(error, app_commands.MissingPermissions):
        msg = "هذا الأمر مخصص لإدارة السيرفر فقط."
    elif isinstance(error, app_commands.CommandOnCooldown):
        msg = f"انتظر **{error.retry_after:.1f}** ثانية قبل استخدام الأمر مجدداً."
    else:
        msg = "حدث خطأ غير متوقع أثناء تنفيذ الأمر، تم تسجيله تلقائياً."
        print(f"⚠️ Command Error: {error}")

    emb = MjrmConfig.embed("⛔ تنبيه النظام", msg, MjrmConfig.DANGER)
    try:
        if interaction.response.is_done():
            await interaction.followup.send(embed=emb, ephemeral=True)
        else:
            await interaction.response.send_message(embed=emb, ephemeral=True)
    except discord.HTTPException:
        pass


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
        server_name=MjrmConfig.SERVER_NAME,
        member_count=member.guild.member_count or 1,
    )
    file = discord.File(fp=card_buffer, filename="welcome_mjrm.png")

    emb = MjrmConfig.embed(
        f"أهلاً وسهلاً بك في {MjrmConfig.SERVER_NAME}",
        (
            f"نورت السيرفر يا {member.mention}!\n"
            f"يسعدنا انضمامك، وأنت العضو رقم **{member.guild.member_count}**."
        ),
        MjrmConfig.PRIMARY,
    )
    emb.set_image(url="attachment://welcome_mjrm.png")

    await channel.send(content=f"أهلاً بك يا {member.mention}", embed=emb, file=file)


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
                    embed=MjrmConfig.embed(
                        "⛔ تنبيه",
                        "هذه الجولة ليست لك! ابدأ جولتك بأمر `/خمن`.",
                        MjrmConfig.DANGER,
                    ),
                    ephemeral=True,
                )
                return

            for item in self.children:
                item.disabled = True

            if chosen == self.secret_number:
                new_pts = db.add_points(interaction.user.id, 25, is_win=True)
                emb = MjrmConfig.embed(
                    "🎉 إجابة صحيحة!",
                    (
                        f"أحسنت يا {interaction.user.mention}!\n"
                        f"الرقم السري كان **{self.secret_number}**.\n\n"
                        "🪙 حصلت على **+25 نقطة**.\n"
                        f"📊 رصيدك الحالي: **{new_pts} نقطة**."
                    ),
                    MjrmConfig.SUCCESS,
                )
            else:
                emb = MjrmConfig.embed(
                    "💥 حظاً أوفر!",
                    (
                        f"اخترت **{chosen}**، لكن الرقم السري كان **{self.secret_number}**.\n"
                        "حاول مرة أخرى بأمر `/خمن`!"
                    ),
                    MjrmConfig.DANGER,
                )

            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return callback


@bot.event
async def on_member_join(member: discord.Member):
    channel = resolve_welcome_channel(member.guild)
    if channel is None:
        return
    try:
        await send_welcome_card(member, channel)
    except discord.HTTPException:
        pass


@bot.tree.command(name="مساعدة", description="عرض قائمة أوامر وهوية بوت Mjrm")
async def help_cmd(interaction: discord.Interaction):
    emb = MjrmConfig.embed(
        f"🎮 أهلاً بك في {MjrmConfig.NAME}",
        "بوت ألعاب عربي متكامل بقاعدة بيانات دائمة وذكاء اصطناعي وهوية MJRM العالمية.",
        MjrmConfig.PRIMARY,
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
            "`/ماراثون` — أسئلة متتالية جماعية حتى 12 جولة\n"
            "`/كذبة` — Fibbage Pro الكذبة المقنعة (خداع وتصويت)\n"
            "`/ايقاف` — إيقاف الماراثون أو الفعالية النشطة فوراً\n"
            "`/اين` — تخمين الأماكن والمعالم مستمر حتى `/ايقاف` (+45)\n"
            "`/صورة` — تحدي صور ومعالم/ظواهر مستمر حتى `/ايقاف` (+40)\n"
            "`/تحدي` — تحدي ثنائي 1v1 برهان سري\n"
            "`/سباق` — سباق سرعة جماعي (+40)\n"
            "`/مافيا` — بطولة Mafia Pro (مافيا، محقق، دكتور، مواطن + صور)"
        ),
        inline=False,
    )
    emb.add_field(
        name="💰 الاقتصاد والترتيب",
        value=(
            "`/يومي` — مكافأتك اليومية مع سلسلة أيام (Streak)\n"
            "`/تحويل` — تحويل نقاط إلى لاعب آخر\n"
            "`/رصيدي` — بطاقتك الكاملة (النقاط، اللقب، السلسلة)\n"
            "`/المتصدرين` — أفضل لاعبي السيرفر (أو الموسم)"
        ),
        inline=False,
    )
    emb.add_field(
        name="⚙️ الإدارة والنظام",
        value=(
            "`/حالة` — فحص سرعة البوت وإحصائياته الحية\n"
            "`/تعيين_الترحيب` — تحديد روم الترحيب\n"
            "`/تجربة_الترحيب` — معاينة بطاقة الترحيب\n"
            "`/تعديل_نقاط` — ضبط نقاط لاعب (إدارة)\n"
            "`/تصفير_الموسم` — بدء موسم جديد (إدارة)"
        ),
        inline=False,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="حالة", description="فحص سرعة الاستجابة وإحصائيات بوت Mjrm الحية")
async def status_cmd(interaction: discord.Interaction):
    ping_ms = round(bot.latency * 1000)
    emb = MjrmConfig.embed(
        f"📡 حالة نظام {MjrmConfig.NAME}",
        (
            f"**الموسم الحالي:** `{MjrmConfig.SEASON_NAME}`\n"
            f"**سرعة الاستجابة (Ping):** `{ping_ms}ms` ⚡\n"
            f"**السيرفرات المتصلة:** `{len(bot.guilds)}`\n"
            f"**الرومات النشطة حالياً:** `{len(ACTIVE_CHANNELS)}`\n"
            f"**بنك الماراثون:** `{len(MARATHON_BANK)}` سؤال\n"
            f"**بنك الأماكن:** `{len(WHERE_IS_BANK)}` مكان\n"
            f"**بنك الصور:** `{len(PHOTO_QUIZ_BANK)}` تحدٍ"
        ),
        MjrmConfig.SUCCESS if ping_ms < 250 else MjrmConfig.GOLD,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="يومي", description="استلم مكافأتك اليومية وزد سلسلة أيامك (Streak)")
async def daily_cmd(interaction: discord.Interaction):
    ok, val, streak, new_pts = db.claim_daily(interaction.user.id)
    if not ok:
        hours = val // 3600
        mins = (val % 3600) // 60
        emb = MjrmConfig.embed(
            "⏳ المكافأة غير جاهزة بعد",
            f"عد بعد **{hours} ساعة و{mins} دقيقة** لاستلام مكافأتك التالية.",
            MjrmConfig.GOLD,
        )
        await interaction.response.send_message(embed=emb, ephemeral=True)
        return

    emb = MjrmConfig.embed(
        "🎁 مكافأتك اليومية!",
        (
            f"أهلاً يا {interaction.user.mention}!\n"
            f"🪙 حصلت على: **+{val} نقطة**\n"
            f"🔥 سلسلة الأيام (Streak): **{streak}**\n"
            f"💳 رصيدك الحالي: **{new_pts} نقطة**"
        ),
        MjrmConfig.SUCCESS,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="تحويل", description="تحويل نقاط من رصيدك إلى لاعب آخر")
@app_commands.describe(member="اللاعب المستلم", amount="عدد النقاط المراد تحويلها")
async def transfer_cmd(
    interaction: discord.Interaction, member: discord.Member, amount: int
):
    if member.bot or member.id == interaction.user.id:
        await interaction.response.send_message(
            embed=MjrmConfig.embed("⚠️ خطأ", "اختر عضواً حقيقياً غير نفسك.", MjrmConfig.DANGER),
            ephemeral=True,
        )
        return
    if amount <= 0:
        await interaction.response.send_message(
            embed=MjrmConfig.embed("⚠️ خطأ", "المبلغ يجب أن يكون أكبر من 0.", MjrmConfig.DANGER),
            ephemeral=True,
        )
        return

    success = db.transfer_points(interaction.user.id, member.id, amount)
    if not success:
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "⚠️ رصيد غير كافٍ",
                f"رصيدك الحالي لا يكفي لتحويل **{amount}** نقطة.",
                MjrmConfig.DANGER,
            ),
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        embed=MjrmConfig.embed(
            "💸 تم التحويل بنجاح",
            f"قام {interaction.user.mention} بتحويل **{amount}** نقطة إلى {member.mention}!",
            MjrmConfig.SUCCESS,
        )
    )


@bot.tree.command(name="خمن", description="تحدي تخمين الرقم السري من 1 إلى 5")
async def guess_cmd(interaction: discord.Interaction):
    secret = random.randint(1, 5)
    emb = MjrmConfig.embed(
        "🎲 لعبة خمّن الرقم",
        f"{interaction.user.mention} اختر رقماً من **1 إلى 5** خلال **30 ثانية**!",
        MjrmConfig.PRIMARY,
    )
    await interaction.response.send_message(
        embed=emb, view=GuessView(interaction.user.id, secret)
    )


@bot.tree.command(name="حجر", description="لعبة حجر ورقة مقص ضد بوت Mjrm (+20 نقطة)")
async def rps_cmd(interaction: discord.Interaction):
    emb = MjrmConfig.embed(
        "✂️ حجر - ورقة - مقص",
        f"{interaction.user.mention} اختر حركتك خلال **30 ثانية**!",
        MjrmConfig.PRIMARY,
    )
    await interaction.response.send_message(embed=emb, view=RPSView(interaction.user.id, db))


@bot.tree.command(name="قنبلة", description="اختر السلك الصحيح لتفكيك القنبلة (+30 نقطة)")
async def bomb_cmd(interaction: discord.Interaction):
    emb = MjrmConfig.embed(
        "💣 تفكيك القنبلة",
        f"{interaction.user.mention} أمامك **4 أسلاك**، واحد فقط آمن! (25 ثانية)",
        MjrmConfig.DANGER,
    )
    await interaction.response.send_message(
        embed=emb, view=BombDefuseView(interaction.user.id, db)
    )


@bot.tree.command(name="سؤال_ذكي", description="سؤال متجدد بالذكاء الاصطناعي (+35 نقطة)")
async def ai_trivia_cmd(interaction: discord.Interaction):
    await interaction.response.defer()
    question = await generate_trivia_ai()
    if not question:
        question = random.choice(MARATHON_BANK)
    emb = MjrmConfig.embed(
        "🤖 تحدي الأسئلة الذكي",
        f"**{question['q']}**\n\nاختر الإجابة الصحيحة خلال **30 ثانية**.",
        MjrmConfig.PRIMARY,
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
            embed=MjrmConfig.embed(
                "⚠️ رهان غير صالح",
                f"يجب أن يكون رهانك بين **10** و**{current}** نقطة.",
                MjrmConfig.DANGER,
            ),
            ephemeral=True,
        )
        return

    multiplier = random.choices(
        [0.0, 0.5, 1.5, 2.0, 3.0], weights=[25, 20, 25, 20, 10]
    )[0]
    delta = int(bet * multiplier) - bet
    new_points = db.add_points(uid, delta, is_win=multiplier >= 1.5)

    color = MjrmConfig.SUCCESS if multiplier >= 1.5 else MjrmConfig.DANGER
    emb = MjrmConfig.embed(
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
@app_commands.describe(rounds="عدد الجولات (3 إلى 12، الافتراضي 8)")
async def marathon_cmd(interaction: discord.Interaction, rounds: int = 8):
    channel = interaction.channel
    if channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmConfig.embed("🔥 تم تجهيز الماراثون", "الجولة الأولى ستبدأ الآن!", MjrmConfig.SUCCESS),
        ephemeral=True,
    )
    asyncio.create_task(
        run_trivia_marathon(channel, bot, db, rounds=rounds, include_ai=True)
    )


@bot.tree.command(name="كذبة", description="لعبة Fibbage Pro (الكذبة المقنعة) الجماعية")
@app_commands.describe(rounds="عدد الجولات (2 إلى 10، الافتراضي 5)")
async def fibbage_cmd(interaction: discord.Interaction, rounds: int = 5):
    channel = interaction.channel
    if channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmConfig.embed(
            "🎭 تم تجهيز Fibbage Pro",
            "الجولة الأولى ستبدأ الآن! للإنهاء الفوري: `/ايقاف`.",
            MjrmConfig.SUCCESS,
        ),
        ephemeral=True,
    )
    asyncio.create_task(run_fibbage_game(channel, bot, db, rounds=rounds, use_ai=True))


@bot.tree.command(name="ايقاف", description="إيقاف الماراثون أو الفعالية الجماعية النشطة في الروم فوراً")
async def stop_game_cmd(interaction: discord.Interaction):
    channel = interaction.channel
    if channel is None:
        return
    ch_id = channel.id
    stopped = stop_channel_game(ch_id)
    print(f"🛑 /ايقاف ch={ch_id} stopped={stopped} active={sorted(ACTIVE_CHANNELS)} stops={sorted(STOP_REQUESTS)}")
    if stopped:
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "🛑 تم إيقاف الفعالية",
                "سيتم إنهاء الجولة الحالية وتحرير الروم وحفظ النقاط المكتسبة.",
                MjrmConfig.GOLD,
            )
        )
    else:
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "ℹ️ لا توجد فعالية",
                f"لا توجد لعبة جماعية نشطة حالياً في هذا الروم (`{ch_id}`).",
                MjrmConfig.DARK,
            ),
            ephemeral=True,
        )


@bot.tree.command(name="اين", description="تحدي تخمين الأماكن والمعالم مستمر حتى /ايقاف (+45)")
async def where_is_cmd(interaction: discord.Interaction):
    channel = interaction.channel
    if channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmConfig.embed("🗺️ جاري إعداد التحدي", "استعدوا للتلميح الأول! أوقفها بـ `/ايقاف`.", MjrmConfig.SUCCESS),
        ephemeral=True,
    )
    asyncio.create_task(run_where_is_game(channel, bot, db))


@bot.tree.command(name="صورة", description="تحدي صور ومعالم/ظواهر مستمر حتى /ايقاف (+40)")
async def photo_quiz_cmd(interaction: discord.Interaction):
    channel = interaction.channel
    if channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmConfig.embed("🖼️ جاري إطلاق التحدي", "أسرع إجابة في الشات تفوز! أوقفها بـ `/ايقاف`.", MjrmConfig.SUCCESS),
        ephemeral=True,
    )
    asyncio.create_task(run_photo_quiz(channel, bot, db))


@bot.tree.command(name="تحدي", description="تحدي لاعب آخر (1v1) في حجر ورقة مقص برهان نقاط")
@app_commands.describe(opponent="اللاعب الذي تريد تحديه", wager="نقاط الرهان (الافتراضي 20)")
async def duel_cmd(
    interaction: discord.Interaction, opponent: discord.Member, wager: int = 20
):
    if not isinstance(interaction.user, discord.Member):
        return
    if opponent.bot or opponent.id == interaction.user.id:
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "⚠️ اختيار غير صالح", "اختر لاعباً حقيقياً غير نفسك.", MjrmConfig.DANGER
            ),
            ephemeral=True,
        )
        return
    if wager < 10:
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "⚠️ رهان منخفض", "الحد الأدنى للرهان 10 نقاط.", MjrmConfig.DANGER
            ),
            ephemeral=True,
        )
        return
    if (
        db.get_points(interaction.user.id) < wager
        or db.get_points(opponent.id) < wager
    ):
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "⚠️ رصيد غير كافٍ",
                "يجب أن يملك كلا اللاعبين نقاطاً كافية.",
                MjrmConfig.DANGER,
            ),
            ephemeral=True,
        )
        return
    if interaction.user.id in ACTIVE_DUEL_USERS or opponent.id in ACTIVE_DUEL_USERS:
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "⚠️ تحدٍ نشط",
                "أحد اللاعبين مشارك في تحدٍ قائم بالفعل.",
                MjrmConfig.DANGER,
            ),
            ephemeral=True,
        )
        return

    ACTIVE_DUEL_USERS.add(interaction.user.id)
    ACTIVE_DUEL_USERS.add(opponent.id)
    view = DuelInviteView(interaction.user, opponent, wager, db)
    emb = MjrmConfig.embed(
        "⚔️ دعوة تحدٍ جماعي",
        (
            f"{interaction.user.mention} يتحدى {opponent.mention} على **{wager}** نقطة!\n"
            "لديك **60 ثانية** للقبول أو الرفض."
        ),
        MjrmConfig.PRIMARY,
    )
    await interaction.response.send_message(content=opponent.mention, embed=emb, view=view)


@bot.tree.command(name="سباق", description="إطلاق سباق سرعة جماعي في الروم (+40 نقطة للأسرع)")
async def speed_race_cmd(interaction: discord.Interaction):
    channel = interaction.channel
    if channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmConfig.embed(
            "⚡ تم إطلاق السباق", "استعدوا... السؤال سيظهر الآن!", MjrmConfig.SUCCESS
        ),
        ephemeral=True,
    )
    asyncio.create_task(run_speed_race(channel, bot, db))


@bot.tree.command(name="مافيا", description="بطولة Mafia Pro العالمية (4 أدوار + بطاقات صور MJRM)")
async def mafia_cmd(interaction: discord.Interaction):
    channel = interaction.channel
    if not isinstance(channel, discord.TextChannel):
        return
    await interaction.response.send_message(
        embed=MjrmConfig.embed("🕵️‍♂️ تم فتح لوبي Mafia Pro", "انضموا الآن!", MjrmConfig.SUCCESS),
        ephemeral=True,
    )
    asyncio.create_task(run_mafia_pro(channel, interaction.user.id, db))


@bot.tree.command(name="رصيدي", description="عرض بطاقتك الكاملة ونقاطك في بوت Mjrm")
async def balance_cmd(interaction: discord.Interaction):
    info = db.get_player(interaction.user.id)
    rank = MjrmConfig.rank_title(info["points"], info["wins"])
    emb = MjrmConfig.embed(
        "💳 بطاقة اللاعب",
        (
            f"**اللاعب:** {interaction.user.mention}\n"
            f"**اللقب:** {rank}\n"
            f"**النقاط الحالية:** `{info['points']}` 🪙\n"
            f"**نقاط الموسم:** `{info['season_points']}` 🏆\n"
            f"**الانتصارات:** `{info['wins']}` 🏅\n"
            f"**سلسلة الفوز / الأفضل:** `{info['win_streak']}` / `{info['best_streak']}` ⚡\n"
            f"**سلسلة الأيام:** `{info['streak']}` 🔥"
        ),
        MjrmConfig.GOLD,
        thumbnail=interaction.user.display_avatar.url,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="المتصدرين", description="عرض قائمة أعلى اللاعبين نقاطاً")
@app_commands.describe(season="اختر True لعرض ترتيب الموسم الحالي")
async def leaderboard_cmd(interaction: discord.Interaction, season: bool = False):
    top = db.top_players(limit=10, season=season)
    if not top:
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "🏆 لوحة المتصدرين", "لا يوجد نقاط مسجلة بعد.", MjrmConfig.DARK
            )
        )
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for idx, (uid, pts, wins) in enumerate(top):
        badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
        lines.append(f"{badge} <@{uid}> — **{pts}** نقطة ({wins} فوز)")

    label = f"متصدرو {MjrmConfig.SEASON_NAME}" if season else f"متصدرو {MjrmConfig.NAME}"
    emb = MjrmConfig.embed(f"🏆 {label}", "\n".join(lines), MjrmConfig.GOLD)
    await interaction.response.send_message(embed=emb)


@bot.tree.command(
    name="تعيين_الترحيب", description="تحديد قسم/روم الترحيب في السيرفر (للإدارة فقط)"
)
@app_commands.checks.has_permissions(administrator=True)
async def set_welcome_channel(
    interaction: discord.Interaction, channel: discord.TextChannel
):
    if interaction.guild is None:
        return
    db.set_welcome_channel(interaction.guild.id, channel.id)
    emb = MjrmConfig.embed(
        "✅ تم تحديد قناة الترحيب",
        f"سيتم إرسال بطاقات الترحيب تلقائياً في {channel.mention}",
        MjrmConfig.SUCCESS,
    )
    await interaction.response.send_message(embed=emb, ephemeral=True)


@bot.tree.command(
    name="تجربة_الترحيب", description="إرسال بطاقة ترحيب تجريبية لمعاينة الشكل فوراً"
)
@app_commands.checks.has_permissions(administrator=True)
async def test_welcome_cmd(interaction: discord.Interaction):
    if interaction.guild is None or not isinstance(interaction.user, discord.Member):
        return
    channel = resolve_welcome_channel(interaction.guild)
    if channel is None:
        await interaction.response.send_message(
            embed=MjrmConfig.embed(
                "⚠️ لا توجد قناة ترحيب",
                "استخدم `/تعيين_الترحيب` أولاً أو أنشئ قناة باسم `ترحيب` أو `welcome`.",
                MjrmConfig.DANGER,
            ),
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    await send_welcome_card(interaction.user, channel)
    await interaction.followup.send(
        embed=MjrmConfig.embed(
            "✅ تم الإرسال",
            f"تمت معاينة بطاقة الترحيب في {channel.mention}.",
            MjrmConfig.SUCCESS,
        ),
        ephemeral=True,
    )


@bot.tree.command(
    name="تعديل_نقاط", description="تعيين نقاط لاعب مباشرة (للإدارة فقط)"
)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(member="العضو", points="الرصيد الجديد")
async def set_points_cmd(
    interaction: discord.Interaction, member: discord.Member, points: int
):
    db.set_points(member.id, points, admin_id=interaction.user.id)
    await interaction.response.send_message(
        embed=MjrmConfig.embed(
            "✅ تم التحديث",
            f"رصيد {member.mention} أصبح **{max(0, points)}** نقطة.",
            MjrmConfig.SUCCESS,
        ),
        ephemeral=True,
    )


@bot.tree.command(
    name="تصفير_الموسم", description="تصفير نقاط الموسم الحالي لبدء موسم جديد (للإدارة فقط)"
)
@app_commands.checks.has_permissions(administrator=True)
async def reset_season_cmd(interaction: discord.Interaction):
    db.reset_season(admin_id=interaction.user.id)
    await interaction.response.send_message(
        embed=MjrmConfig.embed(
            "🏆 تم بدء موسم جديد",
            f"تم تصفير نقاط **{MjrmConfig.SEASON_NAME}** بنجاح مع بقاء الأرصدة الدائمة.",
            MjrmConfig.GOLD,
        ),
        ephemeral=True,
    )


if __name__ == "__main__":
    if not TOKEN:
        raise ValueError("❌ تأكد من إضافة DISCORD_TOKEN في متغيرات البيئة.")
    bot.run(TOKEN)