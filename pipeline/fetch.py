from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Awaitable, Callable

import aiohttp
import aiosqlite
from aiohttp_socks import ProxyConnector

from pipeline.score import score_download

CONCURRENCY = 20
TIMEOUT = aiohttp.ClientTimeout(total=15)

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config.json")


def _load_config() -> dict:
    try:
        with open(_CONFIG_PATH) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


async def fetch_all(
    db: aiosqlite.Connection,
    mode: str = "direct",
    max_score: float = 0.0,
    progress_cb: Callable[[int, int], Awaitable[None]] | None = None,
) -> None:
    if mode not in ("direct", "socks"):
        raise ValueError(f"Unsupported download mode: {mode!r}")

    if mode == "socks":
        config = _load_config()
        socks_url = config.get("socks_proxy_url", "")
        if not socks_url:
            raise ValueError("socks_proxy_url is not set in config.json")

    # Select URLs whose current score puts them in scope, excluding those the
    # user has explicitly rejected.
    async with db.execute(
        """SELECT id, url FROM urls
           WHERE (validity_score <= ? OR NOT EXISTS (SELECT 1 FROM downloads WHERE url_id = urls.id))
           AND (human_valid IS NULL OR human_valid = 1)""",
        (max_score,),
    ) as cur:
        urls = [(row[0], row[1]) async for row in cur]

    total = len(urls)
    done = 0
    sem = asyncio.Semaphore(CONCURRENCY)

    async def fetch_one(
        session: aiohttp.ClientSession, url_id: int, url: str
    ) -> None:
        nonlocal done
        async with sem:
            now = int(time.time())
            try:
                async with session.get(url, timeout=TIMEOUT) as r:
                    content = await r.text(errors="replace")
                    async with db.execute(
                        """INSERT INTO downloads
                               (url_id, mode, downloaded_at, http_status, headers, content)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (url_id, mode, now, r.status,
                         json.dumps(dict(r.headers)), content),
                    ) as cur:
                        download_id = cur.lastrowid
            except Exception as exc:
                async with db.execute(
                    """INSERT INTO downloads (url_id, mode, downloaded_at, error)
                       VALUES (?, ?, ?, ?)""",
                    (url_id, mode, now, str(exc)),
                ) as cur:
                    download_id = cur.lastrowid

            await db.commit()
            await score_download(download_id, db)

            done += 1
            if progress_cb:
                await progress_cb(done, total)

    if mode == "socks":
        connector = ProxyConnector.from_url(socks_url)
        session_ctx = aiohttp.ClientSession(connector=connector)
    else:
        session_ctx = aiohttp.ClientSession()

    async with session_ctx as session:
        await asyncio.gather(*[fetch_one(session, uid, url) for uid, url in urls])
