import asyncio
import random
import discord
from ai_engine import generate_trivia_ai
from config import MjrmTheme
from database import Database

# قفل القنوات لمنع تداخل لعبتين جماعيتين في نفس الروم
ACTIVE_CHANNELS: set[int] = set()

# تتبع الأسئلة المستخدمة في الجلسات لتقليل التكرار
USED_MARATHON_IDS: set[int] = set()
USED_WHERE_IDS: set[int] = set()
USED_PHOTO_IDS: set[int] = set()

MARATHON_BANK = [
    {"category": "🌍 جغرافيا", "q": "ما هي الدولة التي تمتلك أكبر عدد من الجزر في العالم؟", "options": ["إندونيسيا", "السويد", "الفلبين", "اليابان"], "answer": 1},
    {"category": "🌍 جغرافيا", "q": "ما هو أطول نهر في قارة أفريقيا؟", "options": ["الكونغو", "النيجر", "النيل", "زامبيزي"], "answer": 2},
    {"category": "🌍 جغرافيا", "q": "ما هي أصغر دولة في العالم من حيث المساحة؟", "options": ["موناكو", "الفاتيكان", "سان مارينو", "ليختنشتاين"], "answer": 1},
    {"category": "🌍 جغرافيا", "q": "أي مضيق يفصل آسيا عن أمريكا الشمالية؟", "options": ["جبل طارق", "هرمز", "بيرينغ", "ملقا"], "answer": 2},
    {"category": "🏛️ تاريخ", "q": "في أي مدينة تقع مكتبة الإسكندرية التاريخية؟", "options": ["القاهرة", "الإسكندرية", "دمشق", "قرطاج"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "في أي عام هبط الإنسان لأول مرة على سطح القمر؟", "options": ["1965", "1969", "1972", "1975"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "من هو مؤسس علم الجبر؟", "options": ["ابن سينا", "الخوارزمي", "البيروني", "الكندي"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "ما هي الحضارة التي بنت مدينة ماتشو بيتشو؟", "options": ["المايا", "الأزتيك", "الإنكا", "الفراعنة"], "answer": 2},
    {"category": "🔬 علوم", "q": "ما العنصر الكيميائي الذي رمزه Au؟", "options": ["الفضة", "الألمنيوم", "الذهب", "الأرجون"], "answer": 2},
    {"category": "🔬 علوم", "q": "ما الغاز الأكثر وفرة في الغلاف الجوي للأرض؟", "options": ["الأكسجين", "ثاني أكسيد الكربون", "النيتروجين", "الهيليوم"], "answer": 2},
    {"category": "🔬 علوم", "q": "كم عدد عظام جسم الإنسان البالغ تقريباً؟", "options": ["186", "206", "226", "246"], "answer": 1},
    {"category": "🔬 علوم", "q": "ما سرعة الضوء تقريباً في الفراغ؟", "options": ["150 ألف كم/ث", "300 ألف كم/ث", "500 ألف كم/ث", "30 ألف كم/ث"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما اسم المحرك الرسومي الشهير من Epic Games؟", "options": ["Unity", "Unreal Engine", "Godot", "CryEngine"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "في أي لعبة ظهرت شخصية Master Chief؟", "options": ["Gears of War", "Halo", "Destiny", "Doom"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما اسم الخريطة الكلاسيكية الأشهر في Counter-Strike؟", "options": ["Mirage", "Dust II", "Inferno", "Nuke"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما الشركة المطورة لسلسلة Zelda؟", "options": ["Sony", "Sega", "Nintendo", "Capcom"], "answer": 2},
    {"category": "💻 تقنية", "q": "ماذا تعني اختصاراً عبارة HTTP؟", "options": ["HyperText Transfer Protocol", "High Transfer Text Process", "Host Terminal Transfer Path", "Hyperlink Tool Protocol"], "answer": 0},
    {"category": "💻 تقنية", "q": "أي لغة برمجة تُعرف بشعار الثعبان؟", "options": ["Rust", "Python", "Go", "Swift"], "answer": 1},
    {"category": "💻 تقنية", "q": "ما قاعدة البيانات العلائقية الأشهر مفتوحة المصدر؟", "options": ["MongoDB", "Redis", "PostgreSQL", "Cassandra"], "answer": 2},
    {"category": "🎭 أدب وفنون", "q": "من مؤلف رواية «مئة عام من العزلة»؟", "options": ["بورخس", "غابرييل غارسيا ماركيز", "نيرودا", "إيزابيل الليندي"], "answer": 1},
    {"category": "🎭 أدب وفنون", "q": "من رسم لوحة «ليلة النجوم»؟", "options": ["بيكاسو", "فان غوخ", "مونيه", "دافنشي"], "answer": 1},
    {"category": "🌌 فضاء", "q": "أي كوكب يُعرف بالكوكب الأحمر؟", "options": ["زحل", "المريخ", "عطارد", "الزهرة"], "answer": 1},
    {"category": "🌌 فضاء", "q": "كم يستغرق ضوء الشمس للوصول إلى الأرض تقريباً؟", "options": ["8 ثوانٍ", "8 دقائق", "8 ساعات", "8 أيام"], "answer": 1},
    {"category": "⚽ رياضة", "q": "أي منتخب فاز بكأس العالم 2022؟", "options": ["فرنسا", "البرازيل", "الأرجنتين", "ألمانيا"], "answer": 2},
    {"category": "⚽ رياضة", "q": "كم عدد لاعبي فريق كرة السلة داخل الملعب؟", "options": ["5", "6", "7", "8"], "answer": 0},
    {"category": "🌐 اقتصاد", "q": "ما عملة اليابان الرسمية؟", "options": ["الوون", "الين", "اليوان", "الدولار"], "answer": 1},
    {"category": "🌐 اقتصاد", "q": "ما عملة سويسرا الرسمية؟", "options": ["اليورو", "الفرنك السويسري", "الكرونة", "الجنيه"], "answer": 1},
    {"category": "🦁 طبيعة", "q": "ما أسرع حيوان بري في العالم؟", "options": ["الأسد", "الفهد", "الغزال", "النمر"], "answer": 1},
    {"category": "🦁 طبيعة", "q": "أي حيوان بحري يُعد الأذكى في اختبار المرآة؟", "options": ["القرش", "الدلفين", "قنديل البحر", "السلحفاة"], "answer": 1},
    {"category": "🧠 ألغاز", "q": "ما العدد الأولي الوحيد الزوجي؟", "options": ["0", "1", "2", "4"], "answer": 2},
]

WHERE_IS_BANK = [
    {"clues": ["تلميح 1: تقع في آسيا وتشتهر بالبتراء الوردية.", "تلميح 2: من عجائب الدنيا السبع الجديدة."], "answers": ["الاردن", "الأردن", "jordan", "البتراء"], "display": "الأردن (البتراء)", "image_url": None},
    {"clues": ["تلميح 1: مدينة إيطالية مبنية على قنوات مائية.", "تلميح 2: تشتهر بقوارب الجندول."], "answers": ["البندقية", "فينيسيا", "venice", "إيطاليا", "ايطاليا"], "display": "البندقية / فينيسيا", "image_url": None},
    {"clues": ["تلميح 1: برج حديدي في باريس بُني عام 1889.", "تلميح 2: يتجاوز ارتفاعه 300 متر."], "answers": ["برج ايفل", "برج إيفل", "ايفل", "eiffel", "باريس"], "display": "برج إيفل (باريس)", "image_url": None},
    {"clues": ["تلميح 1: مضيق عربي يربط الخليج العربي بخليج عمان.", "تلميح 2: شريان عالمي للطاقة."], "answers": ["هرمز", "مضيق هرمز", "hormuz"], "display": "مضيق هرمز", "image_url": None},
    {"clues": ["تلميح 1: مدينة يابانية كانت عاصمة البلاد قديماً.", "تلميح 2: تشتهر بالمعابد والأضرحة التقليدية."], "answers": ["كيوتو", "kyoto"], "display": "كيوتو (اليابان)", "image_url": None},
    {"clues": ["تلميح 1: قناة مائية اصطناعية تربط البحر المتوسط بالأحمر.", "تلميح 2: تقع في مصر."], "answers": ["قناة السويس", "السويس", "suez"], "display": "قناة السويس (مصر)", "image_url": None},
    {"clues": ["تلميح 1: مدرج روماني قديم في قلب روما.", "تلميح 2: كانت تُقام فيه المصارعات."], "answers": ["الكولوسيوم", "colosseum", "روما"], "display": "الكولوسيوم (روما)", "image_url": None},
    {"clues": ["تلميح 1: مدينة في البيرو فوق جبال الأنديز.", "تلميح 2: من أشهر آثار حضارة الإنكا."], "answers": ["ماتشو بيتشو", "machu picchu", "البيرو"], "display": "ماتشو بيتشو (البيرو)", "image_url": None},
    {"clues": ["تلميح 1: جسر معلق شهير باللون البرتقالي.", "تلميح 2: يقع في سان فرانسيسكو."], "answers": ["جولدن جيت", "golden gate", "سان فرانسيسكو"], "display": "جسر البوابة الذهبية", "image_url": None},
    {"clues": ["تلميح 1: صحراء كبرى في جنوب غرب أفريقيا تلتقي بالمحيط.", "تلميح 2: اسمها قريب من دولة مجاورة."], "answers": ["ناميب", "namib"], "display": "صحراء ناميب", "image_url": None},
    {"clues": ["تلميح 1: أعلى قمة جبلية على سطح الأرض.", "تلميح 2: تقع في سلسلة الهيمالايا."], "answers": ["ايفرست", "إيفرست", "everest"], "display": "قمة إيفرست", "image_url": None},
    {"clues": ["تلميح 1: مدينة تاريخية في إسبانيا تشتهر بقصر الحمراء.", "تلميح 2: تقع في الأندلس."], "answers": ["غرناطة", "granada"], "display": "غرناطة (إسبانيا)", "image_url": None},
    {"clues": ["تلميح 1: شلالات ضخمة بين كندا والولايات المتحدة.", "تلميح 2: من أشهر الشلالات في العالم."], "answers": ["نياجارا", "نياغارا", "niagara"], "display": "شلالات نياغارا", "image_url": None},
    {"clues": ["تلميح 1: مدينة ساحلية في المغرب تشتهر بمسجد الحسن الثاني.", "تلميح 2: تُعرف بالعاصمة الاقتصادية."], "answers": ["الدار البيضاء", "كازابلانكا", "casablanca"], "display": "الدار البيضاء", "image_url": None},
    {"clues": ["تلميح 1: أرخبيل بركاني في المحيط الهادئ تابع لأمريكا.", "تلميح 2: يشتهر بالشواطئ والأمواج."], "answers": ["هاواي", "hawaii"], "display": "هاواي", "image_url": None},
]

PHOTO_QUIZ_BANK = [
    {"title": "🖼️ معلم عالمي", "hint": "أهرامات الجيزة في مصر — ما اسمها؟", "answers": ["الاهرامات", "الأهرامات", "اهرامات الجيزة", "pyramids"], "display": "أهرامات الجيزة", "image_url": None},
    {"title": "🖼️ ظاهرة طبيعية", "hint": "أضواء ملونة في السماء القطبية ليلاً.", "answers": ["الشفق القطبي", "الاورورا", "الأورورا", "aurora"], "display": "الشفق القطبي", "image_url": None},
    {"title": "🖼️ تقنية", "hint": "سجل رقمي موزع للعملات المشفرة.", "answers": ["بلوكتشين", "بلوك تشين", "blockchain"], "display": "البلوكتشين", "image_url": None},
    {"title": "🖼️ عمارة", "hint": "دار أوبرا شهيرة بشكل أشرعة في سيدني.", "answers": ["اوبرا سيدني", "أوبرا سيدني", "سيدني", "sydney opera"], "display": "دار أوبرا سيدني", "image_url": None},
    {"title": "🖼️ فضاء", "hint": "كوكب يتميز بحلقاته الجليدية الواضحة.", "answers": ["زحل", "saturn"], "display": "زحل", "image_url": None},
    {"title": "🖼️ ألعاب", "hint": "لعبة بناء واستكشاف بمكعبات عالمية.", "answers": ["ماينكرافت", "minecraft"], "display": "Minecraft", "image_url": None},
    {"title": "🖼️ ألعاب", "hint": "تصويب تكتيكية 5v5 من شركة Riot Games.", "answers": ["فالورانت", "valorant"], "display": "Valorant", "image_url": None},
    {"title": "🖼️ رياضة", "hint": "بطولة التنس العشبية الأشهر في لندن.", "answers": ["ويمبلدون", "wimbledon"], "display": "ويمبلدون", "image_url": None},
    {"title": "🖼️ تاريخ", "hint": "ساعة ضخمة شهيرة بجانب قصر وستمنستر.", "answers": ["بيغ بن", "بغ بن", "big ben"], "display": "بيغ بن", "image_url": None},
    {"title": "🖼️ طبيعة", "hint": "أعمق خندق محيطي على وجه الأرض.", "answers": ["ماريانا", "خندق ماريانا", "mariana"], "display": "خندق ماريانا", "image_url": None},
    {"title": "🖼️ علوم", "hint": "أداة فلكية مدارية التقطت صوراً عميقة للفضاء.", "answers": ["هابل", "جيمس ويب", "hubble", "webb"], "display": "تلسكوب هابل / جيمس ويب", "image_url": None},
    {"title": "🖼️ ثقافة", "hint": "موسوعة رقمية حرة متعددة اللغات.", "answers": ["ويكيبيديا", "wikipedia"], "display": "ويكيبيديا", "image_url": None},
]


class ChannelGuard:
    def __init__(self, channel_id: int):
        self.channel_id = channel_id
        self.acquired = False

    def __enter__(self):
        if self.channel_id in ACTIVE_CHANNELS:
            return False
        ACTIVE_CHANNELS.add(self.channel_id)
        self.acquired = True
        return True

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.acquired:
            ACTIVE_CHANNELS.discard(self.channel_id)


def _pick_non_repeating(bank: list[dict], used_ids: set[int], count: int) -> list[dict]:
    available = [i for i in range(len(bank)) if i not in used_ids]
    if len(available) < count:
        used_ids.clear()
        available = list(range(len(bank)))
    chosen_idx = random.sample(available, k=min(count, len(available)))
    used_ids.update(chosen_idx)
    return [bank[i] for i in chosen_idx]


class MarathonRoundView(discord.ui.View):
    def __init__(self, question: dict, scores: dict[int, int]):
        super().__init__(timeout=16)
        self.question = question
        self.scores = scores
        self.answered: set[int] = set()
        self.first_winner: int | None = None

        for idx, opt in enumerate(question["options"]):
            btn = discord.ui.Button(label=str(opt)[:80], style=discord.ButtonStyle.primary)
            btn.callback = self._cb(idx)
            self.add_item(btn)

    def _cb(self, idx: int):
        async def cb(interaction: discord.Interaction):
            uid = interaction.user.id
            if uid in self.answered:
                await interaction.response.send_message("أجبت في هذه الجولة بالفعل.", ephemeral=True)
                return
            self.answered.add(uid)
            if idx == self.question["answer"]:
                bonus = 25 if self.first_winner is None else 10
                if self.first_winner is None:
                    self.first_winner = uid
                self.scores[uid] = self.scores.get(uid, 0) + bonus
                await interaction.response.send_message(f"✅ صحيح! **+{bonus}** نقاط.", ephemeral=True)
            else:
                await interaction.response.send_message("❌ خاطئة.", ephemeral=True)

        return cb


async def run_trivia_marathon(
    channel: discord.abc.Messageable,
    bot: discord.Client,
    db: Database,
    rounds: int = 8,
    include_ai: bool = True,
):
    ch_id = getattr(channel, "id", 0)
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(embed=MjrmTheme.embed("⚠️ الروم مشغول", "توجد فعالية جماعية نشطة الآن في هذه القناة.", MjrmTheme.DANGER))
            return

        rounds = max(3, min(rounds, 12))
        pool = _pick_non_repeating(MARATHON_BANK, USED_MARATHON_IDS, rounds)
        if include_ai and random.random() < 0.6:
            ai_q = await generate_trivia_ai()
            if ai_q:
                pool[-1] = {"category": "🤖 ذكاء اصطناعي", **ai_q}

        scores: dict[int, int] = {}
        await channel.send(
            embed=MjrmTheme.embed(
                "🔥 ماراثون MJRM الجماعي",
                f"الجولات: **{rounds}** • الأسرع **+25**، والصحيح **+10** (16 ثانية لكل جولة).",
                MjrmTheme.PRIMARY,
            )
        )

        for i, q in enumerate(pool, start=1):
            view = MarathonRoundView(q, scores)
            emb = MjrmTheme.embed(
                f"🧠 الجولة {i}/{rounds} — {q['category']}",
                f"**{q['q']}**",
                MjrmTheme.GOLD,
            )
            msg = await channel.send(embed=emb, view=view)
            await asyncio.sleep(16)
            for item in view.children:
                item.disabled = True
            try:
                await msg.edit(
                    embed=MjrmTheme.embed(
                        f"⏱️ انتهت الجولة {i}",
                        f"الإجابة الصحيحة: **{q['options'][q['answer']]}**",
                        MjrmTheme.DARK,
                    ),
                    view=view,
                )
            except discord.HTTPException:
                pass

        if not scores:
            await channel.send(embed=MjrmTheme.embed("🏁 انتهى الماراثون", "لم يسجل أحد نقاطاً.", MjrmTheme.DARK))
            return

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for idx, (uid, pts) in enumerate(ranked[:10]):
            db.add_points(uid, pts, is_win=(idx == 0))
            badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
            lines.append(f"{badge} <@{uid}> — **{pts}** نقطة")

        await channel.send(embed=MjrmTheme.embed("🏆 لوحة تتويج الماراثون", "\n".join(lines), MjrmTheme.SUCCESS))


async def run_where_is_game(channel: discord.abc.Messageable, bot: discord.Client, db: Database):
    ch_id = getattr(channel, "id", 0)
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(embed=MjrmTheme.embed("⚠️ الروم مشغول", "توجد فعالية جماعية نشطة الآن.", MjrmTheme.DANGER))
            return

        item = _pick_non_repeating(WHERE_IS_BANK, USED_WHERE_IDS, 1)[0]
        emb = MjrmTheme.embed("🗺️ خمّن أين؟", f"{item['clues'][0]}\n\nاكتب المكان في الشات (25 ثانية • **+45**).", MjrmTheme.PRIMARY)
        if item.get("image_url"):
            emb.set_image(url=item["image_url"])
        await channel.send(embed=emb)

        accepted = {a.strip().lower() for a in item["answers"]}

        def check(m: discord.Message) -> bool:
            if m.author.bot or m.channel != channel:
                return False
            g = m.content.strip().lower()
            return g in accepted or any(a in g for a in accepted if len(a) >= 4)

        hint_task = asyncio.create_task(_delayed_clue(channel, item["clues"][1], 12))
        try:
            win_msg = await bot.wait_for("message", timeout=25.0, check=check)
        except asyncio.TimeoutError:
            await channel.send(embed=MjrmTheme.embed("⌛ انتهى الوقت", f"المكان: **{item['display']}**.", MjrmTheme.DARK))
            return
        finally:
            if not hint_task.done():
                hint_task.cancel()

        pts = db.add_points(win_msg.author.id, 45, is_win=True)
        await channel.send(embed=MjrmTheme.embed("🧭 إجابة صحيحة!", f"الفائز: {win_msg.author.mention} — **{item['display']}**\n🪙 **+45** (الرصيد: **{pts}**)", MjrmTheme.SUCCESS))


async def _delayed_clue(channel: discord.abc.Messageable, clue: str, delay: float):
    try:
        await asyncio.sleep(delay)
        await channel.send(embed=MjrmTheme.embed("💡 تلميح ثانٍ", clue, MjrmTheme.GOLD))
    except asyncio.CancelledError:
        pass


async def run_photo_quiz(channel: discord.abc.Messageable, bot: discord.Client, db: Database):
    ch_id = getattr(channel, "id", 0)
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(embed=MjrmTheme.embed("⚠️ الروم مشغول", "توجد فعالية جماعية نش