import asyncio
import random
from dataclasses import dataclass, field
import discord

from arena_state import ChannelGuard, _is_stop_requested, clear_stop_request
from config import MjrmConfig
from database import Database
from mafia_cards import build_elimination_card, build_endgame_card, build_role_card

ACTIVE_DUEL_USERS: set[int] = set()


class DuelInviteView(discord.ui.View):
    def __init__(self, challenger: discord.Member, opponent: discord.Member, wager: int, db: Database):
        super().__init__(timeout=60)
        self.challenger = challenger
        self.opponent = opponent
        self.wager = wager
        self.db = db
        self.resolved = False

    def _release(self):
        ACTIVE_DUEL_USERS.discard(self.challenger.id)
        ACTIVE_DUEL_USERS.discard(self.opponent.id)

    async def on_timeout(self):
        if not self.resolved:
            self._release()

    @discord.ui.button(label="✅ قبول التحدي", style=discord.ButtonStyle.success)
    async def accept_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.opponent.id:
            await interaction.response.send_message("⛔ هذه الدعوة للخصم فقط.", ephemeral=True)
            return
        if self.resolved:
            return
        self.resolved = True
        self._release()

        c_choice = random.choice(["حجر", "ورقة", "مقص"])
        o_choice = random.choice(["حجر", "ورقة", "مقص"])
        beats = {"حجر": "مقص", "ورقة": "حجر", "مقص": "ورقة"}

        if c_choice == o_choice:
            result = "🤝 تعادل! لم تُخصم أي نقاط."
        elif beats[c_choice] == o_choice:
            self.db.add_points(self.challenger.id, self.wager, is_win=True)
            self.db.add_points(self.opponent.id, -self.wager, is_win=False)
            result = f"🏆 فاز {self.challenger.mention} بـ **{self.wager}** نقطة!"
        else:
            self.db.add_points(self.opponent.id, self.wager, is_win=True)
            self.db.add_points(self.challenger.id, -self.wager, is_win=False)
            result = f"🏆 فاز {self.opponent.mention} بـ **{self.wager}** نقطة!"

        for item in self.children:
            item.disabled = True

        emb = MjrmConfig.embed(
            "⚔️ نتيجة التحدي الثنائي",
            (
                f"{self.challenger.mention}: **{c_choice}**\n"
                f"{self.opponent.mention}: **{o_choice}**\n\n{result}"
            ),
            MjrmConfig.SUCCESS,
        )
        await interaction.response.edit_message(embed=emb, view=self)
        self.stop()

    @discord.ui.button(label="❌ رفض", style=discord.ButtonStyle.danger)
    async def decline_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in (self.opponent.id, self.challenger.id):
            await interaction.response.send_message("⛔ غير مصرح.", ephemeral=True)
            return
        if self.resolved:
            return
        self.resolved = True
        self._release()
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(
            embed=MjrmConfig.embed("❌ تم إلغاء التحدي", "رُفضت الدعوة.", MjrmConfig.DARK),
            view=self,
        )
        self.stop()


class MafiaGameView(discord.ui.View):
    def __init__(self, host_id: int, db: Database):
        super().__init__(timeout=120)
        self.host_id = host_id
        self.db = db
        self.players: list[discord.Member] = []
        self.started = False
        self.message: discord.Message | None = None

    def lobby_embed(self) -> discord.Embed:
        names = "\n".join(f"• {m.mention}" for m in self.players) or "لا يوجد منضمون بعد."
        return MjrmConfig.embed(
            "🎭 لوبي المافيا السريع",
            f"المنشئ: <@{self.host_id}>\nاللاعبون ({len(self.players)}):\n{names}",
            MjrmConfig.PRIMARY,
        )

    @discord.ui.button(label="📥 انضمام", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not isinstance(interaction.user, discord.Member) or interaction.user.bot:
            return
        if interaction.user not in self.players:
            self.players.append(interaction.user)
        await interaction.response.edit_message(embed=self.lobby_embed(), view=self)

    @discord.ui.button(label="🚀 بدء", style=discord.ButtonStyle.primary)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host_id:
            await interaction.response.send_message("⛔ للمنشئ فقط.", ephemeral=True)
            return
        if len(self.players) < 3:
            await interaction.response.send_message("⚠️ نحتاج 3 لاعبين على الأقل.", ephemeral=True)
            return
        self.started = True
        mafia = random.choice(self.players)
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(
            embed=MjrmConfig.embed("🎭 بدأت الجولة", f"تم توزيع الأدوار! المشتبه الأول تحت المراقبة.", MjrmConfig.GOLD),
            view=self,
        )
        for m in self.players:
            role = "مافيا 🔴" if m.id == mafia.id else "مواطن 🟢"
            try:
                await m.send(f"دورك في جولة المافيا: **{role}**")
            except discord.HTTPException:
                pass
        self.stop()


async def run_speed_race(channel: discord.abc.Messageable, bot: discord.Client, db: Database):
    ch_id = getattr(channel, "id", 0)
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(embed=MjrmConfig.embed("⚠️ الروم مشغول", "توجد فعالية نشطة.", MjrmConfig.DANGER))
            return
        prompts = [
            ("اكتب كلمة: **MJRM**", "mjrm"),
            ("اكتب كلمة: **بطولة**", "بطولة"),
            ("اكتب كلمة: **اسطورة**", "اسطورة"),
        ]
        q_text, expected = random.choice(prompts)
        await channel.send(embed=MjrmConfig.embed("⚡ سباق السرعة", f"{q_text}\nلديك **15 ثانية**!", MjrmConfig.GOLD))

        def check(msg: discord.Message) -> bool:
            return msg.channel.id == ch_id and not msg.author.bot and msg.content.strip().lower() == expected

        try:
            msg = await bot.wait_for("message", timeout=15.0, check=check)
            pts = db.add_points(msg.author.id, 40, is_win=True)
            await channel.send(
                embed=MjrmConfig.embed("🏆 فائز السباق", f"الأسرع: {msg.author.mention} (+40) • رصيده: **{pts}**", MjrmConfig.SUCCESS)
            )
        except asyncio.TimeoutError:
            await channel.send(embed=MjrmConfig.embed("⌛ انتهى الوقت", "لم يجب أحد في الوقت المحدد.", MjrmConfig.DARK))
        finally:
            clear_stop_request(ch_id)


@dataclass
class MafiaProSession:
    channel: discord.TextChannel
    host_id: int
    db: Database
    players: dict[int, discord.Member] = field(default_factory=dict)
    roles: dict[int, str] = field(default_factory=dict)
    alive: set[int] = field(default_factory=set)
    started: bool = False
    kill_votes: dict[int, int] = field(default_factory=dict)
    investigated: set[int] = field(default_factory=set)
    healed: dict[int, int] = field(default_factory=dict)
    last_healed_target: dict[int, int] = field(default_factory=dict)
    save_counts: dict[int, int] = field(default_factory=dict)
    mafia_finds: dict[int, int] = field(default_factory=dict)
    day_votes: dict[int, int] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def assign_roles(self) -> None:
        uids = list(self.players.keys())
        random.shuffle(uids)
        mafia_count = 1 if len(uids) < 6 else 2
        self.roles.clear()
        for i, uid in enumerate(uids):
            if i < mafia_count:
                self.roles[uid] = "mafia"
            elif i == mafia_count:
                self.roles[uid] = "detective"
            elif i == mafia_count + 1:
                self.roles[uid] = "doctor"
            else:
                self.roles[uid] = "citizen"
        self.alive = set(uids)

    def winner_team(self) -> str | None:
        mafia_alive = sum(1 for u in self.alive if self.roles.get(u) == "mafia")
        town_alive = len(self.alive) - mafia_alive
        if mafia_alive == 0:
            return "town"
        if mafia_alive >= town_alive:
            return "mafia"
        return None


class MafiaProLobbyView(discord.ui.View):
    def __init__(self, session: MafiaProSession, start_event: asyncio.Event):
        super().__init__(timeout=120)
        self.session = session
        self.start_event = start_event

    @discord.ui.button(label="📥 انضمام", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not isinstance(interaction.user, discord.Member) or interaction.user.bot:
            return
        async with self.session.lock:
            if self.session.started:
                await interaction.response.send_message("⚠️ المباراة بدأت بالفعل.", ephemeral=True)
                return
            self.session.players[interaction.user.id] = interaction.user
            cnt = len(self.session.players)
        await interaction.response.send_message(f"✅ انضممت ({cnt} لاعب).", ephemeral=True)

    @discord.ui.button(label="🚀 بدء المباراة", style=discord.ButtonStyle.primary)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.session.host_id:
            await interaction.response.send_message("⛔ منشئ اللوبي فقط يمكنه البدء.", ephemeral=True)
            return
        if len(self.session.players) < 4:
            await interaction.response.send_message("⚠️ نحتاج 4 لاعبين على الأقل لتفعيل الأدوار الأربعة.", ephemeral=True)
            return
        self.session.started = True
        self.stop()
        await interaction.response.edit_message(view=None)
        self.start_event.set()


class MafiaProNightView(discord.ui.View):
    def __init__(self, session: MafiaProSession, action: str):
        super().__init__(timeout=30)
        self.session = session
        self.action = action
        style = {
            "kill": discord.ButtonStyle.danger,
            "inspect": discord.ButtonStyle.blurple,
            "heal": discord.ButtonStyle.success,
        }[action]

        for uid, member in list(session.players.items())[:20]:
            if uid not in session.alive:
                continue
            btn = discord.ui.Button(
                label=member.display_name[:70],
                style=style,
                custom_id=f"mp_{action}_{uid}",
            )
            btn.callback = self._make_cb(uid)
            self.add_item(btn)

    def _make_cb(self, target_id: int):
        async def handler(interaction: discord.Interaction):
            actor_id = interaction.user.id
            role = self.session.roles.get(actor_id)
            if actor_id not in self.session.alive:
                await interaction.response.send_message("⛔ أنت خارج اللعبة.", ephemeral=True)
                return

            if self.action == "kill":
                if role != "mafia":
                    await interaction.response.send_message("⛔ للمافيا فقط.", ephemeral=True)
                    return
                async with self.session.lock:
                    self.session.kill_votes[actor_id] = target_id
                await interaction.response.send_message("🗡️ تم تسجيل هدف الليل سرّاً.", ephemeral=True)

            elif self.action == "inspect":
                if role != "detective":
                    await interaction.response.send_message("⛔ للمحقق فقط.", ephemeral=True)
                    return
                is_mafia = self.session.roles.get(target_id) == "mafia"
                async with self.session.lock:
                    if actor_id in self.session.investigated:
                        await interaction.response.send_message("ℹ️ لقد أجريت تحقيق هذه الليلة.", ephemeral=True)
                        return
                    self.session.investigated.add(actor_id)
                    if is_mafia:
                        self.session.mafia_finds[actor_id] = self.session.mafia_finds.get(actor_id, 0) + 1
                verdict = "🔴 مشتبه به (مافيا)" if is_mafia else "🟢 بريء (ليس مافيا)"
                await interaction.response.send_message(f"🕵️ نتيجة التحقيق: **{verdict}**", ephemeral=True)

            else:
                if role != "doctor":
                    await interaction.response.send_message("⛔ للدكتور فقط.", ephemeral=True)
                    return
                async with self.session.lock:
                    if self.session.last_healed_target.get(actor_id) == target_id:
                        await interaction.response.send_message("⚠️ لا يمكنك حماية نفس الشخص ليلتين متتاليتين.", ephemeral=True)
                        return
                    self.session.healed[actor_id] = target_id
                await interaction.response.send_message("💉 تم تسجيل الحماية الليلية سرّاً.", ephemeral=True)

        return handler


class MafiaProDayView(discord.ui.View):
    def __init__(self, session: MafiaProSession):
        super().__init__(timeout=35)
        self.session = session
        for uid, member in list(session.players.items())[:20]:
            if uid not in session.alive:
                continue
            btn = discord.ui.Button(
                label=f"طرد {member.display_name[:65]}",
                style=discord.ButtonStyle.secondary,
                custom_id=f"mp_vote_{uid}",
            )
            btn.callback = self._make_cb(uid)
            self.add_item(btn)

    def _make_cb(self, target_id: int):
        async def handler(interaction: discord.Interaction):
            voter_id = interaction.user.id
            if voter_id not in self.session.alive:
                await interaction.response.send_message("⛔ الأحياء فقط يصوّتون.", ephemeral=True)
                return
            async with self.session.lock:
                self.session.day_votes[voter_id] = target_id
            await interaction.response.send_message("🗳️ تم تسجيل صوتك.", ephemeral=True)

        return handler


async def run_mafia_pro(channel: discord.TextChannel, host_id: int, db: Database):
    ch_id = channel.id
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(
                embed=MjrmConfig.embed("⚠️ الروم مشغول", "توجد فعالية نشطة. استخدم `/ايقاف`.", MjrmConfig.DANGER)
            )
            return

        session = MafiaProSession(channel=channel, host_id=host_id, db=db)
        start_event = asyncio.Event()
        lobby_view = MafiaProLobbyView(session, start_event)

        await channel.send(
            embed=MjrmConfig.embed(
                "🕵️‍♂️ Mafia Pro — بطولة MJRM Server",
                "الأدوار الأربعة: **المافيا** • **المحقق** • **الدكتور** • **المواطن**\nبطاقات صور خاصة لكل دور + إقصاء + لوحة ختامية + منافسة نقاط.",
                MjrmConfig.PRIMARY,
            ),
            view=lobby_view,
        )

        try:
            for _ in range(120):
                if start_event.is_set() or _is_stop_requested(ch_id):
                    break
                await asyncio.sleep(1)

            if not start_event.is_set():
                await channel.send(embed=MjrmConfig.embed("⌛ انتهى وقت اللوبي", "لم يكتمل العدد.", MjrmConfig.DARK))
                return

            session.assign_roles()

            for uid, member in session.players.items():
                role = session.roles[uid]
                buf = await build_role_card(member.display_name, member.display_avatar.url, role, MjrmConfig.SERVER_NAME)
                file = discord.File(fp=buf, filename=f"role_{uid}.png")
                try:
                    await member.send(file=file)
                except discord.HTTPException:
                    await channel.send(content=member.mention, file=file)

            winner: str | None = None
            round_num = 0

            while winner is None and not _is_stop_requested(ch_id):
                round_num += 1
                session.kill_votes.clear()
                session.investigated.clear()
                session.healed.clear()

                await channel.send(
                    embed=MjrmConfig.embed(f"🌙 الليلة {round_num}", "المافيا تهاجم، المحقق يفحص، والدكتور يحمي (30s).", MjrmConfig.DARK),
                    view=MafiaProNightView(session, "kill"),
                )
                await channel.send(
                    embed=MjrmConfig.embed("🕵️ لوحة المحقق", "اختر لاعباً لفحصه سرّاً.", MjrmConfig.PRIMARY),
                    view=MafiaProNightView(session, "inspect"),
                )
                await channel.send(
                    embed=MjrmConfig.embed("💉 لوحة الدكتور", "اختر لاعباً لحمايته هذه الليلة.", MjrmConfig.SUCCESS),
                    view=MafiaProNightView(session, "heal"),
                )

                for _ in range(30):
                    if _is_stop_requested(ch_id):
                        break
                    await asyncio.sleep(1)

                if _is_stop_requested(ch_id):
                    break

                for doc_id, target_id in session.healed.items():
                    session.last_healed_target[doc_id] = target_id

                protected_targets = set(session.healed.values())
                if session.kill_votes:
                    victim_id = max(
                        set(session.kill_votes.values()),
                        key=lambda t: list(session.kill_votes.values()).count(t),
                    )
                    if victim_id in protected_targets:
                        for doc_id, doc_target in session.healed.items():
                            if doc_target == victim_id:
                                session.save_counts[doc_id] = session.save_counts.get(doc_id, 0) + 1
                        await channel.send(
                            embed=MjrmConfig.embed("💉 نجاة إعجازية!", "الدكتور أنقذ الهدف في اللحظة الأخيرة!", MjrmConfig.SUCCESS)
                        )
                    elif victim_id in session.alive:
                        session.alive.remove(victim_id)
                        victim = session.players[victim_id]
                        ebuf = await build_elimination_card(
                            victim.display_name,
                            victim.display_avatar.url,
                            "هجوم ليلي",
                            session.roles[victim_id],
                            MjrmConfig.SERVER_NAME,
                        )
                        await channel.send(file=discord.File(fp=ebuf, filename=f"elim_n_{victim_id}.png"))

                winner = session.winner_team()
                if winner is not None or _is_stop_requested(ch_id):
                    break

                session.day_votes.clear()
                await channel.send(
                    embed=MjrmConfig.embed(f"☀️ نهار الجولة {round_num}", "صوّتوا لإقصاء المشتبه به (35s).", MjrmConfig.GOLD),
                    view=MafiaProDayView(session),
                )

                for _ in range(35):
                    if _is_stop_requested(ch_id):
                        break
                    await asyncio.sleep(1)

                if _is_stop_requested(ch_id):
                    break

                if session.day_votes:
                    target_id = max(
                        set(session.day_votes.values()),
                        key=lambda t: list(session.day_votes.values()).count(t),
                    )
                    if target_id in session.alive:
                        session.alive.remove(target_id)
                        target = session.players[target_id]
                        ebuf = await build_elimination_card(
                            target.display_name,
                            target.display_avatar.url,
                            "تصويت المدينة",
                            session.roles[target_id],
                            MjrmConfig.SERVER_NAME,
                        )
                        await channel.send(file=discord.File(fp=ebuf, filename=f"elim_d_{target_id}.png"))

                winner = session.winner_team()

            if winner is None:
                await channel.send(embed=MjrmConfig.embed("🛑 تم إيقاف Mafia Pro", "انتهت المباراة مبكراً.", MjrmConfig.DARK))
                return

            rows: list[tuple[str, str, bool, int]] = []
            for uid, member in session.players.items():
                role = session.roles[uid]
                won = (role == "mafia" and winner == "mafia") or (role != "mafia" and winner == "town")
                bonus = session.save_counts.get(uid, 0) * 25 + session.mafia_finds.get(uid, 0) * 15
                pts = (60 if won else 15) + bonus
                db.add_points(uid, pts, is_win=won)
                rows.append((member.display_name, role, won, pts))

            mvp_parts = []
            if session.save_counts:
                best_doc = max(session.save_counts.items(), key=lambda x: x[1])
                mvp_parts.append(f"💉 أفضل دكتور: {session.players[best_doc[0]].display_name} ({best_doc[1]} إنقاذ)")
            if session.mafia_finds:
                best_det = max(session.mafia_finds.items(), key=lambda x: x[1])
                mvp_parts.append(f"🕵️ أفضل محقق: {session.players[best_det[0]].display_name} ({best_det[1]} كشف)")
            mvp_line = " • ".join(mvp_parts) if mvp_parts else "🏅 منافسة شرسة بين الأصدقاء"

            end_buf = await build_endgame_card(winner, rows, mvp_line, MjrmConfig.SERVER_NAME)
            await channel.send(file=discord.File(fp=end_buf, filename="mafia_endgame.png"))
        finally:
            clear_stop_request(ch_id)