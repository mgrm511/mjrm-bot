import sqlite3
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
                    wins INTEGER NOT NULL DEFAULT 0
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

    def get_points(self, user_id: int) -> int:
        row = self.conn.execute(
            "SELECT points FROM players WHERE user_id = ?", (user_id,)
        ).fetchone()
        return int(row[0]) if row else 0

    def add_points(self, user_id: int, delta: int, is_win: bool = False) -> int:
        current = self.get_points(user_id)
        new_points = max(0, current + delta)
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO players (user_id, points, wins)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    points = excluded.points,
                    wins = players.wins + excluded.wins
                """,
                (user_id, new_points, 1 if is_win else 0),
            )
        return new_points

    def set_points(self, user_id: int, points: int):
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO players (user_id, points, wins)
                VALUES (?, ?, 0)
                ON CONFLICT(user_id) DO UPDATE SET points = excluded.points
                """,
                (user_id, max(0, points)),
            )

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