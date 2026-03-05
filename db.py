import aiosqlite

DB_PATH = "corpus.db"


async def open_db() -> aiosqlite.Connection:
    """Open the database, create tables if needed, and return the connection."""
    db = await aiosqlite.connect(DB_PATH, isolation_level=None)  # autocommit; transactions managed explicitly
    db.row_factory = aiosqlite.Row
    await _init(db)
    return db


async def _init(db: aiosqlite.Connection) -> None:
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")

    await db.executescript("""
        CREATE TABLE IF NOT EXISTS urls (
            id              INTEGER PRIMARY KEY,
            url             TEXT    NOT NULL UNIQUE,
            category        TEXT    NOT NULL,
            added_at        INTEGER NOT NULL,
            -- Rolled-up sum of reason scores from downloads/parses.
            -- Positive = system thinks valid.
            validity_score  REAL    NOT NULL DEFAULT 0,
            -- JSON list of {text: str, score: float, kind: str}.
            validity_reason TEXT,
            -- NULL = no human opinion; 1 = valid; 0 = invalid.
            -- Never overwritten by the system once set.
            human_valid     BOOLEAN
        );

        CREATE TABLE IF NOT EXISTS downloads (
            id              INTEGER PRIMARY KEY,
            url_id          INTEGER NOT NULL REFERENCES urls(id),
            mode            TEXT    NOT NULL,
            downloaded_at   INTEGER NOT NULL,
            http_status     INTEGER,
            headers         TEXT,           -- JSON, NULL if connection failed
            content         TEXT,           -- raw HTML, NULL if connection failed
            error           TEXT,           -- error message if connection failed
            validity_score  REAL    NOT NULL DEFAULT 0,
            validity_reason TEXT,           -- JSON list of {text, score, kind}
            human_valid     BOOLEAN
        );

        CREATE TABLE IF NOT EXISTS parses (
            id              INTEGER PRIMARY KEY,
            download_id     INTEGER NOT NULL REFERENCES downloads(id),
            mode            TEXT    NOT NULL,
            parsed_at       INTEGER NOT NULL,
            text            TEXT,
            metadata        TEXT,           -- JSON: title, author, date, …
            validity_score  REAL    NOT NULL DEFAULT 0,
            validity_reason TEXT,           -- JSON list of {text, score, kind}
            human_valid     BOOLEAN
        );

        CREATE TABLE IF NOT EXISTS keywords (
            id       INTEGER PRIMARY KEY,
            category TEXT, -- if null, means it applies to every category
            keyword  TEXT NOT NULL,
            -- Positive = evidence of validity; negative = red flag.
            score    REAL NOT NULL,
            UNIQUE (category, keyword)
        );

        CREATE INDEX IF NOT EXISTS idx_downloads_url_id
            ON downloads (url_id);
        CREATE INDEX IF NOT EXISTS idx_parses_download_id
            ON parses (download_id);
        CREATE INDEX IF NOT EXISTS idx_keywords_category
            ON keywords (category);
    """)

    await db.commit()
