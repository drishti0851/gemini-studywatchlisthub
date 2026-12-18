from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator

DB_PATH = Path(__file__).resolve().parent.parent / "hub.db"


def get_connection() -> sqlite3.Connection:
    """Create and return a configured SQLite connection."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Context manager that yields a SQLite connection, commits on success, and closes cleanly."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize SQLite tables if they do not already exist."""
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                external_id TEXT,
                media_type TEXT NOT NULL CHECK (media_type IN ('movie', 'show', 'book')),
                title TEXT NOT NULL,
                subtitle TEXT,
                cover_url TEXT,
                status TEXT NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'in_progress', 'completed')),
                total_runtime_mins INTEGER,
                resume_position TEXT,
                resume_percent INTEGER DEFAULT 0 CHECK (resume_percent >= 0 AND resume_percent <= 100),
                rating INTEGER CHECK (rating IS NULL OR (rating >= 1 AND rating <= 5)),
                notes TEXT,
                last_watched_at DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                subject TEXT DEFAULT 'General',
                content TEXT NOT NULL,
                studied_date TEXT,
                ai_summary TEXT,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS daily_revisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                revision_date TEXT NOT NULL,
                note_id INTEGER NOT NULL,
                quick_points TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE
            );
            """
        )
