import asyncio
import random
import re
import discord
from config import MjrmConfig
from database import Database

RPS_CHOICES = {"rock": "🪨 حجرة", "paper": "📄 ورقة", "scissors": "✂️ مقص"}
RPS_WINS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}

SPEED_BANK = [
    ("أسرع حيوان بري؟", ["الفهد", "فهد"]),
    ("عاصمة اليابان؟", ["طوكيو"]),
    ("كم عدد أضلاع المثلث؟", ["3", "ثلاثة", "ثلاث"]),
    ("أكبر كوكب في المجموعة الشمسية؟", ["المشتري"]),
    ("أطول نهر في أفريقيا؟", ["النيل"]),
    ("أصغر دولة في العالم مساحة؟", ["الفاتيكان"]),
]

ACTIVE_DUEL_USERS: set[int] = set()


def _normalize_ar(text: str) -> str:
    t = text.strip().lower()
    t = re.sub(r"[إأآا]", "ا", t)
    t = re.sub(r"ى", "ي", t)
    t = re.sub(r"ة", "ه", t)
    t = re.sub(r"\s+", " ", t)
    return t


class DuelInviteView(discord.ui.View):
    def __init__(self, challenger: discord.Member, opponent: discord.Member, wager: int, db: Database):
        super().__init__(timeout=60)
        self.challenger = challenger
        self.opponent = opponent
        self.wager = wager
        self.db = db
        self.resolved = False
        self.message: discord.Message | None = None

    async def on_timeout(self):
        if self.resolved:
            return
        self.resolved = True
        for uid in (self.challenger.id, self.opponent.id):
            ACTIVE_DUEL_USERS.discard(uid)
        if self.message:
            try:
                await self.message.edit(
                    embed=MjrmConfig.embed("⌛ انتهى وقت الدعوة", "لم يتم قبول التحدي في الوقت المحدد.", MjrmConfig.DARK),
                    view=None,
                )
            except discord.HTTPException:
                pass

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item):
        for uid in (self.challenger.id, self.opponent.id):
            ACTIVE_DUEL_USERS.discard(uid)

    @discord.ui.button(label="✅ قبول", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.opponent.id:
            await interaction.response.send_message("هذا التحدي لغيرك.", ephemeral=True)
            return
        if self.resolved:
            await interaction.response.send_message("تم حسم هذه الدعوة بالفعل.", ephemeral=True)
            return

        # حجز الرهان من كلا اللاعبين عبر التحويل الآمن لحساب وسيط/حجز مؤقت
        p1_ok = self.db.add_points(self.challenger.id, -self.wager) if self.db.get_points(self.challenger.id) >= self.wager else None
        if p1_ok is None:
            self.resolved = True
            for uid in (self.challenger.id, self.opponent.id):
                ACTIVE_DUEL_USERS.discard(uid)
            await interaction.response.edit_message(
                embed=MjrmConfig.embed("⚠️ أُلغي", "رصيد المتحدي غير كافٍ.", MjrmConfig.DANGER),
                view=None,
            )
            self.stop()
            return

        if self.db.get_points(self.opponent.id) < self.wager:
            self.db.add_points(self.challenger.id, self.wager)
            self.resolved = True
            for uid in (self.challenger.id, self.opponent.id):
                ACTIVE_DUEL_USERS.discard(uid)
            await interaction.response.edit_message(
                embed=MjrmConfig.embed("⚠️ أُلغي", "رصيدك غير كافٍ وتم إرجاع رهان المتحدي.", MjrmConfig.DANGER),
                view=None,
            )
            self.stop()
            return

        self.db.add_points(self.opponent.id, -self.wager)
        self.resolved = True

        view = DuelPickView(self.challenger, self.opponent, self.wager, self.db)
        emb = MjrmConfig.embed(
            "⚔️ بدأ التحدي 1v1",
            f"{self.challenger.mention} 🆚 {self.opponent.mention}\nالرهان المحجوز: **{self.wager}** نقطة لكل لاعب (45 ثانية).",
            MjrmConfig.PRIMARY,
        )
        await interaction.response.edit_message(embed=emb, view=view)
        view.message = interaction.message
        self.stop()

    @discord.ui.button(label="❌ رفض", style=discord.ButtonStyle.danger)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.opponent.id:
            await interaction.response.send_message("هذا التحدي لغيرك.", ephemeral=True)
            return
        self.resolved = True
        for uid in (self.challenger.id, self.opponent.id):
            ACTIVE_DUEL_USERS.discard(uid)
        await interaction.response.edit_message(
            embed=MjrmConfig.embed("🏳️ رُفض التحدي", f"{self.opponent.mention} رفض التحدي.", MjrmConfig.DARK),
            view=None,
        )
        self.stop()


class DuelSecretView(discord.ui.View):
    def __init__(self, parent: "DuelPickView", player_id: int):
        super().__init__(timeout=40)
        self.parent = parent
        self.player_id = player_id
        for k, label in RPS_CHOICES.items():
            b = discord.ui.Button(label=label, style=discord.ButtonStyle.secondary)
            b.callback = self._cb(k)
            self.add_item(b)

    def _cb(self, choice: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.player_id:
                await interaction.response.send_message("هذا الاختيار لغيرك.", ephemeral=True)
                return
            if self.parent.done or self.player_id in self.parent.picks:
                await interaction.response.send_message("تم تسجيل اختيارك مسبقاً أو انتهى التحدي.", ephemeral=True)
                return
            self.parent.picks[self.player_id] = choice
            await interaction.response.edit_message(content=f"🔒 تم حفظ **{RPS_CHOICES[choice]}**.", view=None)
            await self.parent.resolve()
            self.stop()

        return cb


class DuelPickView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member, wager: int, db: Database):
        super().__init__(timeout=45)
        self.p1, self.p2, self.wager, self.db = p1, p2, wager, db
        self.picks: dict[int, str] = {}
        self.done = False
        self.escrow_released = False
        self.message: discord.Message | None = None
        self._lock = asyncio.Lock()

    def _refund_escrow(self):
        if self.escrow_released:
            return
        self.escrow_released = True
        self.db.add_points(self.p1.id, self.wager)
        self.db.add_points(self.p2.id, self.wager)

    async def on_timeout(self):
        async with self._lock:
            if self.done:
                return
            self.done = True
            self._refund_escrow()
        for uid in (self.p1.id, self.p2.id):
            ACTIVE_DUEL_USERS.discard(uid)
        if self.message:
            try:
                await self.message.edit(
                    embed=MjrmConfig.embed("⌛ انتهى وقت التحدي", "لم يكتمل الاختيار وتم إرجاع الرهان المحجوز.", MjrmConfig.DARK),
                    view=None,
                )
            except discord.HTTPException:
                pass

    @discord.ui.button(label="🕹️ اختيار سري", style=discord.ButtonStyle.primary)
    async def pick(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in (self.p1.id, self.p2.id):
            await interaction.response.send_message("لست طرفاً في التحدي.", ephemeral=True)
            return
        if self.done:
            await interaction.response.send_message("انتهى التحدي بالفعل.", ephemeral=True)
            return
        if interaction.user.id in self.picks:
            await interaction.response.send_message("اخترت مسبقاً.", ephemeral=True)
            return
        await interaction.response.send_message("اختر حركتك:", view=DuelSecretView(self, interaction.user.id), ephemeral=True)

    async def resolve(self):
        async with self._lock:
            if self.done or len(self.picks) < 2:
                return
            self.done = True

        for uid in (self.p1.id, self.p2.id):
            ACTIVE_DUEL_USERS.discard(uid)

        c1, c2 = self.picks[self.p1.id], self.picks[self.p2.id]
        pot = self.wager * 2

        if c1 == c2:
            self._refund_escrow()
            emb = MjrmConfig.embed("🤝 تعادل", "تم إرجاع الرهان المحجوز لكلا اللاعبين.", MjrmConfig.DARK)
        elif RPS_WINS[c1] == c2:
            self.escrow_released = True
            new_pts = self.db.add_points(self.p1.id, pot, is_win=True)
            emb = MjrmConfig.embed(
                "🏆 فوز ساحق",
                f"{self.p1.mention} هزم {self.p2.mention} وكسب **+{pot}** نقطة (الرصيد: **{new_pts}**).",
                MjrmConfig.SUCCESS,
            )
        else:
            self.escrow_released = True
            new_pts = self.db.add_points(self.p2.id, pot, is_win=True)
            emb = MjrmConfig.embed(
                "🏆 فوز ساحق",
                f"{self.p2.mention} هزم {self.p1.mention} وكسب **+{pot}** نقطة (الرصيد: **{new_pts}**).",
                MjrmConfig.SUCCESS,
            )

        if self.message:
            try:
                await self.message.edit(embed=emb, view=None)
            except discord.HTTPException:
                pass


async def run_speed_race(channel: discord.abc.Messageable, bot: discord.Client, db: Database):
    q, answers = random.choice(SPEED_BANK)
    accepted = {_normalize_ar(a) for a in answers}
    try:
        await channel.send(
            embed=MjrmConfig.embed(
                "⚡ سباق السرعة",
                f"**{q}**\nأول إجابة صحيحة تكسب **+40** نقطة (20 ثانية).",
                MjrmConfig.GOLD,
            )
        )
    except discord.HTTPException:
        return

    def check(m: discord.Message) -> bool:
        return not m.author.bot and m.channel == channel and _normalize_ar(m.content) in accepted

    try:
        msg = await bot.wait_for("message", timeout=20.0, check=check)
    except asyncio.TimeoutError:
        try:
            await channel.send(embed=MjrmConfig.embed("⏰ انتهى الوقت", f"الإجابة كانت: **{answers[0]}**", MjrmConfig.DARK))
        except discord.HTTPException:
            pass
        return

    pts = db.add_points(msg.author.id, 40, is_win=True)
    try:
        await channel.send(
            embed=MjrmConfig.embed("🏅 الفائز", f"{msg.author.mention} كسب **+40** (الرصيد: **{pts}**)", MjrmConfig.SUCCESS)
        )
    except discord.HTTPException:
        pass


class _MafiaVoteSelect(discord.ui.Select):
    def __init__(self, game: "MafiaGameView", alive_members: list[discord.Member]):
        options = [
            discord.SelectOption(label=m.display_name[:100], value=str(m.id))
            for m in alive_members[:25]
        ]
        super().__init__(
            placeholder="اختر المشتبه به للتصويت...",
            min_values=1,
            max_values=1,
            options=options,
        )
        self.game = game

    async def callback(self, interaction: discord.Interaction):
        if self.game.phase != "day":
            await interaction.response.send_message("التصويت غير متاح الآن.", ephemeral=True)
            return
        if interaction.user.id not in self.game.alive:
            await interaction.response.send_message("أنت خارج اللعبة.", ephemeral=True)
            return
        target_id = int(self.values[0])
        self.game.votes[interaction.user.id] = target_id
        await interaction.response.send_message(f"✅ تم تسجيل صوتك ضد <@{target_id}>.", ephemeral=True)


class MafiaGameView(discord.ui.View):
    """مافيا تنافسية (قائمة تصويت Select حتى 25 لاعباً + زر إنهاء للمنظم + منع حماية متتالية)."""

    def __init__(self, host_id: int, db: Database, max_cycles: int = 6):
        super().__init__(timeout=None)
        self.host_id = host_id
        self.db = db
        self.max_cycles = max_cycles
        self.players: list[discord.Member] = []
        self.roles: dict[int, str] = {}
        self.alive: set[int] = set()
        self.votes: dict[int, int] = {}
        self.last_protected: int | None = None
        self.phase = "lobby"
        self.cycle = 0
        self.message: discord.Message | None = None
        self._loop_task: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    def lobby_embed(self) -> discord.Embed:
        txt = "\n".join(f"• {p.mention}" for p in self.players) or "لا يوجد لاعبون بعد."
        return MjrmConfig.embed(
            "🕵️ مافيا MJRM Server",
            f"الحد الأدنى **4 لاعبين** (المواطنون vs المافيا + الطبيب).\n\n**المشاركون ({len(self.players)}):**\n{txt}",
            MjrmConfig.PRIMARY,
        )

    @discord.ui.button(label="🎟️ دخول", style=discord.ButtonStyle.success)
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.phase != "lobby" or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("التسجيل مغلق.", ephemeral=True)
            return
        if len(self.players) >= 25:
            await interaction.response.send_message("اكتمل الحد الأقصى (25 لاعباً).", ephemeral=True)
            return
        if any(p.id == interaction.user.id for p in self.players):
            await interaction.response.send_message("أنت مسجل بالفعل.", ephemeral=True)
            return
        self.players.append(interaction.user)
        await interaction.response.edit_message(embed=self.lobby_embed(), view=self)

    @discord.ui.button(label="🎭 بدء المافيا", style=discord.ButtonStyle.primary)
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host_id:
            await interaction.response.send_message("فقط المنظم يمكنه البدء.", ephemeral=True)
            return
        if len(self.players) < 4:
            await interaction.response.send_message("نحتاج 4 لاعبين على الأقل.", ephemeral=True)
            return
        if self.phase != "lobby":
            await interaction.response.send_message("اللعبة بدأت بالفعل.", ephemeral=True)
            return

        self.phase = "day"
        self.cycle = 1
        random.shuffle(self.players)
        mafia_count = max(1, len(self.players) // 3)
        dm_failed: list[str] = []

        for i, p in enumerate(self.players):
            self.alive.add(p.id)
            if i < mafia_count:
                self.roles[p.id] = "mafia"
            elif i == mafia_count:
                self.roles[p.id] = "doctor"
            else:
                self.roles[p.id] = "citizen"
            try:
                role_ar = {"mafia": "🔪 مافيا", "doctor": "🩺 طبيب", "citizen": "👤 مواطن"}[self.roles[p.id]]
                await p.send(embed=MjrmConfig.embed("🎭 دورك في مافيا MJRM", f"دورك السري هو: **{role_ar}**", MjrmConfig.PRIMARY))
            except (discord.Forbidden, discord.HTTPException):
                dm_failed.append(p.display_name)

        self._rebuild_day_view()
        note = f"\n⚠️ تعذّر إرسال الخاص لـ: {', '.join(dm_failed[:5])}." if dm_failed else ""
        await interaction.response.edit_message(
            embed=MjrmConfig.embed(
                f"☀️ النهار {self.cycle} — التصويت",
                f"صوّت ضد المشتبه به من القائمة (30 ثانية).{note}",
                MjrmConfig.GOLD,
            ),
            view=self,
        )
        self.message = interaction.message
        self._loop_task = asyncio.create_task(self._run_game_loop())

    @discord.ui.button(label="🛑 إنهاء", style=discord.ButtonStyle.danger)
    async def end_by_host(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host_id:
            await interaction.response.send_message("فقط المنظم يمكنه إنهاء الفعالية.", ephemeral=True)
            return
        self.phase = "ended"
        if self._loop_task and not self._loop_task.done():
            self._loop_task.cancel()
        await interaction.response.edit_message(
            embed=MjrmConfig.embed("🛑 تم إنهاء المافيا", "أنهى المنظم المباراة.", MjrmConfig.DARK),
            view=None,
        )
        self.stop()

    def _rebuild_day_view(self):
        self.clear_items()
        alive_members = [p for p in self.players if p.id in self.alive]
        if alive_members:
            self.add_item(_MafiaVoteSelect(self, alive_members))
        end_btn = discord.ui.Button(label="🛑 إنهاء", style=discord.ButtonStyle.danger)
        end_btn.callback = self._end_cb
        self.add_item(end_btn)

    async def _end_cb(self, interaction: discord.Interaction):
        if interaction.user.id != self.host_id:
            await interaction.response.send_message("فقط المنظم يمكنه إنهاء الفعالية.", ephemeral=True)
            return
        self.phase = "ended"
        if self._loop_task and not self._loop_task.done():
            self._loop_task.cancel()
        await interaction.response.edit_message(
            embed=MjrmConfig.embed("🛑 تم إنهاء المافيا", "أنهى المنظم المباراة.", MjrmConfig.DARK),
            view=None,
        )
        self.stop()

    async def _safe_edit(self, embed: discord.Embed, view: discord.ui.View | None):
        if not self.message:
            return
        try:
            await self.message.edit(embed=embed, view=view)
        except discord.HTTPException:
            pass

    async def _run_game_loop(self):
        try:
            while self.phase != "ended" and self.cycle <= self.max_cycles:
                await asyncio.sleep(30)
                if self.phase == "ended":
                    break

                async with self._lock:
                    winner_emb = self._resolve_day_and_night()
                    if self.phase == "ended":
                        await self._safe_edit(winner_emb, None)
                        self.stop()
                        break

                    self.cycle += 1
                    if self.cycle > self.max_cycles:
                        self.phase = "ended"
                        await self._safe_edit(
                            MjrmConfig.embed("🏁 انتهت المافيا", f"وصلت اللعبة للحد الأقصى للجولات.\n\n{self._roles_summary()}", MjrmConfig.DARK),
                            None,
                        )
                        self.stop()
                        break

                    self.votes.clear()
                    self.phase = "day"
                    self._rebuild_day_view()
                    await self._safe_edit(winner_emb, self)
        except asyncio.CancelledError:
            pass

    def _roles_summary(self) -> str:
        role_ar = {"mafia": "🔪 مافيا", "doctor": "🩺 طبيب", "citizen": "👤 مواطن"}
        lines = [f"• <@{uid}> — **{role_ar.get(role, role)}**" for uid, role in self.roles.items()]
        return "**كشف الأدوار:**\n" + "\n".join(lines)

    def _resolve_day_and_night(self) -> discord.Embed:
        counts: dict[int, int] = {}
        for target in self.votes.values():
            if target in self.alive:
                counts[target] = counts.get(target, 0) + 1

        eliminated_txt = "لم يتم إقصاء أحد."
        if counts:
            victim_id = max(counts, key=counts.get)
            self.alive.discard(victim_id)
            eliminated_txt = f"⚖️ تم إقصاء <@{victim_id}>."

        winner = self._check_winner_embed(eliminated_txt)
        if winner is not None:
            return winner

        doctors = [uid for uid in self.alive if self.roles[uid] == "doctor"]
        candidates = [uid for uid in self.alive if uid != self.last_protected] or list(self.alive)
        protected = random.choice(candidates) if doctors else None
        self.last_protected = protected

        town_targets = [uid for uid in self.alive if self.roles[uid] != "mafia"]

        night_txt = "🌙 لم تقع إصابة الليلة."
        if town_targets:
            victim = random.choice(town_targets)
            if victim == protected:
                night_txt = "🩺 أنقذ الطبيب الضحية من هجوم الليل!"
            else:
                self.alive.discard(victim)
                night_txt = f"💀 اغتالت المافيا <@{victim}> ليلاً."

        winner = self._check_winner_embed(f"{eliminated_txt}\n{night_txt}")
        if winner is not None:
            return winner

        return MjrmConfig.embed(
            f"☀️ النهار {self.cycle + 1} — التصويت",
            f"{eliminated_txt}\n{night_txt}\n\nصوّت ضد المشتبه به من القائمة (30 ثانية).",
            MjrmConfig.GOLD,
        )

    def _check_winner_embed(self, note: str) -> discord.Embed | None:
        mafia_alive = [uid for uid in self.alive if self.roles[uid] == "mafia"]
        town_alive = [uid for uid in self.alive if self.roles[uid] != "mafia"]
        if not mafia_alive:
            self.phase = "ended"
            for uid in town_alive:
                self.db.add_points(uid, 50, is_win=True)
            return MjrmConfig.embed(
                "🎉 فوز المواطنين!",
                f"{note}\n🪙 **+50** لكل ناجٍ.\n\n{self._roles_summary()}",
                MjrmConfig.SUCCESS,
            )
        if len(mafia_alive) >= len(town_alive):
            self.phase = "ended"
            for uid in mafia_alive:
                self.db.add_points(uid, 60, is_win=True)
            return MjrmConfig.embed(
                "🔪 سيطرة المافيا!",
                f"{note}\n🪙 **+60** للمافيا.\n\n{self._roles_summary()}",
                MjrmConfig.DANGER,
            )
        return None