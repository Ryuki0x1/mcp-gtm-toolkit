"""Persist local notes using parameterized SQLite statements."""
import os
from contextlib import closing
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit


def database() -> Path:
    return Path(os.environ.get('GTM_DB_PATH', 'data/gtm_notes.db')).expanduser()


def connect() -> sqlite3.Connection:
    path = database()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.execute('CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, domain TEXT NOT NULL, category TEXT NOT NULL, summary TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
    return db


def save_lead_note(domain: str, category: str, summary: str) -> dict:
    domain, category, summary = domain.strip().lower(), category.strip(), summary.strip()
    if not domain or len(domain) > 253 or any(c in domain for c in '/?#@:\\ ') or not urlsplit('https://' + domain).hostname:
        raise ValueError('Provide a valid domain without a URL or path')
    if not category or len(category) > 100 or not summary or len(summary) > 2000:
        raise ValueError('Category must be 1–100 and summary 1–2000 characters')
    with closing(connect()) as db:
        with db:
            cur = db.execute('INSERT INTO notes (domain, category, summary) VALUES (?, ?, ?)', (domain, category, summary))
            return {'id': cur.lastrowid, 'domain': domain, 'category': category, 'summary': summary}


def recent_notes() -> list[dict]:
    path = database().resolve()
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute('SELECT id, domain, category, summary, created_at FROM notes ORDER BY id DESC LIMIT 20')]
