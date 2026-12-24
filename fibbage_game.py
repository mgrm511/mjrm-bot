import asyncio
import random
import re
from dataclasses import dataclass, field
import discord
from ai_engine import generate_trivia_ai
from arena_games import ChannelGuard, STOP_REQUESTS, _STATE_LOCK, _is_stop_requested
from config import MjrmConfig
from database import Database

MAX_DISCORD_BUTTONS = 25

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


@dataclass
class FibbageRoundState:
    prompt: str
    truth: str
    category: str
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
        raw = " ".join(self.lie_input.value.strip().split())
        norm_lie = _norm(raw)

        if not norm_lie or norm_lie == _norm(self.state.truth):
            await interaction.response.send_message(
                "⚠️ لا يمكنك استخدام الإجابة الحقيقية أو نصاً فارغاً ككذبة.",
                ephemeral=True,
            )
            return

        async with self.state.lock:
            for uid, existing_lie in self.state.lies.items():
                if uid != self.user_id and _norm(existing_lie) == norm_lie:
                    await interaction.response.send_message(
                        "⚠️ كذبة مطابقة موجودة بالفعل؛ جرّب صياغة أذكى.",
                        ephemeral=True,
                    )
                    return
            was_update = self.user_id in self.state.lies
            self.state.lies[self.user_id] = raw

        tag = "تم تحديث كذبتك" if was_update else "تم قفل كذبتك سرّاً"
        await interaction.response.send_message(
            f"✅ {tag}: **`{raw}`**",
            ephemeral=True,
        )


class SubmitLieView(discord.ui.View):
    def __init__(self, state: FibbageRoundState, timeout_sec: float = 35.0):
        super().__init__(timeout=timeout_sec)
        self.state = state

    @discord.ui.button(label="🎭 اكتب / عدّل كذبتك", style=discord.ButtonStyle.primary)
    async def submit_lie(self, interaction: discord.Interaction, button: discord.ui.Button):
        existing = self.state.lies.get(interaction.user.id)
        await interaction.response.send_modal(
            LieModal(self.state, interaction.user.id, existing=existing)
        )


class VoteFibbageView(discord.ui.View):
    def __init__(self, state: FibbageRoundState, timeout_sec: float = 25.0):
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
            async with self.state.lock:
                if uid in self.state.votes:
                    await interaction.response.send_message(
                        "ℹ️ تم تسجيل صوتك مسبقاً في هذه الجولة.",
                        ephemeral=True,
                    )
                    return

                for oid, _, liar_id in self.state.options:
                    if oid == opt_id and liar_id == uid:
                        await interaction.response.send_message(
                            "⛔ لا يمكنك التصويت لكذبتك الخاصة!",
                            ephemeral=True,
                        )
                        return

                self.state.votes[uid] = opt_id
                is_truth = any(
                    oid == opt_id and liar_id is None for oid, _, liar_id in self.state.options
                )
                if is_truth and self.state.first_truth_voter is None:
                    self.state.first_truth_voter = uid

            await interaction.response.send_message("🗳️ تم تسجيل صوتك بنجاح!", ephemeral=True)

        return cb


async def _wait_with_stop(channel_id: int, seconds: int) -> bool:
    for _ in range(seconds):
        if _is_stop_requested(channel_id):
            return True
        await asyncio.sleep(1)
    return _is_stop_requested(channel_id)


async def _build_round_question(use_ai: bool, used_prompts: set[str]) -> dict:
    if use_ai and random.random() < 0.35:
        try:
            ai_q = await generate_trivia_ai()
            if isinstance(ai_q, dict) and ai_q.get("q") and ai_q.get("options"):
                ans_idx = int(ai_q.get("answer", 0))
                options = ai_q["options"]
                if 0 <= ans_idx < len(options):
                    prompt = f"{ai_q['q']} — الإجابة هي ___."
                    if prompt not in used_prompts:
                        used_prompts.add(prompt)
                        return {
                            "category": "🤖 ذكاء اصطناعي",
                            "prompt": prompt,
                            "answer": str(options[ans_idx]),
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

        await channel.send(
            embed=MjrmConfig.embed(
                "🎭 Fibbage Pro — الكذبة المقنعة",
                (
                    f"الجولات: **{rounds}** • وضع تنافسي عالمي\n"
                    "1) اكتب أو عدّل كذبتك سرّاً (35s).\n"
                    "2) صوّت على الحقيقة وسط الكذبات (25s).\n"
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
                    prompt=q["prompt"],
                    truth=q["answer"],
                    category=q["category"],
                )

                lie_view = SubmitLieView(state, timeout_sec=35.0)
                lie_msg = await channel.send(
                    embed=MjrmConfig.embed(
                        f"🎭 الجولة {idx}/{rounds} — {state.category}",
                        f"**{state.prompt}**\n\nاضغط **«اكتب / عدّل كذبتك»** خلال **35 ثانية**.",
                        MjrmConfig.GOLD,
                    ),
                    view=lie_view,
                )

                stopped_during_lies = await _wait_with_stop(ch_id, 35)
                lie_view.stop()
                try:
                    await lie_msg.edit(view=None)
                except discord.HTTPException:
                    pass

                if stopped_during_lies:
                    was_stopped = True
                    break

                raw_options: list[tuple[str, int | None]] = [(state.truth, None)]
                lies_items = list(state.lies.items())
                random.shuffle(lies_items)
                max_lies = MAX_DISCORD_BUTTONS - 1
                for liar_id, lie_text in lies_items[:max_lies]:
                    raw_options.append((lie_text, liar_id))
                random.shuffle(raw_options)

                state.options = [
                    (f"fib_opt_{idx}_{i}", text, liar_id)
                    for i, (text, liar_id) in enumerate(raw_options)
                ]

                opts_preview = "\n".join(
                    f"`{i+1}.` {text}" for i, (_, text, _) in enumerate(state.options)
                )
                vote_view = VoteFibbageView(state, timeout_sec=25.0)
                vote_msg = await channel.send(
                    embed=MjrmConfig.embed(
                        f"🗳️ التصويت — الجولة {idx}/{rounds}",
                        f"**{state.prompt}**\n\n{opts_preview}\n\nلديك **25 ثانية** للتصويت.",
                        MjrmConfig.PRIMARY,
                    ),
                    view=vote_view,
                )

                stopped_during_vote = await _wait_with_stop(ch_id, 25)
                vote_view.stop()
                try:
                    await vote_msg.edit(view=None)
                except discord.HTTPException:
                    pass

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
            with _STATE_LOCK:
                STOP_REQUESTS.discard(ch_id)