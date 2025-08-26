import sqlite3
import logging
from pathlib import Path
from typing import List, Optional
from .models import Series, Observation


class DatabaseManager:

    def __init__(self, db_path: str = "fx_rates.db"):
        self.db_path = db_path
        self.logger = logging.getLogger(__name__)

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize_database(self) -> None:
        self.logger.info(f"Initializing database: {self.db_path}")

        sql_file = Path(__file__).parent / "migrations.sql"
        if sql_file.exists():
            with open(sql_file, 'r') as f:
                sql_script = f.read()
        else:
            sql_script = self._get_default_schema()

        with self.get_connection() as conn:
            conn.executescript(sql_script)
            conn.commit()

        self.logger.info("Database initialized successfully")

    def _get_default_schema(self) -> str:
        return """
        -- Create series table to store currency pair information
        CREATE TABLE IF NOT EXISTS series (
            id TEXT PRIMARY KEY,
            group_id TEXT NOT NULL,
            description TEXT NOT NULL,
            unit TEXT,
            source TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        -- Create observations table to store historical exchange rates
        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            series_id TEXT NOT NULL,
            date DATE NOT NULL,
            value REAL NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (series_id) REFERENCES series (id),
            UNIQUE(series_id, date)
        );

        -- Create metadata table for application state tracking
        CREATE TABLE IF NOT EXISTS metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        -- Create indexes for better performance
        CREATE INDEX IF NOT EXISTS idx_observations_series_id ON observations(series_id);
        CREATE INDEX IF NOT EXISTS idx_observations_date ON observations(date);
        CREATE INDEX IF NOT EXISTS idx_observations_series_date ON observations(series_id, date);

        -- Insert initial metadata
        INSERT OR IGNORE INTO metadata (key, value) VALUES ('last_sync', '1970-01-01 00:00:00');
        INSERT OR IGNORE INTO metadata (key, value) VALUES ('app_version', '0.1.0');
        """

    def save_series(self, series_list: List[Series]) -> int:
        if not series_list:
            return 0

        saved_count = 0
        with self.get_connection() as conn:
            for series in series_list:
                try:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO series 
                        (id, group_id, description, unit, source, updated_at)
                        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                        """,
                        (series.id, series.group_id, series.description, series.unit, series.source)
                    )
                    saved_count += 1
                except sqlite3.Error as e:
                    self.logger.error(f"Failed to save series {series.id}: {e}")
                    continue

            conn.commit()

        self.logger.debug(f"Saved {saved_count} series to database")
        return saved_count

    def save_observations(self, observations: List[Observation]) -> int:
        if not observations:
            return 0

        saved_count = 0
        with self.get_connection() as conn:
            cursor = conn.cursor()

            for obs in observations:
                try:
                    cursor.execute(
                        """
                        INSERT OR IGNORE INTO observations 
                        (series_id, date, value)
                        VALUES (?, ?, ?)
                        """,
                        (obs.series_id, obs.date.isoformat(), obs.value)
                    )
                    if cursor.rowcount > 0:
                        saved_count += 1
                        self.logger.debug(f"Saved new observation: {obs.series_id} {obs.date} = {obs.value}")
                    else:
                        self.logger.debug(f"Observation already exists: {obs.series_id} {obs.date}")

                except sqlite3.Error as e:
                    self.logger.error(f"Failed to save observation for {obs.series_id}: {e}")
                    continue

            conn.commit()

        self.logger.debug(f"Saved {saved_count} new observations to database")
        return saved_count

    def get_series_list(self) -> List[str]:
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT id FROM series ORDER BY id")
            return [row[0] for row in cursor.fetchall()]

    def get_series_count(self) -> int:
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM series")
            return cursor.fetchone()[0]

    def get_observations_count(self) -> int:
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM observations")
            return cursor.fetchone()[0]

    def get_metadata(self, key: str) -> Optional[str]:
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT value FROM metadata WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row[0] if row else None

    def update_metadata(self, key: str, value: str) -> None:
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO metadata (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                """,
                (key, value)
            )
            conn.commit()

    def get_latest_observation_date(self, series_id: str) -> Optional[str]:
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT MAX(date) FROM observations WHERE series_id = ?",
                (series_id,)
            )
            row = cursor.fetchone()
            return row[0] if row and row[0] else None

    def get_observations_for_series(self, series_id: str, limit: int = 100) -> List[dict]:
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT date, value, created_at 
                FROM observations 
                WHERE series_id = ? 
                ORDER BY date DESC 
                LIMIT ?
                """,
                (series_id, limit)
            )
            return [dict(row) for row in cursor.fetchall()]

    def show_recent_data(self) -> None:
        with self.get_connection() as conn:
            print("\n📊 Recent Series:")
            cursor = conn.execute("SELECT id, description FROM series LIMIT 5")
            for row in cursor.fetchall():
                print(f"   {row[0]}: {row[1]}")

            print("\n📊 Recent Observations:")
            cursor = conn.execute("""
                SELECT series_id, date, value 
                FROM observations 
                ORDER BY created_at DESC 
                LIMIT 10
            """)
            rows = cursor.fetchall()
            if rows:
                for row in rows:
                    print(f"   {row[0]}: {row[1]} = {row[2]}")
            else:
                print("   No observations found")