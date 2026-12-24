import discord

class MjrmTheme:
    NAME = "Mjrm"
    FOOTER = "Mjrm Bot • نظام الألعاب التفاعلي"
    
    # لوحة الألوان
    PRIMARY = 0x7C3AED   # بنفسجي نيون
    SUCCESS = 0x10B981   # أخضر
    DANGER  = 0xEF4444   # أحمر
    GOLD    = 0xF59E0B   # ذهبي
    DARK    = 0x1E1F22   # داكن

    @staticmethod
    def embed(title: str, description: str, color: int = PRIMARY, thumbnail: str = None) -> discord.Embed:
        emb = discord.Embed(
            title=title,
            description=description,
            color=color,
            timestamp=discord.utils.utcnow()
        )
        if thumbnail:
            emb.set_thumbnail(url=thumbnail)
        emb.set_footer(text=MjrmTheme.FOOTER)
        return emb