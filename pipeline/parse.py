from __future__ import annotations

import asyncio
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Awaitable, Callable

import aiosqlite
import justext
import trafilatura
from readability import Document

from pipeline.score import score_parse

_executor = ThreadPoolExecutor()

# Fields trafilatura puts in its JSON output that we promote to the dedicated
# `text` column.  Everything else goes into `metadata`.
_TEXT_FIELDS = {"text", "raw_text"}

_SUPPORTED_MODES = ("trafilatura", "justext", "readability")


def _extract_trafilatura(content: str) -> tuple[str | None, str | None]:
    raw = trafilatura.extract(content, output_format="json", with_metadata=True)
    if raw is None:
        return None, None
    try:
        full = json.loads(raw)
        if isinstance(full, dict):
            text = full.get("text") or full.get("raw_text")
            meta_only = {k: v for k, v in full.items() if k not in _TEXT_FIELDS}
            return text, json.dumps(meta_only)
    except (json.JSONDecodeError, TypeError):
        return raw, None
    return None, None


def _extract_justext(content: str) -> tuple[str | None, str | None]:
    try:
        paragraphs = justext.justext(content, justext.get_stoplist("Russian"))
        good = [p.text for p in paragraphs if not p.is_boilerplate]
        text = "\n\n".join(good) if good else None
        return text, None
    except Exception:
        return None, None


def _extract_readability(content: str) -> tuple[str | None, str | None]:
    try:
        doc = Document(content)
        title = doc.title()
        # summary() returns cleaned HTML — strip tags to get plain text
        html = doc.summary()
        plain = re.sub(r"<[^>]+>", " ", html)
        plain = re.sub(r"\s+", " ", plain).strip()
        text = plain if plain else None
        metadata = json.dumps({"title": title}) if title else None
        return text, metadata
    except Exception:
        return None, None


_EXTRACTORS = {
    "trafilatura": _extract_trafilatura,
    "justext": _extract_justext,
    "readability": _extract_readability,
}


async def parse_all(
    db: aiosqlite.Connection,
    mode: str = "trafilatura",
    max_score: float = 0.0,
    progress_cb: Callable[[int, int], Awaitable[None]] | None = None,
) -> None:
    if mode not in _SUPPORTED_MODES:
        raise ValueError(f"Unsupported parse mode: {mode!r}")

    # Only attempt downloads that have content and aren't human-rejected.
    async with db.execute(
        """SELECT id, content FROM downloads
           WHERE (validity_score <= ? OR NOT EXISTS (SELECT 1 FROM parses WHERE download_id = downloads.id))
           AND content IS NOT NULL
           AND (human_valid IS NULL OR human_valid = 1)""",
        (max_score,),
    ) as cur:
        downloads = [(row[0], row[1]) async for row in cur]

    total = len(downloads)
    done = 0
    loop = asyncio.get_running_loop()

    for download_id, content in downloads:
        now = int(time.time())

        text, metadata = await loop.run_in_executor(
            _executor, _EXTRACTORS[mode], content
        )

        async with db.execute(
            """INSERT INTO parses (download_id, mode, parsed_at, text, metadata)
               VALUES (?, ?, ?, ?, ?)""",
            (download_id, mode, now, text, metadata),
        ) as cur:
            parse_id = cur.lastrowid

        await db.commit()
        await score_parse(parse_id, db)

        done += 1
        if progress_cb:
            await progress_cb(done, total)
