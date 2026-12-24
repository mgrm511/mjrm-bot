import random
import discord
from config import MjrmConfig
from database import Database


class _BaseGameView(discord.ui.View):
    def __init__(self, author_id: int, db: Database, timeout: float):
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.db = db
        self.resolved = False
        self.message: discord.Message | None = None

    async def _reject_other(self, interaction: discord.Interaction, msg: str):
        await interaction.response.send_message(
            embed=MjrmConfig.embed("⛔ تنبيه", msg, MjrmConfig.DANGER),
            ephemeral=True,
        )

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item
    ):
        try:
            emb = MjrmConfig.embed("⚠️ خطأ", "تعذّر تسجيل التفاعل، حاول مجدداً.", MjrmConfig.DANGER)
            if interaction.response.is_done():
                await interaction.followup.send(embed=emb, ephemeral=True)
            else:
                await interaction.response.send_message(embed=emb, ephemeral=True)
        except discord.HTTPException:
            pass


class RPSView(_BaseGameView):
    CHOICES = [
        ("rock", "🪨 حجرة"),
        ("paper", "📄 ورقة"),
        ("scissors", "✂️ مقص"),
    ]
    WINS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}

    def __init__(self, author_id: int, db: Database):
        super().__init__(author_id=author_id, db=db, timeout=30)
        for key, label in self.CHOICES:
            btn = discord.ui.Button(label=label, style=discord.ButtonStyle.secondary)
            btn.callback = self._make_cb(key)
            self.add_item(btn)

    async def on_timeout(self):
        if self.resolved or not self.message:
            return
        self.resolved = True
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(
                embed=MjrmConfig.embed("⌛ انتهى الوقت", "لم يتم اختيار حركة.", MjrmConfig.DARK),
                view=self,
            )
        except discord.HTTPException:
            pass

    def _make_cb(self, choice: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await self._reject_other(interaction, "هذه الجولة ليست لك.")
                return
            if self.resolved:
                await interaction.response.send_message("انتهت هذه الجولة بالفعل.", ephemeral=True)
                return
            self.resolved = True
            bot_choice = random.choice([k for k, _ in self.CHOICES])
            labels = dict(self.CHOICES)
            for item in self.children:
                item.disabled = True

            if choice == bot_choice:
                emb = MjrmConfig.embed(
                    "🤝 تعادل",
                    f"أنت: **{labels[choice]}** | {MjrmConfig.NAME}: **{labels[bot_choice]}**",
                    MjrmConfig.DARK,
                )
            elif self.WINS[choice] == bot_choice:
                info = self.db.get_player(interaction.user.id)
                streak_bonus = min((info["win_streak"] + 1) * 3, 15)
                reward = 20 + streak_bonus
                pts = self.db.add_points(interaction.user.id, reward, is_win=True)
                emb = MjrmConfig.embed(
                    "🏆 فوز!",
                    (
                        f"أنت: **{labels[choice]}** | {MjrmConfig.NAME}: **{labels[bot_choice]}**\n"
                        f"🪙 **+{reward}** (الرصيد: **{pts}**)"
                    ),
                    MjrmConfig.SUCCESS,
                )
            else:
                emb = MjrmConfig.embed(
                    "💥 خسارة",
                    f"أنت: **{labels[choice]}** | {MjrmConfig.NAME}: **{labels[bot_choice]}**",
                    MjrmConfig.DANGER,
                )
            self.message = interaction.message
            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return cb


class TriviaView(_BaseGameView):
    def __init__(self, author_id: int, question: dict, db: Database, reward: int = 35):
        super().__init__(author_id=author_id, db=db, timeout=30)
        self.question = question
        self.reward = reward
        for idx, opt in enumerate(question["options"]):
            btn = discord.ui.Button(label=str(opt)[:80], style=discord.ButtonStyle.primary)
            btn.callback = self._make_cb(idx)
            self.add_item(btn)

    async def on_timeout(self):
        if self.resolved or not self.message:
            return
        self.resolved = True
        for item in self.children:
            item.disabled = True
        correct_text = self.question["options"][self.question["answer"]]
        try:
            await self.message.edit(
                embed=MjrmConfig.embed("⌛ انتهى الوقت", f"الإجابة الصحيحة: **{correct_text}**", MjrmConfig.DARK),
                view=self,
            )
        except discord.HTTPException:
            pass

    def _make_cb(self, idx: int):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await self._reject_other(interaction, "هذا السؤال ليس لك.")
                return
            if self.resolved:
                await interaction.response.send_message("تم حسم هذا السؤال بالفعل.", ephemeral=True)
                return
            self.resolved = True
            for item in self.children:
                item.disabled = True

            correct = self.question["answer"]
            correct_text = self.question["options"][correct]
            if idx == correct:
                pts = self.db.add_points(interaction.user.id, self.reward, is_win=True)
                emb = MjrmConfig.embed(
                    "🧠 إجابة صحيحة!",
                    f"الإجابة: **{correct_text}**\n🪙 **+{self.reward}** (الرصيد: **{pts}**)",
                    MjrmConfig.SUCCESS,
                )
            else:
                emb = MjrmConfig.embed(
                    "❌ إجابة خاطئة",
                    f"الصحيح كان: **{correct_text}**",
                    MjrmConfig.DANGER,
                )
            self.message = interaction.message
            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return cb


class BombDefuseView(_BaseGameView):
    WIRES = [
        ("red", "🔴 أحمر", discord.ButtonStyle.danger),
        ("blue", "🔵 أزرق", discord.ButtonStyle.primary),
        ("green", "🟢 أخضر", discord.ButtonStyle.success),
        ("gold", "🟡 ذهبي", discord.ButtonStyle.secondary),
    ]

    def __init__(self, author_id: int, db: Database):
        super().__init__(author_id=author_id, db=db, timeout=25)
        self.safe_wire = random.choice([w[0] for w in self.WIRES])
        self._labels = {w[0]: w[1] for w in self.WIRES}
        for wire, label, style in self.WIRES:
            btn = discord.ui.Button(label=label, style=style)
            btn.callback = self._make_cb(wire)
            self.add_item(btn)

    async def on_timeout(self):
        if self.resolved or not self.message:
            return
        self.resolved = True
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(
                embed=MjrmConfig.embed(
                    "💥 انتهى الوقت!",
                    f"السلك الصحيح كان **{self._labels[self.safe_wire]}**.",
                    MjrmConfig.DANGER,
                ),
                view=self,
            )
        except discord.HTTPException:
            pass

    def _make_cb(self, wire: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await self._reject_other(interaction, "هذه القنبلة ليست لك.")
                return
            if self.resolved:
                await interaction.response.send_message("تم حسم القنبلة بالفعل.", ephemeral=True)
                return
            self.resolved = True
            for item in self.children:
                item.disabled = True
            if wire == self.safe_wire:
                pts = self.db.add_points(interaction.user.id, 30, is_win=True)
                emb = MjrmConfig.embed(
                    "💣 تم التفكيك!",
                    f"أعصاب حديدية! 🪙 **+30** (الرصيد: **{pts}**)",
                    MjrmConfig.SUCCESS,
                )
            else:
                emb = MjrmConfig.embed(
                    "💥 انفجار!",
                    f"السلك الصحيح كان **{self._labels[self.safe_wire]}**.",
                    MjrmConfig.DANGER,
                )
            self.message = interaction.message
            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return cb