import asyncio
import random
import re
from dataclasses import dataclass, field
import discord
from ai_engine import generate_trivia_ai
from arena_state import ChannelGuard, _is_stop_requested, clear_stop_request
from config import MjrmConfig
from database import Database

MAX_DISCORD_BUTTONS = 25
LIE_TIMEOUT_SEC = 35
VOTE_TIMEOUT_SEC = 25

FIBBAGE_BANK = [
    {
        "category": "🌍 ثقافة وقوانين",
        "prompt": "في عام 2006، أصدرت اليابان قانوناً يلزم الشركات بقياس محيط خصر الموظفين سنوياً، وسُمّي شعبياً بـ ___.",
        "answer": "قانون ميتابو",
    },
    {
        "category": "🏛️ تاريخ",
        "prompt": "في العصور الوسطى، كان يُستخدم ___ كعملة رسمية في بعض مناطق غرب أفريقيا.",
        "answer": "أصداف الودع",
    },
    {
        "category": "🦁 غرائب",
        "prompt": "أطول مدة سُجلت لتحليق دجاجة في الهواء كانت حوالي 13 ثانية في ولاية ___.",
        "answer": "كارولاينا الشمالية",
    },
    {
        "category": "🌌 علوم",
        "prompt": "في الفضاء، يُقال إن رائحة بدلة رواد الفضاء بعد السير الفضائي تشبه ___.",
        "answer": "اللحم المشوي أو البارود",
    },
    {
        "category": "🏆 بطولات غريبة",
        "prompt": "في فنلندا، تُقام بطولة عالمية سنوية لرياضة ___.",
        "answer": "حمل الزوجات",
    },
    {
        "category": "🔬 اختراعات",
        "prompt": "اخترع الإغريق قديماً آلة تُعرف باسم ___ لحساب المواقع الفلكية.",
        "answer": "أنتيكيثيرا",
    },
    {
        "category": "🚦 شوارع العالم",
        "prompt": "في بعض المدن الهولندية، توجد إشارات مرور مخصصة لـ ___ فقط.",
        "answer": "البط",
    },
    {
        "category": "🏺 آثار",
        "prompt": "أقدم علكة معروفة في التاريخ عُثر عليها في السويد وصُنعت من ___.",
        "answer": "لحاء شجر البتولا",
    },
    {
        "category": "💼 اقتصاد",
        "prompt": "في القرن السابع عشر بهولندا، وصل سعر بصلة واحدة من ___ إلى ما يعادل ثمن منزل فاخر.",
        "answer": "زهرة التوليب",
    },
    {
        "category": "🧠 علم نفس",
        "prompt": "الظاهرة التي تجعلك تتذكر المهام غير المكتملة أكثر من المكتملة تُسمى تأثير ___.",
        "answer": "زيجارنيك",
    },
]


def _norm(text: str) -> str:
    t = text.strip().lower()
    t = re.sub(r"[إأآا]", "ا", t)
    t = re.sub(r"ى", "ي", t)
    t = re.sub(r"ة", "ه", t)
    t = re.sub(r"[^\w\u0600-\u06FF\s]", "", t)
    t = re.sub(r"\s+", " ", t)
    return t


async def _safe_ephemeral(interaction: discord.Interaction, text: str) -> None:
    try:
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)
    except discord.HTTPException:
        pass


@dataclass
class FibbageRoundState:
    channel_id: int
    prompt: str
    truth: str
    category: str
    closed: bool = False
    lies: dict[int, str] = field(default_factory=dict)
    votes: dict[int, str] = field(default_factory=dict)
    first_truth_voter: int | None = None
    options: list[tuple[str, str, int | None]] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class LieModal(discord.ui.Modal, title="🎭 كذبتك المقنعة — MJRM Arena"):
    def __init__(self, state: FibbageRoundState, user_id: int, existing: str | None = None):
        super().__init__()
        self.state = state
        self.user_id = user_id
        self.lie_input = discord.ui.TextInput(
            label="اكتب إجابة مزيفة تبدو حقيقية",
            placeholder="مثال: ضريبة السحاب",
            default=existing or "",
            min_length=2,
            max_length=75,
            required=True,
        )
        self.add_item(self.lie_input)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.channel_id != self.state.channel_id or self.state.closed:
            await _safe_ephemeral(interaction, "⏳ انتهى وقت إرسال الكذبات لهذه الجولة.")
            return

        raw = " ".join(self.lie_input.value.strip().split())
        norm_lie = _norm(raw)

        if not norm_lie or norm_lie == _norm(self.state.truth):
            await _safe_ephemeral(
                interaction,
                "⚠️ لا يمكنك استخدام الإجابة الحقيقية أو نصاً فارغاً ككذبة.",
            )
            return

        async with self.state.lock:
            if self.state.closed:
                await _safe_ephemeral(interaction, "⏳ تم إغلاق باب الكذبات.")
                return
            for uid, existing_lie in self.state.lies.items():
                if uid != self.user_id and _norm(existing_lie) == norm_lie:
                    await _safe_ephemeral(
                        interaction,
                        "⚠️ كذبة مطابقة موجودة بالفعل؛ جرّب صياغة أذكى.",
                    )
                    return
            was_update = self.user_id in self.state.lies
            self.state.lies[self.user_id] = raw

        tag = "تم تحديث كذبتك" if was_update else "تم قفل كذبتك سرّاً"
        await _safe_ephemeral(interaction, f"✅ {tag}: **`{raw}`**")


class SubmitLieView(discord.ui.View):
    def __init__(self, state: FibbageRoundState, timeout_sec: float = LIE_TIMEOUT_SEC):
        super().__init__(timeout=timeout_sec)
        self.state = state

    @discord.ui.button(label="🎭 اكتب / عدّل كذبتك", style=discord.ButtonStyle.primary)
    async def submit_lie(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.bot or interaction.channel_id != self.state.channel_id:
            await _safe_ephemeral(interaction, "⚠️ هذا الزر مخصص لروم اللعبة فقط.")
            return
        if self.state.closed:
            await _safe_ephemeral(interaction, "⏳ انتهى وقت إرسال الكذبات.")
            return
        existing = self.state.lies.get(interaction.user.id)
        try:
            await interaction.response.send_modal(
                LieModal(self.state, interaction.user.id, existing=existing)
            )
        except discord.HTTPException:
            await _safe_ephemeral(interaction, "⚠️ تعذّر فتح نافذة الإدخال، أعد المحاولة.")


class VoteFibbageView(discord.ui.View):
    def __init__(self, state: FibbageRoundState, timeout_sec: float = VOTE_TIMEOUT_SEC):
        super().__init__(timeout=timeout_sec)
        self.state = state

        for opt_id, label, _ in state.options[:MAX_DISCORD_BUTTONS]:
            btn = discord.ui.Button(
                label=label[:80],
                style=discord.ButtonStyle.secondary,
                custom_id=opt_id,
            )
            btn.callback = self._make_vote_cb(opt_id)
            self.add_item(btn)

    def _make_vote_cb(self, opt_id: str):
        async def cb(interaction: discord.Interaction):
            uid = interaction.user.id
            if interaction.user.bot or interaction.channel_id != self.state.channel_id:
                await _safe_ephemeral(interaction, "⚠️ التصويت متاح داخل روم اللعبة فقط.")
                return

            async with self.state.lock:
                if self.state.closed:
                    await _safe_ephemeral(interaction, "⏳ انتهى وقت التصويت.")
                    return
                if uid in self.state.votes:
                    await _safe_ephemeral(interaction, "ℹ️ تم تسجيل صوتك مسبقاً في هذه الجولة.")
                    return

                for oid, _, liar_id in self.state.options:
                    if oid == opt_id and liar_id == uid:
                        await _safe_ephemeral(interaction, "⛔ لا يمكنك التصويت لكذبتك الخاصة!")
                        return

                self.state.votes[uid] = opt_id
                is_truth = any(
                    oid == opt_id and liar_id is None for oid, _, liar_id in self.state.options
                )
                if is_truth and self.state.first_truth_voter is None:
                    self.state.first_truth_voter = uid

            await _safe_ephemeral(interaction, "🗳️ تم تسجيل صوتك بنجاح!")

        return cb


async def _wait_with_stop(channel_id: int, seconds: int) -> bool:
    for _ in range(seconds):
        if _is_stop_requested(channel_id):
            return True
        await asyncio.sleep(1)
    return _is_stop_requested(channel_id)


async def _build_round_question(use_ai: bool, used_prompts: set[str]) -> dict:
    if use_ai and random.random() < 0.25:
        try:
            ai_q = await generate_trivia_ai()
            if isinstance(ai_q, dict) and ai_q.get("q") and ai_q.get("options"):
                q_text = str(ai_q["q"]).strip()
                ans_idx = int(ai_q.get("answer", 0))
                options = ai_q["options"]
                if 0 <= ans_idx < len(options) and len(q_text) <= 180 and "___" not in q_text:
                    answer = str(options[ans_idx]).strip()
                    if 1 <= len(answer) <= 50:
                        prompt = f"{q_text} — الإجابة الدقيقة هي ___."
                        if prompt not in used_prompts:
                            used_prompts.add(prompt)
                            return {
                                "category": "🤖 ذكاء اصطناعي",
                                "prompt": prompt,
                                "answer": answer,
                            }
        except Exception:
            pass

    available = [q for q in FIBBAGE_BANK if q["prompt"] not in used_prompts]
    if not available:
        used_prompts.clear()
        available = list(FIBBAGE_BANK)
    chosen = random.choice(available)
    used_prompts.add(chosen["prompt"])
    return chosen


async def _clear_view(msg: discord.Message, view: discord.ui.View) -> None:
    view.stop()
    try:
        await msg.edit(view=None)
    except discord.HTTPException:
        pass


async def run_fibbage_game(
    channel: discord.abc.Messageable,
    bot: discord.Client,
    db: Database,
    rounds: int = 5,
    use_ai: bool = True,
):
    ch_id = getattr(channel, "id", 0)
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(
                embed=MjrmConfig.embed(
                    "⚠️ الروم مشغول",
                    "توجد فعالية نشطة. استخدم `/ايقاف`.",
                    MjrmConfig.DANGER,
                )
            )
            return

        rounds = max(2, min(rounds, 10))
        scores: dict[int, int] = {}
        deception_totals: dict[int, int] = {}
        used_prompts: set[str] = set()
        was_stopped = False
        settled = False

        await channel.send(
            embed=MjrmConfig.embed(
                "🎭 Fibbage Pro — الكذبة المقنعة",
                (
                    f"الجولات: **{rounds}** • إصدار تنافسي\n"
                    f"1) اكتب أو عدّل كذبتك سرّاً ({LIE_TIMEOUT_SEC}s).\n"
                    f"2) صوّت على الحقيقة وسط الكذبات ({VOTE_TIMEOUT_SEC}s).\n"
                    "• حقيقة: **+30** (+5 للأسرع) • كل ضحية: **+20** • خداع 3+: **+15**.\n"
                    "• للإنهاء الفوري: `/ايقاف`"
                ),
                MjrmConfig.PRIMARY,
            )
        )

        try:
            for idx in range(1, rounds + 1):
                if _is_stop_requested(ch_id):
                    was_stopped = True
                    break

                q = await _build_round_question(use_ai=use_ai, used_prompts=used_prompts)
                state = FibbageRoundState(
                    channel_id=ch_id,
                    prompt=q["prompt"],
                    truth=q["answer"],
                    category=q["category"],
                )

                lie_view = SubmitLieView(state)
                lie_msg = await channel.send(
                    embed=MjrmConfig.embed(
                        f"🎭 الجولة {idx}/{rounds} — {state.category}",
                        f"**{state.prompt}**\n\nاضغط **«اكتب / عدّل كذبتك»** خلال **{LIE_TIMEOUT_SEC} ثانية**.",
                        MjrmConfig.GOLD,
                    ),
                    view=lie_view,
                )

                stopped_during_lies = await _wait_with_stop(ch_id, LIE_TIMEOUT_SEC)
                async with state.lock:
                    state.closed = True
                await _clear_view(lie_msg, lie_view)

                if stopped_during_lies:
                    was_stopped = True
                    break

                raw_options: list[tuple[str, int | None]] = [(state.truth, None)]
                lies_items = list(state.lies.items())
                random.shuffle(lies_items)
                for liar_id, lie_text in lies_items[: MAX_DISCORD_BUTTONS - 1]:
                    raw_options.append((lie_text, liar_id))
                random.shuffle(raw_options)

                state.options = [
                    (f"fib_{ch_id}_{idx}_{i}", text, liar_id)
                    for i, (text, liar_id) in enumerate(raw_options)
                ]
                state.closed = False

                opts_preview = "\n".join(
                    f"`{i+1}.` {text}" for i, (_, text, _) in enumerate(state.options)
                )
                vote_view = VoteFibbageView(state)
                vote_msg = await channel.send(
                    embed=MjrmConfig.embed(
                        f"🗳️ التصويت — الجولة {idx}/{rounds}",
                        f"**{state.prompt}**\n\n{opts_preview}\n\nلديك **{VOTE_TIMEOUT_SEC} ثانية** للتصويت.",
                        MjrmConfig.PRIMARY,
                    ),
                    view=vote_view,
                )

                stopped_during_vote = await _wait_with_stop(ch_id, VOTE_TIMEOUT_SEC)
                async with state.lock:
                    state.closed = True
                await _clear_view(vote_msg, vote_view)

                if stopped_during_vote:
                    was_stopped = True
                    break

                opt_map = {oid: (text, liar_id) for oid, text, liar_id in state.options}
                truth_opt_ids = {oid for oid, _, liar_id in state.options if liar_id is None}
                fooled_counts: dict[int, int] = {}
                round_lines = [f"✅ الإجابة الحقيقية: **{state.truth}**"]

                for voter_id, chosen_oid in state.votes.items():
                    if chosen_oid in truth_opt_ids:
                        pts = 35 if state.first_truth_voter == voter_id else 30
                        scores[voter_id] = scores.get(voter_id, 0) + pts
                    else:
                        _, liar_id = opt_map.get(chosen_oid, ("", None))
                        if liar_id is not None:
                            fooled_counts[liar_id] = fooled_counts.get(liar_id, 0) + 1

                for liar_id, fooled in fooled_counts.items():
                    bonus = fooled * 20 + (15 if fooled >= 3 else 0)
                    scores[liar_id] = scores.get(liar_id, 0) + bonus
                    deception_totals[liar_id] = deception_totals.get(liar_id, 0) + fooled
                    round_lines.append(f"🎭 <@{liar_id}> خدع **{fooled}** (+{bonus})")

                if state.first_truth_voter is not None:
                    round_lines.append(
                        f"⚡ الأسرع للحقيقة: <@{state.first_truth_voter}> (+5 إضافية)"
                    )

                await channel.send(
                    embed=MjrmConfig.embed(
                        f"📊 ملخص الجولة {idx}",
                        "\n".join(round_lines),
                        MjrmConfig.SUCCESS,
                    )
                )

                if _is_stop_requested(ch_id):
                    was_stopped = True
                    break
                await asyncio.sleep(2)

            if not scores:
                heading = "🛑 تم إيقاف Fibbage Pro" if was_stopped else "🏁 انتهت Fibbage Pro"
                await channel.send(
                    embed=MjrmConfig.embed(heading, "لم يسجل أحد نقاطاً.", MjrmConfig.DARK)
                )
            else:
                ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
                medals = ["🥇", "🥈", "🥉"]
                lines = []
                if not settled:
                    settled = True
                    for i, (uid, pts) in enumerate(ranked[:10]):
                        db.add_points(uid, pts, is_win=(i == 0))
                        badge = medals[i] if i < 3 else f"`#{i+1}`"
                        lines.append(f"{badge} <@{uid}> — **{pts}** نقطة")

                if deception_totals:
                    mvp_id, mvp_fooled = max(deception_totals.items(), key=lambda x: x[1])
                    lines.append(f"\n🕵️ **أستاذ الخداع (MVP):** <@{mvp_id}> ({mvp_fooled} ضحية)")

                heading = (
                    "🛑 نتائج Fibbage Pro (توقف مبكر)"
                    if was_stopped
                    else "🏆 لوحة تتويج Fibbage Pro"
                )
                await channel.send(
                    embed=MjrmConfig.embed(heading, "\n".join(lines), MjrmConfig.SUCCESS)
                )
        finally:
            clear_stop_request(ch_id)