import sqlite3
import time
from pathlib import Path

DB_PATH = Path("mjrm.db")


class Database:
    def __init__(self, path: Path = DB_PATH):
        self.conn = sqlite3.connect(path)
        self._init_tables()

    def _init_tables(self):
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    user_id INTEGER PRIMARY KEY,
                    points INTEGER NOT NULL DEFAULT 0,
                    wins INTEGER NOT NULL DEFAULT 0,
                    last_daily INTEGER NOT NULL DEFAULT 0,
                    streak INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    welcome_channel_id INTEGER
                )
                """
            )
            # ترقية آمنة للقواعد القديمة إن لم تكن الأعمدة الجديدة موجودة
            cols = {
                row[1]
                for row in self.conn.execute("PRAGMA table_info(players)").fetchall()
            }
            if "last_daily" not in cols:
                self.conn.execute(
                    "ALTER TABLE players ADD COLUMN last_daily INTEGER NOT NULL DEFAULT 0"
                )
            if "streak" not in cols:
                self.conn.execute(
                    "ALTER TABLE players ADD COLUMN streak INTEGER NOT NULL DEFAULT 0"
                )

    def _ensure_player(self, user_id: int):
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO players (user_id, points, wins, last_daily, streak) VALUES (?, 0, 0, 0, 0)",
                (user_id,),
            )

    def get_points(self, user_id: int) -> int:
        row = self.conn.execute(
            "SELECT points FROM players WHERE user_id = ?", (user_id,)
        ).fetchone()
        return int(row[0]) if row else 0

    def get_player(self, user_id: int) -> dict:
        self._ensure_player(user_id)
        row = self.conn.execute(
            "SELECT points, wins, last_daily, streak FROM players WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return {
            "points": int(row[0]),
            "wins": int(row[1]),
            "last_daily": int(row[2]),
            "streak": int(row[3]),
        }

    def add_points(self, user_id: int, delta: int, is_win: bool = False) -> int:
        self._ensure_player(user_id)
        current = self.get_points(user_id)
        new_points = max(0, current + delta)
        with self.conn:
            self.conn.execute(
                "UPDATE players SET points = ?, wins = wins + ? WHERE user_id = ?",
                (new_points, 1 if is_win else 0, user_id),
            )
        return new_points

    def set_points(self, user_id: int, points: int):
        self._ensure_player(user_id)
        with self.conn:
            self.conn.execute(
                "UPDATE players SET points = ? WHERE user_id = ?",
                (max(0, points), user_id),
            )

    def claim_daily(self, user_id: int) -> tuple[bool, int, int, int]:
        """يعيد: (نجاح, المكافأة_أو_الثواني_المتبقية, الستريك, الرصيد_الجديد)"""
        player = self.get_player(user_id)
        now = int(time.time())
        cooldown = 86400  # 24 ساعة
        elapsed = now - player["last_daily"]

        if player["last_daily"] > 0 and elapsed < cooldown:
            return False, cooldown - elapsed, player["streak"], player["points"]

        if player["last_daily"] > 0 and elapsed <= cooldown * 2:
            new_streak = player["streak"] + 1
        else:
            new_streak = 1

        reward = 100 + min(new_streak * 15, 150)
        new_points = player["points"] + reward

        with self.conn:
            self.conn.execute(
                "UPDATE players SET points = ?, last_daily = ?, streak = ? WHERE user_id = ?",
                (new_points, now, new_streak, user_id),
            )
        return True, reward, new_streak, new_points

    def transfer_points(self, sender_id: int, receiver_id: int, amount: int) -> bool:
        if amount <= 0 or sender_id == receiver_id:
            return False
        self._ensure_player(sender_id)
        self._ensure_player(receiver_id)
        sender_pts = self.get_points(sender_id)
        if sender_pts < amount:
            return False
        with self.conn:
            self.conn.execute(
                "UPDATE players SET points = points - ? WHERE user_id = ?",
                (amount, sender_id),
            )
            self.conn.execute(
                "UPDATE players SET points = points + ? WHERE user_id = ?",
                (amount, receiver_id),
            )
        return True

    def top_players(self, limit: int = 10) -> list[tuple[int, int, int]]:
        rows = self.conn.execute(
            "SELECT user_id, points, wins FROM players ORDER BY points DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [(int(r[0]), int(r[1]), int(r[2])) for r in rows]

    def set_welcome_channel(self, guild_id: int, channel_id: int):
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO guild_settings (guild_id, welcome_channel_id)
                VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET welcome_channel_id = excluded.welcome_channel_id
                """,
                (guild_id, channel_id),
            )

    def get_welcome_channel(self, guild_id: int) -> int | None:
        row = self.conn.execute(
            "SELECT welcome_channel_id FROM guild_settings WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else None