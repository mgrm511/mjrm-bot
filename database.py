import sqlite3
import threading
import time
from pathlib import Path
from config import MjrmConfig


class Database:
    def __init__(self, path: Path = MjrmConfig.DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False, timeout=15.0)
        self._lock = threading.RLock()
        self._init_tables()

    def _init_tables(self):
        with self._lock:
            self.conn.execute("PRAGMA journal_mode=WAL;")
            self.conn.execute("PRAGMA synchronous=NORMAL;")
            with self.conn:
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS players (
                        user_id INTEGER PRIMARY KEY,
                        points INTEGER NOT NULL DEFAULT 0,
                        season_points INTEGER NOT NULL DEFAULT 0,
                        wins INTEGER NOT NULL DEFAULT 0,
                        win_streak INTEGER NOT NULL DEFAULT 0,
                        best_streak INTEGER NOT NULL DEFAULT 0,
                        last_daily INTEGER NOT NULL DEFAULT 0,
                        daily_streak INTEGER NOT NULL DEFAULT 0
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
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        action TEXT NOT NULL,
                        actor_id INTEGER,
                        target_id INTEGER,
                        amount INTEGER NOT NULL DEFAULT 0,
                        created_at INTEGER NOT NULL
                    )
                    """
                )
                cols = {
                    row[1]
                    for row in self.conn.execute("PRAGMA table_info(players)").fetchall()
                }
                migrations = {
                    "season_points": "ALTER TABLE players ADD COLUMN season_points INTEGER NOT NULL DEFAULT 0",
                    "win_streak": "ALTER TABLE players ADD COLUMN win_streak INTEGER NOT NULL DEFAULT 0",
                    "best_streak": "ALTER TABLE players ADD COLUMN best_streak INTEGER NOT NULL DEFAULT 0",
                    "last_daily": "ALTER TABLE players ADD COLUMN last_daily INTEGER NOT NULL DEFAULT 0",
                    "daily_streak": "ALTER TABLE players ADD COLUMN daily_streak INTEGER NOT NULL DEFAULT 0",
                }
                for col, sql in migrations.items():
                    if col not in cols:
                        self.conn.execute(sql)

    def _ensure_player_tx(self, user_id: int):
        self.conn.execute(
            """
            INSERT OR IGNORE INTO players
                (user_id, points, season_points, wins, win_streak, best_streak, last_daily, daily_streak)
            VALUES (?, 0, 0, 0, 0, 0, 0, 0)
            """,
            (user_id,),
        )

    def _log_tx(
        self,
        action: str,
        amount: int,
        actor_id: int | None = None,
        target_id: int | None = None,
    ):
        self.conn.execute(
            """
            INSERT INTO audit_logs (action, actor_id, target_id, amount, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (action, actor_id, target_id, amount, int(time.time())),
        )

    def get_points(self, user_id: int) -> int:
        with self._lock:
            row = self.conn.execute(
                "SELECT points FROM players WHERE user_id = ?", (user_id,)
            ).fetchone()
            return int(row[0]) if row else 0

    def get_player(self, user_id: int) -> dict:
        with self._lock:
            with self.conn:
                self._ensure_player_tx(user_id)
            row = self.conn.execute(
                """
                SELECT points, season_points, wins, win_streak, best_streak, last_daily, daily_streak
                FROM players WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()
            return {
                "points": int(row[0]),
                "season_points": int(row[1]),
                "wins": int(row[2]),
                "win_streak": int(row[3]),
                "best_streak": int(row[4]),
                "last_daily": int(row[5]),
                "streak": int(row[6]),
            }

    def add_points(self, user_id: int, delta: int, is_win: bool = False) -> int:
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_player_tx(user_id)
                row = self.conn.execute(
                    "SELECT points, season_points, win_streak, best_streak FROM players WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                pts, season_pts, streak, best = (
                    int(row[0]),
                    int(row[1]),
                    int(row[2]),
                    int(row[3]),
                )
                new_pts = max(0, pts + delta)
                new_season = max(0, season_pts + max(0, delta))
                if is_win:
                    new_streak = streak + 1
                    new_best = max(best, new_streak)
                    win_inc = 1
                else:
                    new_streak = 0 if delta < 0 else streak
                    new_best = best
                    win_inc = 0

                self.conn.execute(
                    """
                    UPDATE players
                    SET points = ?, season_points = ?, wins = wins + ?,
                        win_streak = ?, best_streak = ?
                    WHERE user_id = ?
                    """,
                    (new_pts, new_season, win_inc, new_streak, new_best, user_id),
                )
                self._log_tx("game_delta", delta, target_id=user_id)
                self.conn.commit()
                return new_pts
            except Exception:
                self.conn.rollback()
                raise

    def set_points(self, user_id: int, points: int, admin_id: int | None = None):
        safe_pts = max(0, points)
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_player_tx(user_id)
                self.conn.execute(
                    "UPDATE players SET points = ? WHERE user_id = ?",
                    (safe_pts, user_id),
                )
                self._log_tx("admin_set", safe_pts, actor_id=admin_id, target_id=user_id)
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise

    def claim_daily(self, user_id: int) -> tuple[bool, int, int, int]:
        now = int(time.time())
        cooldown = 86400
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_player_tx(user_id)
                row = self.conn.execute(
                    "SELECT points, season_points, last_daily, daily_streak FROM players WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                pts, season_pts, last_daily, streak = (
                    int(row[0]),
                    int(row[1]),
                    int(row[2]),
                    int(row[3]),
                )
                elapsed = now - last_daily
                if last_daily > 0 and elapsed < cooldown:
                    self.conn.rollback()
                    return False, cooldown - elapsed, streak, pts

                new_streak = streak + 1 if (last_daily > 0 and elapsed <= cooldown * 2) else 1
                reward = 100 + min(new_streak * 15, 150)
                new_pts = pts + reward
                new_season = season_pts + reward

                self.conn.execute(
                    """
                    UPDATE players
                    SET points = ?, season_points = ?, last_daily = ?, daily_streak = ?
                    WHERE user_id = ?
                    """,
                    (new_pts, new_season, now, new_streak, user_id),
                )
                self._log_tx("daily_claim", reward, target_id=user_id)
                self.conn.commit()
                return True, reward, new_streak, new_pts
            except Exception:
                self.conn.rollback()
                raise

    def transfer_points(self, sender_id: int, receiver_id: int, amount: int) -> bool:
        if amount <= 0 or sender_id == receiver_id:
            return False
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_player_tx(sender_id)
                self._ensure_player_tx(receiver_id)
                cur = self.conn.execute(
                    "UPDATE players SET points = points - ? WHERE user_id = ? AND points >= ?",
                    (amount, sender_id, amount),
                )
                if cur.rowcount == 0:
                    self.conn.rollback()
                    return False
                self.conn.execute(
                    "UPDATE players SET points = points + ? WHERE user_id = ?",
                    (amount, receiver_id),
                )
                self._log_tx("transfer", amount, actor_id=sender_id, target_id=receiver_id)
                self.conn.commit()
                return True
            except Exception:
                self.conn.rollback()
                raise

    def reset_season(self, admin_id: int | None = None):
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                self.conn.execute("UPDATE players SET season_points = 0")
                self._log_tx("season_reset", 0, actor_id=admin_id)
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise

    def top_players(self, limit: int = 10, season: bool = False) -> list[tuple[int, int, int]]:
        col = "season_points" if season else "points"
        with self._lock:
            rows = self.conn.execute(
                f"SELECT user_id, {col}, wins FROM players ORDER BY {col} DESC, wins DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [(int(r[0]), int(r[1]), int(r[2])) for r in rows]

    def set_welcome_channel(self, guild_id: int, channel_id: int):
        with self._lock:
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
        with self._lock:
            row = self.conn.execute(
                "SELECT welcome_channel_id FROM guild_settings WHERE guild_id = ?",
                (guild_id,),
            ).fetchone()
            return int(row[0]) if row and row[0] is not None else None