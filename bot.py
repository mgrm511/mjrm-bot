import os
import io
import json
import random
import asyncio
import aiohttp
from PIL import Image, ImageDraw, ImageFont
import discord
from discord import app_commands
from discord.ext import commands

DATA_FILE = "scores.json"

def load_scores() -> dict:
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_scores(scores: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(scores, f, indent=4, ensure_ascii=False)

def add_points(user_id: int, amount: int) -> int:
    scores = load_scores()
    uid = str(user_id)
    scores[uid] = max(0, scores.get(uid, 0) + amount)
    save_scores(scores)
    return scores[uid]

ROLE_VISUALS = {
    "مافيا": ("MAFIA", (220, 38, 38), "Eliminate citizens secretly at night"),
    "طبيب": ("DOCTOR", (22, 163, 74), "Protect one player every night"),
    "محقق": ("DETECTIVE", (37, 99, 235), "Investigate suspects every night"),
    "مواطن": ("CITIZEN", (217, 119, 6), "Vote out the Mafia during the day")
}

async def create_role_card(member: discord.Member, role_key: str) -> discord.File:
    title_en, accent_color, subtitle_en = ROLE_VISUALS[role_key]
    img = Image.new("RGBA", (650, 260), (18, 20, 28, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 649, 259], outline=accent_color, width=5)
    draw.rectangle([0, 0, 18, 260], fill=accent_color)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(member.display_avatar.replace(size=256).url) as resp:
                avatar_bytes = await resp.read()
        avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((140, 140))
    except Exception:
        avatar_img = Image.new("RGBA", (140, 140), accent_color)
    mask = Image.new("L", (140, 140), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 140, 140), fill=255)
    draw.ellipse((40, 55, 190, 205), fill=accent_color)
    img.paste(avatar_img, (45, 60), mask)
    try:
        fb, fr, fn, fs = ImageFont.load_default(18), ImageFont.load_default(32), ImageFont.load_default(22), ImageFont.load_default(16)
    except TypeError:
        fb = fr = fn = fs = ImageFont.load_default()
    draw.text((220, 30), "MJRM GAMES - SECRET ROLE CARD", fill=(160, 170, 190), font=fb)
    draw.text((220, 75), title_en, fill=accent_color, font=fr)
    draw.text((220, 130), f"Player: {member.display_name[:22]}", fill=(255, 255, 255), font=fn)
    draw.text((220, 175), subtitle_en, fill=(200, 205, 215), font=fs)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return discord.File(fp=buf, filename="mjrm_role_card.png")

class RPSChallengeView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member | None):
        super().__init__(timeout=60)
        self.p1, self.p2, self.choices = p1, p2, {}

    async def handle_choice(self, interaction: discord.Interaction, choice: str):
        uid = interaction.user.id
        if uid not in ([self.p1.id] + ([self.p2.id] if self.p2 else [])):
            await interaction.response.send_message("❌ هذه الجولة ليست لك!", ephemeral=True); return
        if self.p2 is None:
            bc = random.choice(["حجرة", "ورقة", "مقص"])
            res, col = self.evaluate(choice, bc, self.p1.display_name, "البوت 🤖", self.p1.id, None)
            for c in self.children: c.disabled = True
            await interaction.response.edit_message(embed=discord.Embed(title="🎮 Mjrm Games | حجرة ورقة مقص", description=f"**{self.p1.display_name}**: `{choice}`\n**البوت 🤖**: `{bc}`\n\n{res}", color=col), view=self)
        else:
            if uid in self.choices:
                await interaction.response.send_message("✅ اخترت حركتك بالفعل!", ephemeral=True); return
            self.choices[uid] = choice
            if len(self.choices) < 2:
                await interaction.response.send_message(f"✅ تم تسجيل اختيارك (`{choice}`). بانتظار الخصم!", ephemeral=True)
            else:
                c1, c2 = self.choices[self.p1.id], self.choices[self.p2.id]
                res, col = self.evaluate(c1, c2, self.p1.display_name, self.p2.display_name, self.p1.id, self.p2.id)
                for c in self.children: c.disabled = True
                await interaction.response.edit_message(embed=discord.Embed(title="⚔️ Mjrm Games | تحدي", description=f"**{self.p1.display_name}**: `{c1}`\n**{self.p2.display_name}**: `{c2}`\n\n{res}", color=col), view=self)

    def evaluate(self, c1, c2, n1, n2, id1, id2):
        if c1 == c2: return "🤝 **تعادل!**", discord.Color.light_grey()
        if (c1 == "حجرة" and c2 == "مقص") or (c1 == "ورقة" and c2 == "حجرة") or (c1 == "مقص" and c2 == "ورقة"):
            return f"🏆 **فاز {n1}!** (+20 نقطة، رصيده: `{add_points(id1, 20)}`)", discord.Color.green()
        if id2: return f"🏆 **فاز {n2}!** (+20 نقطة، رصيده: `{add_points(id2, 20)}`)", discord.Color.green()
        return "😢 **فاز البوت!**", discord.Color.red()

    @discord.ui.button(label="حجرة", emoji="🪨", style=discord.ButtonStyle.secondary)
    async def rock(self, i: discord.Interaction, b: discord.ui.Button): await self.handle_choice(i, "حجرة")

    @discord.ui.button(label="ورقة", emoji="📄", style=discord.ButtonStyle.primary)
    async def paper(self, i: discord.Interaction, b: discord.ui.Button): await self.handle_choice(i, "ورقة")

    @discord.ui.button(label="مقص", emoji="✂️", style=discord.ButtonStyle.danger)
    async def scissors(self, i: discord.Interaction, b: discord.ui.Button): await self.handle_choice(i, "مقص")

class XOButton(discord.ui.Button):
    def __init__(self, row: int, col: int):
        super().__init__(label="➖", style=discord.ButtonStyle.secondary, row=row)
        self.r, self.c = row, col

    async def callback(self, interaction: discord.Interaction):
        v: XOView = self.view
        if interaction.user.id != v.turn_id or v.board[self.r][self.c] != "":
            await interaction.response.send_message("❌ ليس دورك!", ephemeral=True); return
        sym = "X" if v.turn_id == v.p1.id else "O"
        v.board[self.r][self.c] = sym
        self.label, self.style, self.disabled = ("❌" if sym == "X" else "⭕"), (discord.ButtonStyle.danger if sym == "X" else discord.ButtonStyle.primary), True
        if w := v.check_winner(): await v.end_game(interaction, w); return
        if v.p2 is None:
            br, bc = v.bot_move()
            v.board[br][bc] = "O"
            for it in v.children:
                if isinstance(it, XOButton) and it.r == br and it.c == bc:
                    it.label, it.style, it.disabled = "⭕", discord.ButtonStyle.primary, True
            if w := v.check_winner(): await v.end_game(interaction, w); return
            await interaction.response.edit_message(content=f"🎮 **دورك يا {v.p1.mention} (❌):**", view=v)
        else:
            v.turn_id = v.p2.id if v.turn_id == v.p1.id else v.p1.id
            np = v.p2 if v.turn_id == v.p2.id else v.p1
            await interaction.response.edit_message(content=f"🎮 **الدور الآن على: {np.mention}**", view=v)

class XOView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member | None):
        super().__init__(timeout=120)
        self.p1, self.p2, self.turn_id = p1, p2, p1.id
        self.board = [["" for _ in range(3)] for _ in range(3)]
        for r in range(3):
            for c in range(3): self.add_item(XOButton(r, c))

    def bot_move(self):
        empty = [(r, c) for r in range(3) for c in range(3) if self.board[r][c] == ""]
        for s in ("O", "X"):
            for r, c in empty:
                self.board[r][c] = s
                if self.check_winner() == s: self.board[r][c] = ""; return r, c
                self.board[r][c] = ""
        return random.choice(empty)

    def check_winner(self):
        lines = [self.board[i] for i in range(3)] + [[self.board[0][i], self.board[1][i], self.board[2][i]] for i in range(3)] + [[self.board[0][0], self.board[1][1], self.board[2][2]], [self.board[0][2], self.board[1][1], self.board[2][0]]]
        for l in lines:
            if l == ["X", "X", "X"]: return "X"
            if l == ["O", "O", "O"]: return "O"
        return "Tie" if all(self.board[r][c] != "" for r in range(3) for c in range(3)) else None

    async def end_game(self, interaction: discord.Interaction, w: str):
        for c in self.children: c.disabled = True
        if w == "X": msg = f"🏆 **فاز {self.p1.mention}!** (+35 نقطة، رصيده: `{add_points(self.p1.id, 35)}`)"
        elif w == "O": msg = f"🏆 **فاز {self.p2.mention}!** (+35 نقطة، رصيده: `{add_points(self.p2.id, 35)}`)" if self.p2 else "🤖 **فاز البوت!**"
        else:
            add_points(self.p1.id, 10)
            if self.p2: add_points(self.p2.id, 10)
            msg = "🤝 **تعادل!** (+10 نقاط لكل لاعب)"
        await interaction.response.edit_message(content=msg, view=self)

class GuessButton(discord.ui.Button):
    def __init__(self, num: int):
        super().__init__(label=str(num), style=discord.ButtonStyle.secondary, row=(num - 1) // 5)
        self.num = num

    async def callback(self, interaction: discord.Interaction):
        v: GuessView = self.view
        if interaction.user.id != v.author_id: await interaction.response.send_message("❌ ليست لك!", ephemeral=True); return
        if self.num == v.secret:
            for c in v.children: c.disabled = True
            self.style = discord.ButtonStyle.success
            await interaction.response.edit_message(content=f"🎯 **صحيح! الرقم `{v.secret}`.** (+25 نقطة، رصيدك: `{add_points(interaction.user.id, 25)}`)", view=v)
        else:
            v.attempts -= 1
            self.disabled, self.style = True, discord.ButtonStyle.danger
            if v.attempts <= 0:
                for c in v.children: c.disabled = True
                await interaction.response.edit_message(content=f"❌ **انتهت المحاولات!** الرقم كان `{v.secret}`.", view=v)
            else:
                hint = "أكبر ⬆️" if self.num < v.secret else "أصغر ⬇️"
                await interaction.response.edit_message(content=f"🔢 خطأ! الرقم **{hint}** من `{self.num}` (باقي {v.attempts} محاولات)", view=v)

class GuessView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id, self.secret, self.attempts = author_id, random.randint(1, 10), 3
        for n in range(1, 11): self.add_item(GuessButton(n))

class WYRView(discord.ui.View):
    def __init__(self, q1: str, q2: str):
        super().__init__(timeout=300)
        self.q1, self.q2, self.v1, self.v2 = q1, q2, set(), set()

    def build_embed(self):
        c1, c2 = len(self.v1), len(self.v2)
        tot = c1 + c2
        p1, p2 = (round((c1 / tot) * 100) if tot else 0), (round((c2 / tot) * 100) if tot else 0)
        e = discord.Embed(title="🤔 Mjrm Games | لو خيروك...", color=discord.Color.blurple())
        e.add_field(name="1️⃣ الخيار الأول", value=f"**{self.q1}** (`{p1}%` | {c1} صوت)", inline=False)
        e.add_field(name="2️⃣ الخيار الثاني", value=f"**{self.q2}** (`{p2}%` | {c2} صوت)", inline=False)
        return e

    @discord.ui.button(label="الخيار الأول", emoji="1️⃣", style=discord.ButtonStyle.primary)
    async def opt1(self, i: discord.Interaction, b: discord.ui.Button):
        self.v2.discard(i.user.id); self.v1.add(i.user.id)
        await i.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="الخيار الثاني", emoji="2️⃣", style=discord.ButtonStyle.success)
    async def opt2(self, i: discord.Interaction, b: discord.ui.Button):
        self.v1.discard(i.user.id); self.v2.add(i.user.id)
        await i.response.edit_message(embed=self.build_embed(), view=self)

class RouletteView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id = author_id

    @discord.ui.button(label="لف العجلة!", emoji="🎰", style=discord.ButtonStyle.success)
    async def spin(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id != self.author_id: await i.response.send_message("❌ ليست لك!", ephemeral=True); return
        txt, pts, col = random.choice([("💎 جائزة كبرى! +60 نقطة", 60, discord.Color.gold()), ("🍀 حظ رائع! +30 نقطة", 30, discord.Color.green()), ("🪙 +15 نقطة", 15, discord.Color.blue()), ("💨 0 نقطة!", 0, discord.Color.red())])
        b.disabled, b.label = True, "تم"
        await i.response.edit_message(embed=discord.Embed(title="🎰 Mjrm Games | روليت", description=f"{txt}\n💰 رصيدك: **{add_points(i.user.id, pts)}**", color=col), view=self)

ROLE_INFO = {
    "مافيا": ("🔪 مافيا (Mafia)", "اقضِ على المواطنين سراً في الليل!"),
    "طبيب": ("💉 طبيب (Doctor)", "احمِ لاعباً كل ليلة من المافيا!"),
    "محقق": ("🔍 محقق (Detective)", "افحص هوية لاعب كل ليلة!"),
    "مواطن": ("🛡️ مواطن (Citizen)", "صوّت لطرد المافيا في النهار!")
}

class MafiaNightSelect(discord.ui.Select):
    def __init__(self, game: "MafiaGameView", actor_id: int, role: str):
        self.game, self.actor_id, self.role = game, actor_id, role
        opts = [discord.SelectOption(label=m.display_name, value=str(pid), emoji="🎯") for pid, m in game.alive.items() if not (role == "مافيا" and game.roles[pid] == "مافيا") and not (role == "محقق" and pid == actor_id)]
        super().__init__(placeholder="اختر هدفك لهذه الليلة...", min_values=1, max_values=1, options=opts)

    async def callback(self, i: discord.Interaction):
        if i.user.id != self.actor_id: return
        tid = int(self.values[0])
        tm = self.game.alive[tid]
        if self.role == "مافيا":
            self.game.night_actions["kill"] = tid
            msg = f"🔪 تم اختيار **{tm.display_name}** للاغتيال."
        elif self.role == "طبيب":
            self.game.night_actions["save"] = tid
            msg = f"💉 ستحمي **{tm.display_name}** الليلة."
        else:
            self.game.night_actions["investigate"] = tid
            msg = f"🔍 **{tm.display_name}**: " + ("🔪 **مافيا!**" if self.game.roles[tid] == "مافيا" else "🛡️ **بريء.**")
        self.disabled = True
        await i.response.edit_message(content=msg, view=self.view)
        await self.game.check_night_complete()

class MafiaNightActionView(discord.ui.View):
    def __init__(self, game: "MafiaGameView", actor_id: int, role: str):
        super().__init__(timeout=60)
        self.add_item(MafiaNightSelect(game, actor_id, role))

class MafiaDayVoteSelect(discord.ui.Select):
    def __init__(self, game: "MafiaGameView"):
        self.game = game
        opts = [discord.SelectOption(label=m.display_name, value=str(pid), emoji="⚖️") for pid, m in game.alive.items()] + [discord.SelectOption(label="تخطي التصويت", value="skip", emoji="⏭️")]
        super().__init__(placeholder="صوّت لطرد المشتبه به...", min_values=1, max_values=1, options=opts)

    async def callback(self, i: discord.Interaction):
        uid = i.user.id
        if uid not in self.game.alive or uid in self.game.day_votes:
            await i.response.send_message("⚠️ لا يمكنك التصويت الآن!", ephemeral=True); return
        self.game.day_votes[uid] = self.values[0]
        if len(self.game.day_votes) < len(self.game.alive):
            await i.response.send_message(f"🗳️ تم التصويت ({len(self.game.day_votes)}/{len(self.game.alive)})", ephemeral=True)
        else:
            self.disabled = True
            await i.response.edit_message(view=self.view)
            await self.game.resolve_day_votes()

class MafiaDayVoteView(discord.ui.View):
    def __init__(self, game: "MafiaGameView"):
        super().__init__(timeout=90)
        self.add_item(MafiaDayVoteSelect(game))

class MafiaGameView(discord.ui.View):
    def __init__(self, host: discord.Member, players: dict[int, discord.Member]):
        super().__init__(timeout=600)
        self.host, self.all_players, self.alive = host, dict(players), dict(players)
        self.roles, self.phase, self.round_num, self.night_actions, self.day_votes, self.night_resolved, self.channel = {}, "night", 1, {}, {}, False, None
        pids = list(self.all_players.keys()); random.shuffle(pids)
        mc = 2 if len(pids) >= 7 else 1
        idx = 0
        for _ in range(mc): self.roles[pids[idx]] = "مافيا"; idx += 1
        if idx < len(pids): self.roles[pids[idx]] = "طبيب"; idx += 1
        if idx < len(pids) and len(pids) >= 5: self.roles[pids[idx]] = "محقق"; idx += 1
        while idx < len(pids): self.roles[pids[idx]] = "مواطن"; idx += 1

    async def check_night_complete(self):
        if self.night_resolved: return
        needed = {k for k, r in [("kill", "مافيا"), ("save", "طبيب"), ("investigate", "محقق")] if any(self.roles[p] == r for p in self.alive)}
        if needed.issubset(set(self.night_actions.keys())):
            self.night_resolved = True; await self.resolve_night()

    async def resolve_night(self):
        kid, sid = self.night_actions.get("kill"), self.night_actions.get("save")
        if kid and kid == sid: story = f"☀️ **اليوم {self.round_num}:** 💉 أنقذ الطبيب {self.alive[kid].mention} من المافيا!"
        elif kid and kid in self.alive:
            v = self.alive.pop(kid)
            story = f"☀️ **اليوم {self.round_num}:** 💀 تم اغتيال {v.mention}! دوره: **{ROLE_INFO[self.roles[kid]][0]}**"
        else: story = f"☀️ **اليوم {self.round_num}:** مرت الليلة بسلام."
        await self.channel.send(story)
        if await self.check_win(): return
        self.phase, self.day_votes = "day", {}
        al = " ، ".join([m.mention for m in self.alive.values()])
        await self.channel.send(embed=discord.Embed(title=f"⚖️ محكمة المدينة — اليوم {self.round_num}", description=f"**الأحياء:** {al}", color=discord.Color.orange()), view=MafiaDayVoteView(self))

    async def resolve_day_votes(self):
        counts = {}
        for c in self.day_votes.values(): counts[c] = counts.get(c, 0) + 1
        top = max(counts, key=counts.get)
        if top == "skip": await self.channel.send("⏭️ **تم تخطي التصويت.**")
        else:
            eid = int(top)
            if eid in self.alive:
                ex = self.alive.pop(eid)
                await self.channel.send(f"🔨 **تم طرد {ex.mention}!** دوره: **{ROLE_INFO[self.roles[eid]][0]}**")
        if await self.check_win(): return
        self.round_num += 1; self.phase, self.night_actions, self.night_resolved = "night", {}, False
        await self.channel.send(embed=discord.Embed(title=f"🌙 حلّ الليل — الجولة {self.round_num}", description="نفذوا مهامكم الليلية بالأسفل!", color=discord.Color.dark_blue()), view=self)

    async def check_win(self) -> bool:
        mafias = [p for p in self.alive if self.roles[p] == "مافيا"]
        citizens = [p for p in self.alive if self.roles[p] != "مافيا"]
        if not mafias:
            for pid, r in self.roles.items():
                if r != "مافيا": add_points(pid, 60)
            s = "\n".join([f"• <@{pid}>: **{ROLE_INFO[r][0]}**" for pid, r in self.roles.items()])
            await self.channel.send(embed=discord.Embed(title="🏆 Mjrm Games | انتصر المواطنون!", description=f"+60 نقطة لكل مواطن\n\n{s}", color=discord.Color.green()))
            return True
        if len(mafias) >= len(citizens):
            for pid, r in self.roles.items():
                if r == "مافيا": add_points(pid, 90)
            s = "\n".join([f"• <@{pid}>: **{ROLE_INFO[r][0]}**" for pid, r in self.roles.items()])
            await self.channel.send(embed=discord.Embed(title="🔪 Mjrm Games | انتصرت المافيا!", description=f"+90 نقطة لكل مافيا\n\n{s}", color=discord.Color.red()))
            return True
        return False

    @discord.ui.button(label="اكشف بطاقتي سراً", emoji="🪪", style=discord.ButtonStyle.primary)
    async def my_role_btn(self, i: discord.Interaction, b: discord.ui.Button):
        uid = i.user.id
        if uid not in self.all_players: await i.response.send_message("❌ لست في اللعبة!", ephemeral=True); return
        await i.response.defer(ephemeral=True)
        rk = self.roles[uid]
        t, d = ROLE_INFO[rk]
        card = await create_role_card(self.all_players[uid], rk)
        await i.followup.send(content=f"🎭 **دورك: {t}**\n{d}", file=card, ephemeral=True)

    @discord.ui.button(label="مهمتي الليلية", emoji="🌙", style=discord.ButtonStyle.danger)
    async def night_btn(self, i: discord.Interaction, b: discord.ui.Button):
        uid = i.user.id
        if self.phase != "night" or uid not in self.alive: await i.response.send_message("⚠️ غير متاح الآن!", ephemeral=True); return
        role = self.roles[uid]
        if role == "مواطن": await i.response.send_message("🛡️ أنت مواطن!", ephemeral=True); return
        if role == "مافيا":
            ms = [p for p in self.alive if self.roles[p] == "مافيا"]
            if uid != ms[0] or "kill" in self.night_actions: await i.response.send_message("⚠️ تم الاختيار أو زميلك يختار!", ephemeral=True); return
        elif (role == "طبيب" and "save" in self.night_actions) or (role == "محقق" and "investigate" in self.night_actions):
            await i.response.send_message("✅ نفذت مهمتك!", ephemeral=True); return
        await i.response.send_message("🌙 **اختر هدفك:**", view=MafiaNightActionView(self, uid, role), ephemeral=True)

class MafiaLobbyView(discord.ui.View):
    def __init__(self, host: discord.Member):
        super().__init__(timeout=240)
        self.host, self.players = host, {host.id: host}

    def build_embed(self):
        names = "\n".join([f"• {m.mention}" for m in self.players.values()])
        e = discord.Embed(title="🔪 Mjrm Games | لعبة المافيا", description="اضغط **انضمام** (4-12 لاعباً) مع بطاقات صور سرية!", color=discord.Color.dark_red())
        e.add_field(name=f"👥 اللاعبون ({len(self.players)}/12)", value=names)
        return e

    @discord.ui.button(label="انضمام", emoji="➕", style=discord.ButtonStyle.success)
    async def join_btn(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id in self.players or len(self.players) >= 12: await i.response.send_message("⚠️ مسجل أو ممتلئ!", ephemeral=True); return
        self.players[i.user.id] = i.user
        await i.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="بدء المافيا", emoji="🔥", style=discord.ButtonStyle.danger)
    async def start_btn(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id != self.host.id or len(self.players) < 4: await i.response.send_message("⚠️ تحتاج 4 لاعبين وأن تكون المنظم!", ephemeral=True); return
        gv = MafiaGameView(self.host, self.players); gv.channel = i.channel
        await i.response.edit_message(embed=discord.Embed(title="🌙 بدأت المافيا — الليلة الأولى!", description="اكشف بطاقتك ونفذ مهمتك الليلية!", color=discord.Color.dark_blue()), view=gv)

class RoyalRouletteLobby(discord.ui.View):
    def __init__(self, host: discord.Member):
        super().__init__(timeout=180)
        self.host, self.players, self.started = host, {host.id: host}, False

    def build_embed(self):
        e = discord.Embed(title="👑 Mjrm Games | الروليت الملكي", description="الفائز الأخير يربح **100 نقطة**!", color=discord.Color.gold())
        e.add_field(name=f"👥 المشاركون ({len(self.players)}/15)", value="\n".join([f"• {m.mention}" for m in self.players.values()]))
        return e

    @discord.ui.button(label="دخول", emoji="🎟️", style=discord.ButtonStyle.success)
    async def join_btn(self, i: discord.Interaction, b: discord.ui.Button):
        if self.started or i.user.id in self.players or len(self.players) >= 15: await i.response.send_message("⚠️ غير متاح!", ephemeral=True); return
        self.players[i.user.id] = i.user
        await i.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="بدء الإقصاء", emoji="🔥", style=discord.ButtonStyle.danger)
    async def start_btn(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id != self.host.id or len(self.players) < 2: await i.response.send_message("⚠️ تحتاج لاعبين وأن تكون المنظم!", ephemeral=True); return
        self.started = True
        for c in self.children: c.disabled = True
        await i.response.edit_message(content="🔥 **بدأت المعركة!**", embed=self.build_embed(), view=self)
        alive, rnd = list(self.players.values()), 1
        while len(alive) > 1:
            await asyncio.sleep(3)
            k = random.choice(alive); v = random.choice([p for p in alive if p.id != k.id]); alive.remove(v)
            await i.followup.send(f"💣 **الجولة {rnd}:** {k.mention} أقصى {v.mention}! (المتبقي: `{len(alive)}`)"); rnd += 1
        w = alive[0]
        await i.followup.send(embed=discord.Embed(title="👑 بطل الروليت!", description=f"🎉 {w.mention} ربح **100 نقطة** (رصيده: `{add_points(w.id, 100)}`)", color=discord.Color.gold()))

SPY_TOPICS = {"فواكه": ["تفاح", "موز", "بطيخ", "مانجو"], "حيوانات": ["أسد", "بطريق", "زرافة", "صقر"], "أكلات": ["كبسة", "شاورما", "مندي", "بيتزا"], "مدن": ["الرياض", "دبي", "القاهرة", "طوكيو"]}

class SpyVoteSelect(discord.ui.Select):
    def __init__(self, players, spy, word):
        self.spy, self.word, self.players, self.votes = spy, word, players, {}
        super().__init__(placeholder="من هو برا السالفة؟", options=[discord.SelectOption(label=p.display_name, value=str(p.id), emoji="🕵️") for p in players])

    async def callback(self, i: discord.Interaction):
        if i.user.id not in [p.id for p in self.players]: await i.response.send_message("❌ لست لاعباً!", ephemeral=True); return
        self.votes[i.user.id] = int(self.values[0])
        if len(self.votes) < len(self.players): await i.response.send_message(f"✅ صوّتت ({len(self.votes)}/{len(self.players)})", ephemeral=True)
        else:
            self.disabled = True
            counts = {}
            for t in self.votes.values(): counts[t] = counts.get(t, 0) + 1
            if max(counts, key=counts.get) == self.spy.id:
                for p in self.players:
                    if p.id != self.spy.id: add_points(p.id, 40)
                desc, col = f"🎉 **كشفتم {self.spy.mention}!** الكلمة: **{self.word}** (+40 نقطة)", discord.Color.green()
            else:
                desc, col = f"😈 **خدعكم {self.spy.mention}!** الكلمة: **{self.word}** (+80 نقطة له: `{add_points(self.spy.id, 80)}`)", discord.Color.red()
            await i.response.edit_message(embed=discord.Embed(title="🏁 نتيجة برا السالفة", description=desc, color=col), view=self.view)

class SpyRevealView(discord.ui.View):
    def __init__(self, host, players, cat, word, spy):
        super().__init__(timeout=300)
        self.host, self.players, self.cat, self.word, self.spy = host, players, cat, word, spy

    @discord.ui.button(label="اكشف دوري سراً", emoji="👁️", style=discord.ButtonStyle.primary)
    async def rev(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id not in [p.id for p in self.players]: await i.response.send_message("❌ لست مشاركاً!", ephemeral=True); return
        msg = f"🕵️ **أنت برا السالفة!** التصنيف: **{self.cat}**" if i.user.id == self.spy.id else f"✅ **داخل السالفة!** التصنيف: **{self.cat}** | الكلمة: **{self.word}**"
        await i.response.send_message(msg, ephemeral=True)

    @discord.ui.button(label="بدء التصويت", emoji="🗳️", style=discord.ButtonStyle.danger)
    async def vot(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id != self.host.id: await i.response.send_message("❌ المنظم فقط!", ephemeral=True); return
        v = discord.ui.View(timeout=180); v.add_item(SpyVoteSelect(self.players, self.spy, self.word))
        await i.response.edit_message(embed=discord.Embed(title="🗳️ صوّتوا الآن!", color=discord.Color.orange()), view=v)

class SpyLobbyView(discord.ui.View):
    def __init__(self, host):
        super().__init__(timeout=180)
        self.host, self.players = host, {host.id: host}

    @discord.ui.button(label="انضمام", emoji="➕", style=discord.ButtonStyle.success)
    async def jn(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id in self.players or len(self.players) >= 10: await i.response.send_message("⚠️ مسجل أو ممتلئ!", ephemeral=True); return
        self.players[i.user.id] = i.user
        e = discord.Embed(title="🕵️ Mjrm Games | برا السالفة", color=discord.Color.purple())
        e.add_field(name=f"👥 ({len(self.players)}/10)", value="\n".join([f"• {m.mention}" for m in self.players.values()]))
        await i.response.edit_message(embed=e, view=self)

    @discord.ui.button(label="بدء", emoji="🚀", style=discord.ButtonStyle.primary)
    async def st(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id != self.host.id or len(self.players) < 3: await i.response.send_message("⚠️ تحتاج 3 لاعبين والمنظم!", ephemeral=True); return
        pl = list(self.players.values()); cat = random.choice(list(SPY_TOPICS.keys())); w = random.choice(SPY_TOPICS[cat]); s = random.choice(pl)
        await i.response.edit_message(embed=discord.Embed(title="🕵️ بدأت برا السالفة!", description=f"📂 التصنيف: `{cat}`", color=discord.Color.purple()), view=SpyRevealView(self.host, pl, cat, w, s))

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    await bot.tree.sync()
    await bot.change_presence(activity=discord.Game(name="Mjrm Games | /help"))
    print(f"🚀 Mjrm Games Ready: {bot.user}")

@bot.tree.command(name="help", description="قائمة ألعاب Mjrm Games")
async def help_cmd(i: discord.Interaction):
    e = discord.Embed(title="🎮 مركز ألعاب Mjrm Games", description="`/mafia` مافيا بالصور | `/spy` برا السالفة | `/royal` روليت ملكي\n`/xo` إكس أو | `/rps` حجرة ورقة مقص | `/wyr` لو خيروك\n`/guess` تخمين الرقم | `/roulette` عجلة الحظ | `/balance` رصيدك | `/top` المتصدرين", color=discord.Color.blurple())
    await i.response.send_message(embed=e)

@bot.tree.command(name="mafia", description="لعبة المافيا مع بطاقات الصور")
async def mafia_cmd(i: discord.Interaction): v = MafiaLobbyView(i.user); await i.response.send_message(embed=v.build_embed(), view=v)

@bot.tree.command(name="spy", description="لعبة برا السالفة")
async def spy_cmd(i: discord.Interaction):
    e = discord.Embed(title="🕵️ Mjrm Games | برا السالفة", description="اضغط انضمام (3-10 لاعبين)", color=discord.Color.purple())
    e.add_field(name="👥 (1/10)", value=f"• {i.user.mention}")
    await i.response.send_message(embed=e, view=SpyLobbyView(i.user))

@bot.tree.command(name="royal", description="الروليت الملكي الجماعي")
async def royal_cmd(i: discord.Interaction): v = RoyalRouletteLobby(i.user); await i.response.send_message(embed=v.build_embed(), view=v)

@bot.tree.command(name="xo", description="إكس أو ضد صديق أو البوت")
async def xo_cmd(i: discord.Interaction, opponent: discord.Member = None):
    if opponent and (opponent.bot or opponent.id == i.user.id): await i.response.send_message("❌ خصم غير صالح!", ephemeral=True); return
    await i.response.send_message("🎮 **Mjrm Games | إكس أو:**", view=XOView(i.user, opponent))

@bot.tree.command(name="rps", description="حجرة ورقة مقص")
async def rps_cmd(i: discord.Interaction, opponent: discord.Member = None):
    if opponent and (opponent.bot or opponent.id == i.user.id): await i.response.send_message("❌ خصم غير صالح!", ephemeral=True); return
    await i.response.send_message(embed=discord.Embed(title="🎮 حجرة ورقة مقص", color=discord.Color.blurple()), view=RPSChallengeView(i.user, opponent))

@bot.tree.command(name="guess", description="خمن الرقم 1-10")
async def guess_cmd(i: discord.Interaction): await i.response.send_message("🔢 **اختر الرقم:**", view=GuessView(i.user.id))

@bot.tree.command(name="wyr", description="لو خيروك")
async def wyr_cmd(i: discord.Interaction):
    q1, q2 = random.choice([("بدون إنترنت سنة", "بدون جوال سنة"), ("الطيران", "الاختفاء"), ("مليون الآن", "10 مليون بعد 10 سنوات")])
    v = WYRView(q1, q2); await i.response.send_message(embed=v.build_embed(), view=v)

@bot.tree.command(name="roulette", description="عجلة الحظ")
async def roulette_cmd(i: discord.Interaction): await i.response.send_message(embed=discord.Embed(title="🎰 عجلة الحظ", color=discord.Color.gold()), view=RouletteView(i.user.id))

@bot.tree.command(name="balance", description="رصيد النقاط")
async def balance_cmd(i: discord.Interaction, member: discord.Member = None):
    t = member or i.user; await i.response.send_message(f"💰 رصيد **{t.display_name}**: **{load_scores().get(str(t.id), 0)}** نقطة!")

@bot.tree.command(name="top", description="المتصدرين")
async def top_cmd(i: discord.Interaction):
    s = load_scores()
    if not s: await i.response.send_message("📉 لا توجد نقاط!"); return
        top = sorted(s.items(), key=lambda x: x[1], reverse=True)[:10]
    await i.response.send_message(embed=discord.Embed(title="🏆 المتصدرين", description="\n".join([f"**{idx}.** <@{u}> — `{p}`" for idx, (u, p) in enumerate(top, 1)]), color=discord.Color.gold()))

@bot.tree.command(name="ping", description="سرعة البوت")
async def ping_cmd(i: discord.Interaction): await i.response.send_message(f"🏓 **{round(bot.latency * 1000)}ms**")

if __name__ == "__main__":
    if TOKEN := os.environ.get("DISCORD_TOKEN"): bot.run(TOKEN)

