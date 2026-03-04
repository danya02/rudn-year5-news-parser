import sqlite3


def connect_html():
    conn = sqlite3.connect("fetched_html.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE IF NOT EXISTS html (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, unix_time INTEGER NOT NULL, mode TEXT NOT NULL, status INTEGER NOT NULL, headers JSON NOT NULL, content TEXT NOT NULL, is_valid BOOLEAN)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS url_index ON html (url)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS errors (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, unix_time INTEGER NOT NULL, error_text TEXT NOT NULL)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS error_url_index ON errors (url)")
    return conn


def connect_parse():
    conn = sqlite3.connect("parsed_html.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE IF NOT EXISTS parsed(id INTEGER PRIMARY KEY AUTOINCREMENT, unix_time INTEGER NOT NULL, src_url TEXT NOT NULL, mode TEXT NOT NULL, content TEXT NOT NULL, is_valid BOOLEAN)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS src_url_index ON parsed (src_url)")
    return conn
