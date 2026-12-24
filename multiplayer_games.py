import asyncio
import random
import discord
from config import MjrmTheme
from database import Database

RPS_CHOICES = {"rock": "🪨 حجرة", "paper": "📄 ورقة", "scissors": "✂️ مقص"}
RPS_WINS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}

SPEED_BANK = [
    ("أسرع حيوان بري؟", "الفهد"),
    ("عاصمة اليابان؟", "طوكيو"),
    ("كم عدد أضلاع المثلث؟", "3"),
    ("أكبر كوكب في المجموعة الشمسية؟", "المشتري"),
]


class DuelInviteView(discord.ui.View):
    def __init__(self, challenger: discord.Member, opponent: discord.Member, wager: int, db: Database):
        super().__init__(timeout=60)
        self.challenger = challenger
        self.opponent = opponent
        self.wager = wager
        self.db = db

    @discord.ui.button(label="✅ قبول", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.opponent.id:
            await interaction.response.send_message("هذا التحدي لغيرك.", ephemeral=True)
            return
        if self.db.get_points(self.challenger.id) < self.wager or self.db.get_points(self.opponent.id) < self.wager:
            await interaction.response.edit_message(
                embed=MjrmTheme.embed("⚠️ أُلغي", "رصيد أحد اللاعبين غير كافٍ.", MjrmTheme.DANGER),
                view=None,
            )
            self.stop()
            return
        view = DuelPickView(self.challenger, self.opponent, self.wager, self.db)
        emb = MjrmTheme.embed(
            "⚔️ بدأ التحدي 1v1",
            f"{self.challenger.mention} 🆚 {self.opponent.mention}\nالرهان: **{self.wager}** نقطة.",
            MjrmTheme.PRIMARY,
        )
        await interaction.response.edit_message(embed=emb, view=view)
        view.message = interaction.message
        self.stop()

    @discord.ui.button(label="❌ رفض", style=discord.ButtonStyle.danger)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.opponent.id:
            await interaction.response.send_message("هذا التحدي لغيرك.", ephemeral=True)
            return
        await interaction.response.edit_message(
            embed=MjrmTheme.embed("🏳️ رُفض التحدي", f"{self.opponent.mention} رفض التحدي.", MjrmTheme.DARK),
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
        self.message: discord.Message | None = None

    @discord.ui.button(label="🕹️ اختيار سري", style=discord.ButtonStyle.primary)
    async def pick(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in (self.p1.id, self.p2.id):
            await interaction.response.send_message("لست طرفاً في التحدي.", ephemeral=True)
            return
        if interaction.user.id in self.picks:
            await interaction.response.send_message("اخترت مسبقاً.", ephemeral=True)
            return
        await interaction.response.send_message("اختر حركتك:", view=DuelSecretView(self, interaction.user.id), ephemeral=True)

    async def resolve(self):
        if self.done or len(self.picks) < 2:
            return
        self.done = True
        c1, c2 = self.picks[self.p1.id], self.picks[self.p2.id]
        if c1 == c2:
            emb = MjrmTheme.embed("🤝 تعادل", "تم إرجاع الرهان.", MjrmTheme.DARK)
        elif RPS_WINS[c1] == c2:
            self.db.add_points(self.p1.id, self.wager, is_win=True)
            self.db.add_points(self.p2.id, -self.wager)
            emb = MjrmTheme.embed("🏆 فوز", f"{self.p1.mention} كسب **+{self.wager}** نقطة!", MjrmTheme.SUCCESS)
        else:
            self.db.add_points(self.p2.id, self.wager, is_win=True)
            self.db.add_points(self.p1.id, -self.wager)
            emb = MjrmTheme.embed("🏆 فوز", f"{self.p2.mention} كسب **+{self.wager}** نقطة!", MjrmTheme.SUCCESS)
        if self.message:
            await self.message.edit(embed=emb, view=None)


async def run_speed_race(channel: discord.abc.Messageable, bot: discord.Client, db: Database):
    q, ans = random.choice(SPEED_BANK)
    await channel.send(embed=MjrmTheme.embed("⚡ سباق السرعة", f"**{q}**\nأول إجابة صحيحة تكسب **+40** نقطة (20 ثانية).", MjrmTheme.GOLD))

    def check(m: discord.Message) -> bool:
        return not m.author.bot and m.channel == channel and m.content.strip().lower() == ans.lower()

    try:
        msg = await bot.wait_for("message", timeout=20.0, check=check)
    except asyncio.TimeoutError:
        await channel.send(embed=MjrmTheme.embed("⏰ انتهى الوقت", f"الإجابة كانت: **{ans}**", MjrmTheme.DARK))
        return
    pts = db.add_points(msg.author.id, 40, is_win=True)
    await channel.send(embed=MjrmTheme.embed("🏅 الفائز", f"{msg.author.mention} كسب **+40** (الرصيد: **{pts}**)", MjrmTheme.SUCCESS))


class MafiaGameView(discord.ui.View):
    """مافيا كاملة (أدوار سرية + تصويت نهار + هجوم ليل)."""

    def __init__(self, host_id: int, db: Database):
        super().__init__(timeout=60)
        self.host_id = host_id
        self.db = db
        self.players: list[discord.Member] = []
        self.roles: dict[int, str] = {}
        self.alive: set[int] = set()
        self.votes: dict[int, int] = {}
        self.phase = "lobby"
        self.message: discord.Message | None = None

    def lobby_embed(self) -> discord.Embed:
        txt = "\n".join(f"• {p.mention}" for p in self.players) or "لا يوجد لاعبون بعد."
        return MjrmTheme.embed(
            "🕵️ مافيا MJRM Server",
            f"الحد الأدنى **4 لاعبين** (المواطنون vs المافيا + الطبيب).\n\n**المشاركون ({len(self.players)}):**\n{txt}",
            MjrmTheme.PRIMARY,
        )

    @discord.ui.button(label="🎟️ دخول", style=discord.ButtonStyle.success)
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.phase != "lobby" or not isinstance(interaction.user, discord.Member):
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
        self.phase = "day"
        random.shuffle(self.players)
        mafia_count = max(1, len(self.players) // 3)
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
                await p.send(embed=MjrmTheme.embed("🎭 دورك في مافيا MJRM", f"دورك السري هو: **{role_ar}**", MjrmTheme.PRIMARY))
            except discord.Forbidden:
                pass

        self.clear_items()
        self._build_vote_buttons()
        await interaction.response.edit_message(
            embed=MjrmTheme.embed("☀️ مرحلة النهار — التصويت", "صوّت ضد المشتبه به (30 ثانية).", MjrmTheme.GOLD),
            view=self,
        )
        await asyncio.sleep(30)
        await self._resolve_day()

    def _build_vote_buttons(self):
        for p in self.players[:20]:
            if p.id in self.alive:
                btn = discord.ui.Button(label=p.display_name[:25], style=discord.ButtonStyle.secondary)
                btn.callback = self._vote_cb(p.id)
                self.add_item(btn)

    def _vote_cb(self, target_id: int):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id not in self.alive:
                await interaction.response.send_message("أنت خارج اللعبة.", ephemeral=True)
                return
            self.votes[interaction.user.id] = target_id
            await interaction.response.send_message("✅ تم تسجيل صوتك.", ephemeral=True)

        return cb

    async def _resolve_day(self):
        if self.phase == "ended" or not self.message:
            return
        counts: dict[int, int] = {}
        for target in self.votes.values():
            counts[target] = counts.get(target, 0) + 1
        eliminated_txt = "لم يتم إقصاء أحد."
        if counts:
            victim_id = max(counts, key=counts.get)
            self.alive.discard(victim_id)
            eliminated_txt = f"⚖️ تم إقصاء <@{victim_id}>."
        self.votes.clear()
        await self._check_winner_or_night(eliminated_txt)

    async def _check_winner_or_night(self, note: str):
        if not self.message:
            return
        mafia_alive = [uid for uid in self.alive if self.roles[uid] == "mafia"]
        town_alive = [uid for uid in self.alive if self.roles[uid] != "mafia"]
        if not mafia_alive:
            self.phase = "ended"
            for uid in town_alive:
                self.db.add_points(uid, 50, is_win=True)
            await self.message.edit(embed=MjrmTheme.embed("🎉 فوز المواطنين!", f"{note}\n🪙 **+50** لكل ناجٍ.", MjrmTheme.SUCCESS), view=None)
            return
        if len(mafia_alive) >= len(town_alive):
            self.phase = "ended"
            for uid in mafia_alive:
                self.db.add_points(uid, 60, is_win=True)
            await self.message.edit(embed=MjrmTheme.embed("🔪 سيطرة المافيا!", f"{note}\n🪙 **+60** للمافيا.", MjrmTheme.DANGER), view=None)
            return

        # هجوم ليلي مبسط ثم عودة للنهار
        victim = random.choice(town_alive)
        self.alive.discard(victim)
        self.clear_items()
        self._build_vote_buttons()
        await self.message.edit(
            embed=MjrmTheme.embed("🌙 الليل انتهى", f"{note}\n💀 اغتالت المافيا <@{victim}> ليلاً.\n\n☀️ جولة تصويت جديدة!", MjrmTheme.PRIMARY),
            view=self,
        )