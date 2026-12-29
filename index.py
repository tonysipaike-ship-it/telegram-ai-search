"""Local index of messages from groups the bot belongs to.

The Bot API cannot search Telegram as a whole, but a bot can remember
messages in groups it has been added to (with privacy mode disabled in
@BotFather, otherwise it only receives commands and mentions). Those
messages are stored in SQLite here so keywords can be searched across
all of the bot's groups later.

Only message text/captions, file names, chat title and a link back to
the message are stored — no sender identity.
"""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

DEFAULT_DB = "index.db"
URL_RE = re.compile(r"https?://[^\s<>\"]+|t\.me/[^\s<>\"]+")


@dataclass(frozen=True)
class KnownChat:
    """A group/channel the bot belongs to, for listing and relaying."""

    chat_id: int
    title: str
    username: str | None
    message_count: int
    last_seen: str  # ISO 8601 UTC


@dataclass(frozen=True)
class IndexedMessage:
    chat_id: int
    chat_title: str
    message_id: int
    text: str
    link: str
    date: str  # ISO 8601 UTC

    def format(self) -> str:
        snippet = " ".join(self.text.split())
        if len(snippet) > 160:
            snippet = snippet[:160] + "…"
        return f"📂 {self.chat_title}\n{snippet}\n{self.link}"


def message_link(chat_id: int, chat_username: str | None, message_id: int) -> str:
    if chat_username:
        return f"https://t.me/{chat_username}/{message_id}"
    # Supergroup/channel ids look like -1001234567890; t.me/c/ uses the rest.
    raw = str(chat_id)
    internal = raw[4:] if raw.startswith("-100") else raw.lstrip("-")
    return f"https://t.me/c/{internal}/{message_id}"


class MessageIndex:
    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or os.getenv("INDEX_DB", DEFAULT_DB)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                chat_id INTEGER NOT NULL,
                chat_title TEXT NOT NULL,
                message_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                link TEXT NOT NULL,
                date TEXT NOT NULL,
                PRIMARY KEY (chat_id, message_id)
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chats (
                chat_id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                username TEXT,
                last_seen TEXT NOT NULL
            )
            """
        )
        # Groups indexed before the chats table existed still show up.
        self._conn.execute(
            """
            INSERT OR IGNORE INTO chats (chat_id, title, username, last_seen)
            SELECT chat_id, chat_title, NULL, MAX(date)
            FROM messages GROUP BY chat_id, chat_title
            """
        )
        self._conn.commit()

    def remember_chat(self, chat_id: int, title: str,
                      username: str | None = None,
                      date: datetime | None = None) -> None:
        """Record a group/channel the bot is in, even with no messages yet."""
        when = (date or datetime.now(timezone.utc)).astimezone(timezone.utc)
        self._conn.execute(
            """
            INSERT INTO chats (chat_id, title, username, last_seen)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                title = excluded.title,
                username = excluded.username,
                last_seen = MAX(chats.last_seen, excluded.last_seen)
            """,
            (chat_id, title or "未命名群组", username, when.isoformat()),
        )
        self._conn.commit()

    def forget_chat(self, chat_id: int) -> None:
        """Drop a group/channel the bot was removed from (index is kept)."""
        self._conn.execute("DELETE FROM chats WHERE chat_id = ?", (chat_id,))
        self._conn.commit()

    def chats(self) -> list[KnownChat]:
        """Known groups/channels, most recently active first."""
        rows = self._conn.execute(
            """
            SELECT c.chat_id, c.title, c.username,
                   COUNT(m.message_id), c.last_seen
            FROM chats c
            LEFT JOIN messages m ON m.chat_id = c.chat_id
            GROUP BY c.chat_id
            ORDER BY c.last_seen DESC
            """
        ).fetchall()
        return [KnownChat(*row) for row in rows]

    def add(self, chat_id: int, chat_title: str, chat_username: str | None,
            message_id: int, text: str,
            date: datetime | None = None) -> bool:
        """Index one message. Returns False if there was nothing to store."""
        self.remember_chat(chat_id, chat_title, chat_username, date)
        text = (text or "").strip()
        if not text:
            return False
        when = (date or datetime.now(timezone.utc)).astimezone(timezone.utc)
        self._conn.execute(
            """
            INSERT INTO messages (chat_id, chat_title, message_id, text, link, date)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, message_id) DO UPDATE SET
                chat_title = excluded.chat_title,
                text = excluded.text,
                link = excluded.link
            """,
            (chat_id, chat_title or "未命名群组", message_id, text,
             message_link(chat_id, chat_username, message_id),
             when.isoformat()),
        )
        self._conn.commit()
        return True

    def search(self, query: str, limit: int = 8) -> list[IndexedMessage]:
        """Keyword search across all indexed groups.

        Messages containing the whole phrase rank first, then messages
        matching individual words; newer messages first within a tier.
        """
        query = query.strip()
        if not query:
            return []
        words = [w for w in re.split(r"\s+", query) if w]
        clauses = " OR ".join("text LIKE ?" for _ in words)
        params = [f"%{w}%" for w in words]
        rows = self._conn.execute(
            f"""
            SELECT chat_id, chat_title, message_id, text, link, date,
                   CASE WHEN text LIKE ? THEN 0 ELSE 1 END AS tier
            FROM messages
            WHERE {clauses}
            ORDER BY tier, date DESC
            LIMIT ?
            """,
            [f"%{query}%", *params, limit],
        ).fetchall()
        return [IndexedMessage(*row[:6]) for row in rows]

    def stats(self) -> tuple[int, int]:
        """(indexed messages, distinct groups)."""
        messages, groups = self._conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT chat_id) FROM messages"
        ).fetchone()
        return messages, groups

    def close(self) -> None:
        self._conn.close()
