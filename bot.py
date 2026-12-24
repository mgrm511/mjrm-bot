import os
import random
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
from config import MjrmTheme
from welcome_card import create_welcome_card

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

# قاعدة بيانات مؤقتة في الذاكرة (يمكن ترقيتها لاحقاً إلى SQLite / PostgreSQL)
player_points: dict[int, int] = {}

# تخزين معرف قناة الترحيب لكل سيرفر (guild_id -> channel_id)
welcome_channels: dict[int, int] = {}


class MjrmBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True  # ضروري لالتقاط حدث دخول الأعضاء
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        await self.tree.sync()
        print(f"✅ تم تشغيل ومزامنة أوامر {MjrmTheme.NAME} بنجاح!")

    async def on_ready(self):
        await self.change_presence(
            activity=discord.Game(name="🎮 /مساعدة | MJRM Server")
        )
        print(f"🟢 متصل باسم: {self.user}")


bot = MjrmBot()


def resolve_welcome_channel(guild: discord.Guild) -> discord.TextChannel | None:
    saved_id = welcome_channels.get(guild.id)
    if saved_id:
        ch = guild.get_channel(saved_id)
        if isinstance(ch, discord.TextChannel):
            return ch

    for ch in guild.text_channels:
        name = ch.name.lower()
        if "welcome" in name or "ترحيب" in ch.name:
            return ch
    return None


async def send_welcome_card(member: discord.Member, channel: discord.TextChannel):
    card_buffer = await create_welcome_card(
        avatar_url=member.display_avatar.url,
        username=member.name,
        server_name="MJRM Server",
        member_count=member.guild.member_count or 1,
    )
    file = discord.File(fp=card_buffer, filename="welcome_mjrm.png")

    emb = MjrmTheme.embed(
        "🎉 أهلاً وسهلاً في MJRM Server!",
        f"نورت السيرفر يا {member.mention}!\n"
        f"أنت العضو رقم **{member.guild.member_count}** في مجتمعنا.\n\n"
        f"🎮 ابدأ اللعب الآن باستخدام أمر `/مساعدة`!",
        MjrmTheme.PRIMARY,
    )
    emb.set_image(url="attachment://welcome_mjrm.png")

    await channel.send(content=f"أهلاً بك يا {member.mention} 👋", embed=emb, file=file)


# ---------------- أزرار تفاعلية (لعبة خمن الرقم) ----------------
class GuessView(discord.ui.View):
    def __init__(self, author_id: int, secret_number: int):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.secret_number = secret_number

        for i in range(1, 6):
            button = discord.ui.Button(
                label=str(i),
                style=discord.ButtonStyle.secondary,
                custom_id=f"guess_{i}",
            )
            button.callback = self.make_callback(i)
            self.add_item(button)

    def make_callback(self, chosen: int):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                await interaction.response.send_message(
                    embed=MjrmTheme.embed(
                        "⛔ تنبيه",
                        "هذه الجولة ليست لك! ابدأ جولتك بأمر `/خمن`.",
                        MjrmTheme.DANGER,
                    ),
                    ephemeral=True,
                )
                return

            for item in self.children:
                item.disabled = True

            if chosen == self.secret_number:
                uid = interaction.user.id
                player_points[uid] = player_points.get(uid, 0) + 25
                emb = MjrmTheme.embed(
                    "🎉 إجابة صحيحة!",
                    f"أحسنت يا {interaction.user.mention}!\n"
                    f"الرقم السري كان **{self.secret_number}**.\n\n"
                    f"🪙 حصلت على **+25 نقطة**.\n"
                    f"📊 رصيدك الحالي: **{player_points[uid]} نقطة**.",
                    MjrmTheme.SUCCESS,
                )
            else:
                emb = MjrmTheme.embed(
                    "💥 حظاً أوفر!",
                    f"اخترت **{chosen}**، لكن الرقم السري كان **{self.secret_number}**.\n"
                    f"حاول مرة أخرى بأمر `/خمن`!",
                    MjrmTheme.DANGER,
                )

            await interaction.response.edit_message(embed=emb, view=self)
            self.stop()

        return callback


# ---------------- أحداث السيرفر ----------------
@bot.event
async def on_member_join(member: discord.Member):
    channel = resolve_welcome_channel(member.guild)
    if channel is None:
        return
    await send_welcome_card(member, channel)


# ---------------- الأوامر (Slash Commands) ----------------
@bot.tree.command(name="مساعدة", description="عرض قائمة أوامر وهوية بوت Mjrm")
async def help_cmd(interaction: discord.Interaction):
    emb = MjrmTheme.embed(
        f"🎮 أهلاً بك في {MjrmTheme.NAME}",
        "بوت ألعاب عربي بتجربة تفاعلية وسريعة. اختر لعبتك وابدأ التحدي!",
        MjrmTheme.PRIMARY,
        thumbnail=interaction.client.user.display_avatar.url,
    )
    emb.add_field(
        name="🕹️ الألعاب",
        value="`/خمن` — لعبة تخمين الرقم السري بالأزرار (+25 نقطة)",
        inline=False,
    )
    emb.add_field(
        name="🏆 النقاط والترتيب",
        value="`/رصيدي` — عرض نقاطك الحالية\n`/المتصدرين` — أفضل اللاعبين في السيرفر",
        inline=False,
    )
    emb.add_field(
        name="⚙️ الإدارة والترحيب",
        value="`/تعيين_الترحيب` — تحديد روم الترحيب\n`/تجربة_الترحيب` — معاينة بطاقة الترحيب",
        inline=False,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="خمن", description="تحدي تخمين الرقم السري من 1 إلى 5")
async def guess_cmd(interaction: discord.Interaction):
    secret = random.randint(1, 5)
    emb = MjrmTheme.embed(
        "🎲 لعبة خمّن الرقم",
        f"{interaction.user.mention} اختر رقماً من **1 إلى 5** بالضغط على الأزرار بالأسفل.\n"
        f"لديك **30 ثانية** فقط!",
        MjrmTheme.PRIMARY,
    )
    await interaction.response.send_message(
        embed=emb, view=GuessView(interaction.user.id, secret)
    )


@bot.tree.command(name="رصيدي", description="عرض رصيدك من النقاط في بوت Mjrm")
async def balance_cmd(interaction: discord.Interaction):
    pts = player_points.get(interaction.user.id, 0)
    emb = MjrmTheme.embed(
        "💳 بطاقة اللاعب",
        f"**اللاعب:** {interaction.user.mention}\n**النقاط الحالية:** `{pts}` 🪙",
        MjrmTheme.GOLD,
        thumbnail=interaction.user.display_avatar.url,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(name="المتصدرين", description="عرض قائمة أعلى اللاعبين نقاطاً")
async def leaderboard_cmd(interaction: discord.Interaction):
    if not player_points:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "🏆 لوحة المتصدرين",
                "لا يوجد نقاط مسجلة بعد. ابدأ باللعب عبر `/خمن`!",
                MjrmTheme.DARK,
            )
        )
        return

    top = sorted(player_points.items(), key=lambda x: x[1], reverse=True)[:10]
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for idx, (uid, pts) in enumerate(top):
        badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
        lines.append(f"{badge} <@{uid}> — **{pts}** نقطة")

    emb = MjrmTheme.embed(
        f"🏆 متصدرو {MjrmTheme.NAME}",
        "\n".join(lines),
        MjrmTheme.GOLD,
    )
    await interaction.response.send_message(embed=emb)


@bot.tree.command(
    name="تعيين_الترحيب",
    description="تحديد قسم/روم الترحيب في السيرفر (للإدارة فقط)",
)
@app_commands.checks.has_permissions(administrator=True)
async def set_welcome_channel(
    interaction: discord.Interaction, channel: discord.TextChannel
):
    if interaction.guild is None:
        return
    welcome_channels[interaction.guild.id] = channel.id
    emb = MjrmTheme.embed(
        "✅ تم تحديد قناة الترحيب",
        f"سيتم إرسال بطاقات الترحيب الجديدة تلقائياً في {channel.mention}",
        MjrmTheme.SUCCESS,
    )
    await interaction.response.send_message(embed=emb, ephemeral=True)


@bot.tree.command(
    name="تجربة_الترحيب",
    description="إرسال بطاقة ترحيب تجريبية لمعاينة الشكل فوراً",
)
@app_commands.checks.has_permissions(administrator=True)
async def test_welcome_cmd(interaction: discord.Interaction):
    if interaction.guild is None or not isinstance(interaction.user, discord.Member):
        return
    channel = resolve_welcome_channel(interaction.guild)
    if channel is None:
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "⚠️ لا توجد قناة ترحيب",
                "استخدم `/تعيين_الترحيب` أولاً أو أنشئ قناة باسم `ترحيب` أو `welcome`.",
                MjrmTheme.DANGER,
            ),
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    await send_welcome_card(interaction.user, channel)
    await interaction.followup.send(
        embed=MjrmTheme.embed(
            "✅ تم الإرسال",
            f"تمت معاينة بطاقة الترحيب في {channel.mention}.",
            MjrmTheme.SUCCESS,
        ),
        ephemeral=True,
    )


@set_welcome_channel.error
@test_welcome_cmd.error
async def admin_cmd_error(
    interaction: discord.Interaction, error: app_commands.AppCommandError
):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message(
            embed=MjrmTheme.embed(
                "⛔ صلاحيات غير كافية",
                "هذا الأمر مخصص لإدارة السيرفر فقط.",
                MjrmTheme.DANGER,
            ),
            ephemeral=True,
        )


if __name__ == "__main__":
    if not TOKEN:
        raise ValueError(
            "❌ تأكد من إضافة DISCORD_TOKEN في متغيرات البيئة (Environment Variables)."
        )
    bot.run(TOKEN)