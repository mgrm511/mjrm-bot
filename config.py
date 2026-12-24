import os
from pathlib import Path
import discord


class MjrmConfig:
    NAME = "MJRM Bot"
    SERVER_NAME = "MJRM Server"
    FOOTER = "MJRM Arena • نظام البطولات والفعاليات"
    SEASON_NAME = os.getenv("MJRM_SEASON_NAME", "الموسم الأول")
    DB_PATH = Path(os.getenv("DB_PATH", "mjrm.db"))
    GUILD_SYNC_ID = int(os.getenv("DISCORD_GUILD_ID", "0") or "0")

    PRIMARY = 0x7C3AED
    SUCCESS = 0x10B981
    DANGER = 0xEF4444
    GOLD = 0xF59E0B
    DARK = 0x1E1F22

    @staticmethod
    def rank_title(points: int, wins: int) -> str:
        if points >= 5000 or wins >= 100:
            return "👑 أسطورة الميدان"
        if points >= 2000 or wins >= 40:
            return "⚔️ سيد التحدي"
        if points >= 750 or wins >= 15:
            return "🔥 محترف"
        if points >= 200 or wins >= 5:
            return "⚡ منافس"
        return "🌱 مبتدئ"

    @classmethod
    def embed(
        cls,
        title: str,
        description: str,
        color: int,
        thumbnail: str | None = None,
    ) -> discord.Embed:
        emb = discord.Embed(
            title=title,
            description=description,
            color=color,
            timestamp=discord.utils.utcnow(),
        )
        if thumbnail:
            emb.set_thumbnail(url=thumbnail)
        emb.set_footer(text=f"{cls.FOOTER} • {cls.SEASON_NAME}")
        return emb


MjrmTheme = MjrmConfig