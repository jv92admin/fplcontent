"""
Minimal database interface for integrations.

Provides a simple SQLite database for caching API data during pipeline runs.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Optional


class SimpleDatabase:
    """Minimal database interface for API data caching."""
    
    def __init__(self, db_path: str = "data/fantrax.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_tables()
    
    def _init_tables(self):
        """Initialize basic tables if they don't exist."""
        with self.connection() as conn:
            # FPL bootstrap cache
            conn.execute("""
                CREATE TABLE IF NOT EXISTS fpl_bootstrap (
                    id INTEGER PRIMARY KEY,
                    data_type TEXT,
                    data BLOB,
                    cached_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # FPL league standings
            conn.execute("""
                CREATE TABLE IF NOT EXISTS fpl_league_standings (
                    entry_id INTEGER PRIMARY KEY,
                    league_id TEXT,
                    data BLOB,
                    cached_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Fantrax teams
            conn.execute("""
                CREATE TABLE IF NOT EXISTS fantrax_teams (
                    team_id TEXT PRIMARY KEY,
                    league_id TEXT,
                    data BLOB,
                    cached_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Fantrax rosters
            conn.execute("""
                CREATE TABLE IF NOT EXISTS fantrax_rosters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    team_id TEXT,
                    week INTEGER,
                    data BLOB,
                    cached_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            conn.commit()
    
    @contextmanager
    def connection(self):
        """Get database connection context manager."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Enable column access by name
        try:
            yield conn
        finally:
            conn.close()


# Global database instance
_database: Optional[SimpleDatabase] = None


def get_database() -> SimpleDatabase:
    """Get the global database instance."""
    global _database
    if _database is None:
        _database = SimpleDatabase()
    return _database
