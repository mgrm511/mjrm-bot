import asyncio
import random
import discord
from config import MjrmTheme
from database import Database

MARATHON_BANK = [
    {
        "category": "🌍 جغرافيا عالمية",
        "q": "ما هي الدولة التي تمتلك أكبر عدد من الجزر في العالم؟",
        "options": ["إندونيسيا", "السويد", "الفلبين", "اليابان"],
        "answer": 1,
    },
    {
        "category": "🏛️ تاريخ وثقافة",
        "q": "في أي مدينة تقع مكتبة الإسكندرية التاريخية؟",
        "options": ["القاهرة", "الإسكندرية", "دمشق", "قرطاج"],
        "answer": 1,
    },
    {
        "category": "🔬 علوم",
        "q": "ما العنصر الكيميائي الذي رمزه Au؟",
        "options": ["الفضة", "الألمنيوم", "الذهب", "الأرجون"],
        "answer": 2,
    },
    {
        "category": "🎮 ألعاب وتقنية",
        "q": "ما اسم المحرك الرسومي الشهير من شركة Epic Games؟",
        "options": ["Unity", "Unreal Engine", "Godot", "CryEngine"],
        "answer": 1,
    },
    {
        "category": "🎭 فنون وأدب",
        "q": "من هو مؤلف رواية «مئة عام من العزلة»؟",
        "options": ["خورخي لويس بورخس", "غابرييل غارسيا ماركيز", "بابلو نيرودا", "إيزابيل الليندي"],
        "answer": 1,
    },
    {
        "category": "🌌 فضاء",
        "q": "أي كوكب يُعرف بالكوكب الأحمر؟",
        "options": ["زحل", "المريخ", "عطارد", "الزهرة"],
        "answer": 1,
    },
]

WHERE_IS_BANK = [
    {
        "clues": [
            "تلميح 1: تقع في قارة آسيا وتُعد من أقدم المدن المأهولة.",
            "تلميح 2: تشتهر بـ «البتراء» المنحوتة في الصخر الوردي.",
        ],
        "answers": ["الاردن", "الأردن", "jordan", "البتراء"],
        "display": "الأردن (البتراء)",
        "image_url": None,
    },
    {
        "clues": [
            "تلميح 1: مدينة أوروبية تقسمها قناة مائية وتشتهر بالجندول.",
            "تلميح 2: تُلقب بعروس البحر الأدرياتيكي في إيطاليا.",
        ],
        "answers": ["البندقية", "فينيسيا", "venice", "إيطاليا", "ايطاليا"],
        "display": "البندقية / فينيسيا (إيطاليا)",
        "image_url": None,
    },
    {
        "clues": [
            "تلميح 1: معلم هندسي شهير في باريس بُني لمعرض عالمي عام 1889.",
            "تلميح 2: يرتفع لأكثر من 300 متر ويطل على نهر السين.",
        ],
        "answers": ["برج ايفل", "برج إيفل", "ايفل", "eiffel", "باريس"],
        "display": "برج إيفل (باريس)",
        "image_url": None,
    },
    {
        "clues": [
            "تلميح 1: واحة ومضيق بحري عربي يربط الخليج العربي بخليج عمان.",
            "تلميح 2: يمر به جزء كبير من تجارة الطاقة العالمية.",
        ],
        "answers": ["هرمز", "مضيق هرمز", "hormuz"],
        "display": "مضيق هرمز",
        "image_url": None,
    },
]

PHOTO_QUIZ_BANK = [
    {
        "title": "🖼️ تحدي الصور — معلم عالمي",
        "hint": "أعجوبة معمارية قديمة في الجيزة بمصر — ما اسمها؟",
        "answers": ["الاهرامات", "الأهرامات", "اهرامات الجيزة", "أهرامات الجيزة", "pyramids"],
        "display": "أهرامات الجيزة",
        "image_url": None,
    },
    {
        "title": "🖼️ تحدي الصور — ظاهرة طبيعية",
        "hint": "أضواء ملونة تظهر في السماء القطبية ليلاً — ما اسمها؟",
        "answers": ["الشفق القطبي", "الاورورا", "الأورورا", "aurora"],
        "display": "الشفق القطبي (Aurora)",
        "image_url": None,
    },
    {
        "title": "🖼️ تحدي الصور — تقنية",
        "hint": "شبكة لا مركزية تُستخدم لحفظ السجلات والعملات الرقمية — ما اسمها؟",
        "answers": ["بلوكتشين", "بلوك تشين", "blockchain"],
        "display": "البلوكتشين (Blockchain)",
        "image_url": None,
    },
]


class MarathonRoundView(discord.ui.View):
    def __init__(self, question: dict, scores: dict[int, int], round_num: int, total_rounds: int):
        super().__init__(timeout=18)
        self.question = question
        self.scores = scores
        self.round_num = round_num
        self.total_rounds = total_rounds
        self.answered_users: set[int] = set()
        self.first_correct_id: int | None = None

        for idx, opt in enumerate(question["options"]):
            btn = discord.ui.Button(label=opt[:80], style=discord.ButtonStyle.primary)
            btn.callback = self._make_cb(idx)
            self.add_item(btn)

    def _make_cb(self, idx: int):
        async def cb(interaction: discord.Interaction):
            uid = interaction.user.id
            if uid in self.answered_users:
                await interaction.response.send_message("لقد أجبت في هذه الجولة بالفعل.", ephemeral=True)
                return
            self.answered_users.add(uid)

            if idx == self.question["answer"]:
                bonus = 25 if self.first_correct_id is None else 10
                if self.first_correct_id is None:
                    self.first_correct_id = uid
                self.scores[uid] = self.scores.get(uid, 0) + bonus
                await interaction.response.send_message(
                    f"✅ إجابة صحيحة! **+{bonus}** نقاط في الماراثون.", ephemeral=True
                )
            else:
                await interaction.response.send_message("❌ إجابة خاطئة.", ephemeral=True)

        return cb


async def run_trivia_marathon(
    channel: discord.abc.Messageable,
    bot: discord.Client,
    db: Database,
    rounds: int = 5,
):
    rounds = max(3, min(rounds, len(MARATHON_BANK)))
    pool = random.sample(MARATHON_BANK, k=rounds)
    session_scores: dict[int, int] = {}

    await channel.send(
        embed=MjrmTheme.embed(
            "🔥 انطلق ماراثون الأسئلة الجماعي!",
            f"عدد الجولات: **{rounds}** • الأسرع يحصل على **+25** نقطة، وكل إجابة صحيحة **+10**.",
            MjrmTheme.PRIMARY,
        )
    )

    for i, q in enumerate(pool, start=1):
        emb = MjrmTheme.embed(
            f"🧠 الجولة {i}/{rounds} — {q['category']}",
            f"**{q['q']}**\n\nلديك **18 ثانية** للاختيار من الأزرار!",
            MjrmTheme.GOLD,
        )
        view = MarathonRoundView(q, session_scores, i, rounds)
        msg = await channel.send(embed=emb, view=view)
        await asyncio.sleep(18)

        for item in view.children:
            item.disabled = True
        correct_txt = q["options"][q["answer"]]
        try:
            await msg.edit(
                embed=MjrmTheme.embed(
                    f"⏱️ انتهت الجولة {i}",
                    f"الإجابة الصحيحة: **{correct_txt}**",
                    MjrmTheme.DARK,
                ),
                view=view,
            )
        except discord.HTTPException:
            pass

    if not session_scores:
        await channel.send(embed=MjrmTheme.embed("🏁 انتهى الماراثون", "لم يسجل أحد نقاطاً هذه المرة.", MjrmTheme.DARK))
        return

    ranked = sorted(session_scores.items(), key=lambda x: x[1], reverse=True)
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for idx, (uid, pts) in enumerate(ranked[:10]):
        db.add_points(uid, pts, is_win=(idx == 0))
        badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
        lines.append(f"{badge} <@{uid}> — **{pts}** نقطة (أُضيفت لرصيده)")

    await channel.send(
        embed=MjrmTheme.embed(
            f"🏆 نتائج ماراثون {MjrmTheme.NAME}",
            "\n".join(lines),
            MjrmTheme.SUCCESS,
        )
    )


async def run_where_is_game(channel: discord.abc.Messageable, bot: discord.Client, db: Database):
    item = random.choice(WHERE_IS_BANK)
    emb = MjrmTheme.embed(
        "🗺️ لعبة «خمّن أين؟»",
        f"{item['clues'][0]}\n\nاكتب اسم المكان في الشات خلال **25 ثانية** (الجائزة: **+45** نقطة).",
        MjrmTheme.PRIMARY,
    )
    if item.get("image_url"):
        emb.set_image(url=item["image_url"])
    await channel.send(embed=emb)

    accepted = {a.strip().lower() for a in item["answers"]}

    def check(m: discord.Message) -> bool:
        if m.author.bot or m.channel != channel:
            return False
        guess = m.content.strip().lower()
        return guess in accepted or any(ans in guess for ans in accepted if len(ans) >= 4)

    hint_task = asyncio.create_task(_send_second_clue_after(channel, item["clues"][1], delay=12))
    try:
        winner_msg = await bot.wait_for("message", timeout=25.0, check=check)
    except asyncio.TimeoutError:
        await channel.send(
            embed=MjrmTheme.embed("⌛ انتهى الوقت!", f"المكان الصحيح كان: **{item['display']}**.", MjrmTheme.DARK)
        )
        return
    finally:
        if not hint_task.done():
            hint_task.cancel()

    new_pts = db.add_points(winner_msg.author.id, 45, is_win=True)
    await channel.send(
        embed=MjrmTheme.embed(
            "🧭 إجابة خارقة!",
            f"الفائز هو {winner_msg.author.mention}!\nالمكان: **{item['display']}**\n🪙 **+45** (الرصيد: **{new_pts}**).",
            MjrmTheme.SUCCESS,
        )
    )


async def _send_second_clue_after(channel: discord.abc.Messageable, clue: str, delay: float):
    try:
        await asyncio.sleep(delay)
        await channel.send(embed=MjrmTheme.embed("💡 تلميح إضافي", clue, MjrmTheme.GOLD))
    except asyncio.CancelledError:
        pass


async def run_photo_quiz(channel: discord.abc.Messageable, bot: discord.Client, db: Database):
    item = random.choice(PHOTO_QUIZ_BANK)
    emb = MjrmTheme.embed(
        item["title"],
        f"{item['hint']}\n\nأول إجابة صحيحة تكسب **+40** نقطة (20 ثانية).",
        MjrmTheme.PRIMARY,
    )
    if item.get("image_url"):
        emb.set_image(url=item["image_url"])
    await channel.send(embed=emb)

    accepted = {a.strip().lower() for a in item["answers"]}

    def check(m: discord.Message) -> bool:
        if m.author.bot or m.channel != channel:
            return False
        guess = m.content.strip().lower()
        return guess in accepted or any(ans in guess for ans in accepted if len(ans) >= 4)

    try:
        winner_msg = await bot.wait_for("message", timeout=20.0, check=check)
    except asyncio.TimeoutError:
        await channel.send(embed=MjrmTheme.embed("⏰ انتهى الوقت", f"الإجابة: **{item['display']}**.", MjrmTheme.DARK))
        return

    new_pts = db.add_points(winner_msg.author.id, 40, is_win=True)
    await channel.send(
        embed=MjrmTheme.embed(
            "📸 أسرع عين!",
            f"الفائز: {winner_msg.author.mention} — **{item['display']}**\n🪙 **+40** (الرصيد: **{new_pts}**).",
            MjrmTheme.SUCCESS,
        )
    )