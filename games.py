import random
import discord
from config import MjrmTheme
from database import Database


class RPSView(discord.ui.View):
    CHOICES = [
        ("rock", "🪨 حجرة"),
        ("paper", "📄 ورقة"),
        ("scissors", "✂️ مقص"),
    ]
    WINS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}

    def __init__(self, author_id: int, db: Database):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.db = db
        self.resolved = False
        self.message: discord.Message | None = None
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
                embed=MjrmTheme.embed("⌛ انتهى الوقت", "لم يتم اختيار حركة.", MjrmTheme.DARK),
                view=self,
            )
        except discord.HTTPException:
            pass

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item):
        try:
            emb = MjrmTheme.embed("⚠️ خطأ", "تعذّر إتمام الجولة.", MjrmTheme.DANGER)
            if interaction.response.is_done():
                await interaction.followup.send(embed=emb, ephemeral=True)
            else:
                await interaction.response.send_message(embed=emb, ephemeral=True)
        except discord.HTTPException:
            pass

    def _make_cb(self, choice: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await interaction.response.send_message(
                    embed=MjrmTheme.embed("⛔ تنبيه", "هذه الجولة ليست لك.", MjrmTheme.DANGER),
                    ephemeral=True,
                )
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
                emb = MjrmTheme.embed(
                    "🤝 تعادل",
                    f"أنت: **{labels[choice]}** | {MjrmTheme.NAME}: **{labels[bot_choice]}**",
                    MjrmTheme.DARK,
                )
            elif self.WINS[choice] == bot_choice:
                pts = self.db.add_points(interaction.user.id, 20, is_win=True)
                emb = MjrmTheme.embed(
                    "🏆 فوز!",
                    f"أنت: **{labels[choice]}** | {MjrmTheme.NAME}: **{labels[bot_choice]}**\n🪙 **+20** (الرصيد: **{pts}**)",
                    MjrmTheme.SUCCESS,
                )
            else:
                emb = MjrmTheme.embed(
                    "💥 خسارة",
                    f"أنت: **{labels[choice]}** | {MjrmTheme.NAME}: **{labels[bot_choice]}**",
                    MjrmTheme.DANGER,
                )
            self.message = interaction.message
            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return cb


class TriviaView(discord.ui.View):
    def __init__(self, author_id: int, question: dict, db: Database, reward: int = 35):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.question = question
        self.db = db
        self.reward = reward
        self.resolved = False
        self.message: discord.Message | None = None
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
                embed=MjrmTheme.embed("⌛ انتهى الوقت", f"الإجابة الصحيحة: **{correct_text}**", MjrmTheme.DARK),
                view=self,
            )
        except discord.HTTPException:
            pass

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item):
        try:
            emb = MjrmTheme.embed("⚠️ خطأ", "تعذّر تسجيل الإجابة.", MjrmTheme.DANGER)
            if interaction.response.is_done():
                await interaction.followup.send(embed=emb, ephemeral=True)
            else:
                await interaction.response.send_message(embed=emb, ephemeral=True)
        except discord.HTTPException:
            pass

    def _make_cb(self, idx: int):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await interaction.response.send_message(
                    embed=MjrmTheme.embed("⛔ تنبيه", "هذا السؤال ليس لك.", MjrmTheme.DANGER),
                    ephemeral=True,
                )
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
                emb = MjrmTheme.embed(
                    "🧠 إجابة صحيحة!",
                    f"الإجابة: **{correct_text}**\n🪙 **+{self.reward}** (الرصيد: **{pts}**)",
                    MjrmTheme.SUCCESS,
                )
            else:
                emb = MjrmTheme.embed(
                    "❌ إجابة خاطئة",
                    f"الصحيح كان: **{correct_text}**",
                    MjrmTheme.DANGER,
                )
            self.message = interaction.message
            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return cb


class BombDefuseView(discord.ui.View):
    """لعبة تفكيك القنبلة: سلك واحد صحيح من 4 أسلاك."""

    WIRES = [
        ("red", "🔴 أحمر", discord.ButtonStyle.danger),
        ("blue", "🔵 أزرق", discord.ButtonStyle.primary),
        ("green", "🟢 أخضر", discord.ButtonStyle.success),
        ("gold", "🟡 ذهبي", discord.ButtonStyle.secondary),
    ]

    def __init__(self, author_id: int, db: Database):
        super().__init__(timeout=25)
        self.author_id = author_id
        self.db = db
        self.resolved = False
        self.message: discord.Message | None = None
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
                embed=MjrmTheme.embed("💥 انتهى الوقت!", f"السلك الصحيح كان **{self._labels[self.safe_wire]}**.", MjrmTheme.DANGER),
                view=self,
            )
        except discord.HTTPException:
            pass

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item):
        try:
            emb = MjrmTheme.embed("⚠️ خطأ", "تعذّر تنفيذ الخطوة.", MjrmTheme.DANGER)
            if interaction.response.is_done():
                await interaction.followup.send(embed=emb, ephemeral=True)
            else:
                await interaction.response.send_message(embed=emb, ephemeral=True)
        except discord.HTTPException:
            pass

    def _make_cb(self, wire: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await interaction.response.send_message(
                    embed=MjrmTheme.embed("⛔ تنبيه", "هذه القنبلة ليست لك.", MjrmTheme.DANGER),
                    ephemeral=True,
                )
                return
            if self.resolved:
                await interaction.response.send_message("تم حسم القنبلة بالفعل.", ephemeral=True)
                return
            self.resolved = True
            for item in self.children:
                item.disabled = True
            if wire == self.safe_wire:
                pts = self.db.add_points(interaction.user.id, 30, is_win=True)
                emb = MjrmTheme.embed("💣 تم التفكيك!", f"أعصاب حديدية! 🪙 **+30** (الرصيد: **{pts}**)", MjrmTheme.SUCCESS)
            else:
                emb = MjrmTheme.embed("💥 انفجار!", f"السلك الصحيح كان **{self._labels[self.safe_wire]}**.", MjrmTheme.DANGER)
            self.message = interaction.message
            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return cb