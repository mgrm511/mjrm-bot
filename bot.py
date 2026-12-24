import asyncio
import os
import random
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from ai_engine import generate_trivia_ai
from arena_games import (
    ACTIVE_CHANNELS,
    MARATHON_BANK,
    PHOTO_QUIZ_BANK,
    WHERE_IS_BANK,
    run_photo_quiz,
    run_trivia_marathon,
    run_where_is_game,
    stop_channel_game,
)
from config import MjrmTheme
from database import Database
from games import BombDefuseView, RPSView, TriviaView
from multiplayer_games import (
    ACTIVE_DUEL_USERS,
    DuelInviteView,
    MafiaGameView,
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
        await self.tree.sync()
        print(f"✅ تم تشغيل ومزامنة أوامر {MjrmTheme.NAME} بنجاح!")

    async def on_ready(self):
        await self.change_presence(
            activity=discord.Game(name="🎮 /مساعدة | MJRM Server")
        )
        print(f"🟢 متصل باسم: {self.user} | Ping: {round(self.latency * 1000)}ms")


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

    emb = MjrmTheme.embed("⛔ تنبيه النظام", msg, MjrmTheme.DANGER)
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
        server_name="MJRM Server",
        member_count=member.guild.member_count or 1,
    )
    file = discord.File(fp=card_buffer, filename="welcome_mjrm.png")

    emb = MjrmTheme.embed(
        "🎉 أهلاً وسهلاً في MJRM Server!",
        (
            f"نورت السيرفر يا {member.mention}!\n"
            f"أنت العضو رقم **{member.guild.member_count}** في مجتمعنا.\n\n"
            "🎮 ابدأ اللعب الآن باستخدام أمر `/مساعدة` أو استلم مكافأتك عبر `/يومي`!"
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
    try:
        await send_welcome_card(member, channel)
    except discord.HTTPException:
        pass


@bot.tree.command(name="مساعدة", description="عرض قائمة أوامر وهوية بوت Mjrm")
async def help_cmd(interaction: discord.Interaction):
    emb = MjrmTheme.embed(
        f"🎮 أهلاً بك في {MjrmTheme.NAME}",
        "بوت ألعاب عربي متكامل بقاعدة بيانات دائمة وذكاء اصطناعي وهوية MJRM العالمية.",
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
            "`/ماراثون` — أسئلة متتالية جماعية حتى 12 جولة\n"
            "`/ايقاف` — إيقاف الماراثون أو الفعالية النشطة فوراً\n"
            "`/اين` — تخمين الأماكن والمعالم مستمر حتى `/ايقاف` (+45)\n"
            "`/صورة` — تحدي صور ومعالم/ظواهر مستمر حتى `/ايقاف` (+40)\n"
            "`/تحدي` — تحدي ثنائي 1v1 برهان سري\n"
            "`/سباق` — سباق سرعة جماعي (+40)\n"
            "`/مافيا` — مافيا كاملة بالأدوار والتصويت"
        ),
        inline=False,
    )
    emb.add_field(
        name="💰 الاقتصاد والترتيب",
        value=(
            "`/يومي` — مكافأتك اليومية مع سلسلة أيام (Streak)\n"
            "`/تحويل` — تحويل نقاط إلى لاعب آخر\n"
            "`/رصيدي` — بطاقتك الكاملة (النقاط، الفوز، السلسلة)\n"
            "`/المتصدرين` — أفضل لاعبي السيرفر"
        ),
        inline=False,
    )
    emb.add_field(
        name="⚙️ الإدارة والنظام",
        value=(
            "`/حالة` — فحص سرعة البوت وإحصائياته الحية\n"
            "`/تعيين_الترحيب` — تحديد روم الترحيب\n"
            "`/تجربة_الترحيب` — معاينة بطاقة الترحيب\n"
            "`/تعديل_نقاط` — ضبط نقاط لاعب (إدارة)"
        ),
        inline=False,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="حالة", description="فحص سرعة الاستجابة وإحصائيات بوت Mjrm الحية")
async def status_cmd(interaction: discord.Interaction):
    ping_ms = round(bot.latency * 1000)
    emb = MjrmTheme.embed(
        f"📡 حالة نظام {MjrmTheme.NAME}",
        (
            f"**سرعة الاستجابة (Ping):** `{ping_ms}ms` ⚡\n"
            f"**السيرفرات المتصلة:** `{len(bot.guilds)}`\n"
            f"**الرومات النشطة حالياً:** `{len(ACTIVE_CHANNELS)}`\n"
            f"**بنك الماراثون:** `{len(MARATHON_BANK)}` سؤال\n"
            f"**بنك الأماكن:** `{len(WHERE_IS_BANK)}` مكان\n"
            f"**بنك الصور:** `{len(PHOTO_QUIZ_BANK)}` تحدٍ"
        ),
        MjrmTheme.SUCCESS if ping_ms < 250 else MjrmTheme.GOLD,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="يومي", description="استلم مكافأتك اليومية وزد سلسلة أيامك (Streak)")
async def daily_cmd(interaction: discord.Interaction):
    ok, val, streak, new_pts = db.claim_daily(interaction.user.id)
    if not ok:
        hours = val // 3600
        mins = (val % 3600) // 60
        emb = MjrmTheme.embed(
            "⏳ المكافأة غير جاهزة بعد",
            f"عد بعد **{hours} ساعة و{mins} دقيقة** لاستلام مكافأتك التالية.",
            MjrmTheme.GOLD,
        )
        await interaction.response.send_message(embed=emb, ephemeral=True)
        return

    emb = MjrmTheme.embed(
        "🎁 مكافأتك اليومية!",
        (
            f"أهلاً يا {interaction.user.mention}!\n"
            f"🪙 حصلت على: **+{val} نقطة**\n"
            f"🔥 سلسلة الأيام (Streak): **{streak}**\n"
            f"💳 رصيدك الحالي: **{new_pts} نقطة**"
        ),
        MjrmTheme.SUCCESS,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="تحويل", description="تحويل نقاط من رصيدك إلى لاعب آخر")
@app_commands.describe(member="اللاعب المستلم", amount="عدد النقاط المراد تحويلها")
async def transfer_cmd(
    interaction: discord.Interaction, member: discord.Member, amount: int
):
    if member.bot or member.id == interaction.user.id:
        await interaction.response.send_message(
            embed=MjrmTheme.embed("⚠️ خطأ", "اختر عضواً حقيقياً غير نفسك.", MjrmTheme.DANGER),
            ephemeral=True,
        )
        return
    if amount <= 0:
        await interaction.response.send_message(
            embed=MjrmTheme.embed("⚠️ خطأ", "المبلغ يجب أن يكون أكبر من 0.", MjrmTheme.DANGER),
            ephemeral=True,
        )
        return

    success = db.transfer_points(interaction.user.id, member.id, amount)
    if not success:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "⚠️ رصيد غير كافٍ",
                f"رصيدك الحالي لا يكفي لتحويل **{amount}** نقطة.",
                MjrmTheme.DANGER,
            ),
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        embed=MjrmTheme.embed(
            "💸 تم التحويل بنجاح",
            f"قام {interaction.user.mention} بتحويل **{amount}** نقطة إلى {member.mention}!",
            MjrmTheme.SUCCESS,
        )
    )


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
    if not question:
        question = random.choice(MARATHON_BANK)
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
@app_commands.describe(rounds="عدد الجولات (3 إلى 12، الافتراضي 8)")
async def marathon_cmd(interaction: discord.Interaction, rounds: int = 8):
    if interaction.channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmTheme.embed("🔥 تم تجهيز الماراثون", "الجولة الأولى ستبدأ الآن!", MjrmTheme.SUCCESS),
        ephemeral=True,
    )
    asyncio.create_task(
        run_trivia_marathon(interaction.channel, bot, db, rounds=rounds, include_ai=True)
    )


@bot.tree.command(name="ايقاف", description="إيقاف الماراثون أو الفعالية الجماعية النشطة في الروم فوراً")
async def stop_game_cmd(interaction: discord.Interaction):
    if interaction.channel is None:
        return
    stopped = stop_channel_game(interaction.channel.id)
    if stopped:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "🛑 تم إيقاف الفعالية",
                "سيتم إنهاء الجولة الحالية وتحرير الروم وحفظ النقاط المكتسبة.",
                MjrmTheme.GOLD,
            )
        )
    else:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "ℹ️ لا توجد فعالية",
                "لا توجد لعبة جماعية نشطة حالياً في هذا الروم.",
                MjrmTheme.DARK,
            ),
            ephemeral=True,
        )


@bot.tree.command(name="اين", description="تحدي تخمين الأماكن والمعالم مستمر حتى /ايقاف (+45)")
async def where_is_cmd(interaction: discord.Interaction):
    if interaction.channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmTheme.embed("🗺️ جاري إعداد التحدي", "استعدوا للتلميح الأول! أوقفها بـ `/ايقاف`.", MjrmTheme.SUCCESS),
        ephemeral=True,
    )
    asyncio.create_task(run_where_is_game(interaction.channel, bot, db))


@bot.tree.command(name="صورة", description="تحدي صور ومعالم/ظواهر مستمر حتى /ايقاف (+40)")
async def photo_quiz_cmd(interaction: discord.Interaction):
    if interaction.channel is None:
        return
    await interaction.response.send_message(
        embed=MjrmTheme.embed("🖼️ جاري إطلاق التحدي", "أسرع إجابة في الشات تفوز! أوقفها بـ `/ايقاف`.", MjrmTheme.SUCCESS),
        ephemeral=True,
    )
    asyncio.create_task(run_photo_quiz(interaction.channel, bot, db))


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
    if interaction.user.id in ACTIVE_DUEL_USERS or opponent.id in ACTIVE_DUEL_USERS:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "⚠️ تحدٍ نشط",
                "أحد اللاعبين مشارك في تحدٍ قائم بالفعل.",
                MjrmTheme.DANGER,
            ),
            ephemeral=True,
        )
        return

    ACTIVE_DUEL_USERS.add(interaction.user.id)
    ACTIVE_DUEL_USERS.add(opponent.id)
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
    asyncio.create_task(run_speed_race(interaction.channel, bot, db))


@bot.tree.command(name="مافيا", description="فتح لوبي لعبة مافيا جماعية كاملة")
async def mafia_cmd(interaction: discord.Interaction):
    view = MafiaGameView(interaction.user.id, db)
    await interaction.response.send_message(embed=view.lobby_embed(), view=view)
    view.message = await interaction.original_response()


@bot.tree.command(name="رصيدي", description="عرض بطاقتك الكاملة ونقاطك في بوت Mjrm")
async def balance_cmd(interaction: discord.Interaction):
    info = db.get_player(interaction.user.id)
    emb = MjrmTheme.embed(
        "💳 بطاقة اللاعب",
        (
            f"**اللاعب:** {interaction.user.mention}\n"
            f"**النقاط الحالية:** `{info['points']}` 🪙\n"
            f"**الانتصارات:** `{info['wins']}` 🏅\n"
            f"**سلسلة الأيام:** `{info['streak']}` 🔥"
        ),
        MjrmTheme.GOLD,
        thumbnail=interaction.user.display_avatar.url,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="المتصدرين", description="عرض قائمة أعلى اللاعبين نقاطاً")
async def leaderboard_cmd(interaction: discord.Interaction):
    top = db.top_players(limit=10)
    if not top:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "🏆 لوحة المتصدرين", "لا يوجد نقاط مسجلة بعد.", MjrmTheme.DARK
            )
        )
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for idx, (uid, pts, wins) in enumerate(top):
        badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
        lines.append(f"{badge} <@{uid}> — **{pts}** نقطة ({wins} فوز)")

    emb = MjrmTheme.embed(
        f"🏆 متصدرو {MjrmTheme.NAME}", "\n".join(lines), MjrmTheme.GOLD
    )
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
    emb = MjrmTheme.embed(
        "✅ تم تحديد قناة الترحيب",
        f"سيتم إرسال بطاقات الترحيب تلقائياً في {channel.mention}",
        MjrmTheme.SUCCESS,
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
            embed=MjrmTheme.embed(
                "⚠️ لا توجد قناة ترحيب",
                "استخدم `/تعيين_الترحيب` أولاً أو أنشئ قناة باسم `ترحيب` أو `welcome`.",
                MjrmTheme.DANGER,
            ),
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    await send_welcome_card(interaction.user, channel)
    await interaction.followup.send(
        embed=MjrmTheme.embed(
            "✅ تم الإرسال",
            f"تمت معاينة بطاقة الترحيب في {channel.mention}.",
            MjrmTheme.SUCCESS,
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
    db.set_points(member.id, points)
    await interaction.response.send_message(
        embed=MjrmTheme.embed(
            "✅ تم التحديث",
            f"رصيد {member.mention} أصبح **{max(0, points)}** نقطة.",
            MjrmTheme.SUCCESS,
        ),
        ephemeral=True,
    )


if __name__ == "__main__":
    if not TOKEN:
        raise ValueError("❌ تأكد من إضافة DISCORD_TOKEN في متغيرات البيئة.")
    bot.run(TOKEN)