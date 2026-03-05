"""
Validity scoring and score roll-up.

Score model
-----------
Each entity (download, parse) accumulates a list of reasons:
    [{"text": str, "score": float, "kind": str}, …]

The entity's validity_score is the running sum of all reason scores:
    positive → system thinks the record is ok
    negative → system thinks something is wrong

Roll-up chain:
    parse  → download  (download.validity_score = own_score + max(child parse scores))
    download → url     (url.validity_score = max(child download scores))

validity_reason always stores ONLY the entity's own reasons (not children's),
so it can be re-read and re-summed without double-counting.
"""

from __future__ import annotations

import json
from typing import Any

import aiosqlite

Reason = dict[str, Any]  # {text: str, score: float, kind: str}


# ---------------------------------------------------------------------------
# Block patterns (checked against raw HTML)
# ---------------------------------------------------------------------------

_BLOCK_PATTERNS: list[tuple[str, str]] = [
    ("<h1>403 Forbidden</h1>",                                          "Forbidden page"),
    ("<h1>Forbidden</h1>",                                              "Forbidden page"),
    ("<hr><center>nginx</center>",                                      "nginx error page"),
    ("Access to resource was blocked",                                  "Access blocked"),
    ("The script encountered an error and will be aborted.",            "Script error"),
    ('src="/__qrator/qauth.js"',                                        "Qrator CAPTCHA"),
    ("Для разблокировки предоставьте информацию",                       "Access blocked (ru)"),
    ("<h1>403</h1>",                                                    "403 error"),
    ("<title>Страница не найдена</title>",                              "Page not found (ru)"),
    ("You don't have permission to access",                             "Permission denied"),
    ("Client does not have access rights",                              "Access denied"),
    ("If you are not a bot, please copy the report",                    "Bot check"),
    ("Страница, на которую Вы пытаетесь перейти не найдена",           "Page not found (ru)"),
    ("<title>Document</title>",                                         "Empty document title"),
    ('href="https://yandex.ru/support/smart-captcha/',                  "Yandex CAPTCHA"),
    ("You need to enable JavaScript to run this app.",                  "JS-only app"),
]


# ---------------------------------------------------------------------------
# Reason helpers
# ---------------------------------------------------------------------------

def _r(text: str, score: float, kind: str) -> Reason:
    return {"text": text, "score": score, "kind": kind}


def _own_download_reasons(
    http_status: int | None,
    content: str | None,
    error: str | None,
    keywords: list[dict],
) -> list[Reason]:
    reasons: list[Reason] = []

    if error is not None:
        reasons.append(_r(f"Connection error: {error[:100]}", -1.0, "connection_error"))
        return reasons  # nothing more to check

    if http_status is not None and http_status >= 400:
        reasons.append(_r(f"HTTP {http_status}", -1.0, "http_status"))

    if not content or len(content) < 100:
        reasons.append(_r("Content too short or missing", -1.0, "content_empty"))
        return reasons

    for pattern, label in _BLOCK_PATTERNS:
        if pattern in content:
            reasons.append(_r(f"Block pattern: {label}", -0.5, "block_pattern"))

    content_lower = content.lower()
    for kw in keywords:
        if kw["keyword"].lower() in content_lower:
            reasons.append(_r(f"Keyword '{kw['keyword']}'", kw["score"], "keyword"))

    return reasons


def _own_parse_reasons(text: str | None, keywords: list[dict]) -> list[Reason]:
    reasons: list[Reason] = []

    if not text or not text.strip():
        reasons.append(_r("No text extracted", -1.0, "empty_text"))
        return reasons

    text_lower = text.lower()
    for kw in keywords:
        if kw["keyword"].lower() in text_lower:
            reasons.append(_r(f"Keyword '{kw['keyword']}'", kw["score"], "keyword"))

    return reasons


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

async def _keywords_for_url(url_id: int, db: aiosqlite.Connection) -> list[dict]:
    async with db.execute(
        """SELECT keyword, score FROM keywords
           WHERE category = (SELECT category FROM urls WHERE id = ?) OR category = ''""",
        (url_id,),
    ) as cur:
        return [{"keyword": row[0], "score": row[1]} async for row in cur]


async def _recompute_download_composite(
    download_id: int, db: aiosqlite.Connection
) -> None:
    """
    Recompute download.validity_score from its stored own-reasons plus the
    best (max) child parse score.  Does NOT re-analyse the HTML.
    """
    async with db.execute(
        "SELECT validity_reason FROM downloads WHERE id = ?", (download_id,)
    ) as cur:
        row = await cur.fetchone()
    own_score = sum(r["score"] for r in json.loads(row[0] or "[]"))

    async with db.execute(
        "SELECT validity_score FROM parses WHERE download_id = ?", (download_id,)
    ) as cur:
        parse_scores = [row[0] async for row in cur]

    best_parse = max(parse_scores, default=0.0)
    await db.execute(
        "UPDATE downloads SET validity_score = ? WHERE id = ?",
        (own_score + best_parse, download_id),
    )


async def _recompute_url_score(url_id: int, db: aiosqlite.Connection) -> None:
    """Recompute url.validity_score = max child download score + own reasons (e.g. human bonus)."""
    async with db.execute(
        "SELECT validity_score FROM downloads WHERE url_id = ?", (url_id,)
    ) as cur:
        dl_scores = [row[0] async for row in cur]

    async with db.execute(
        "SELECT validity_reason FROM urls WHERE id = ?", (url_id,)
    ) as cur:
        url_row = await cur.fetchone()
    own_score = sum(r["score"] for r in json.loads((url_row or ("[]",))[0] or "[]"))

    await db.execute(
        "UPDATE urls SET validity_score = ? WHERE id = ?",
        (max(dl_scores, default=0.0) + own_score, url_id),
    )


# ---------------------------------------------------------------------------
# Human-valid score helpers
# ---------------------------------------------------------------------------

_HUMAN_UPVOTE_KIND = "human_upvote"


def _apply_human_bonus(
    reasons: list[Reason], upvoted: bool, bonus: float, label: str = "Human upvote"
) -> list[Reason]:
    """Return a new reasons list with the human_upvote entry added or removed."""
    filtered = [r for r in reasons if r.get("kind") != _HUMAN_UPVOTE_KIND]
    if upvoted:
        filtered.append(_r(label, bonus, _HUMAN_UPVOTE_KIND))
    return filtered


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def score_download(download_id: int, db: aiosqlite.Connection) -> None:
    """
    Analyse a download row, persist its own reasons, set the initial composite
    score (no parses yet), and roll up to the parent url.
    """
    # --- reads (outside transaction) ---
    async with db.execute(
        "SELECT http_status, content, error, url_id FROM downloads WHERE id = ?",
        (download_id,),
    ) as cur:
        row = await cur.fetchone()
    if row is None:
        return

    http_status, content, error, url_id = row[0], row[1], row[2], row[3]
    keywords = await _keywords_for_url(url_id, db)

    # --- compute ---
    reasons = _own_download_reasons(http_status, content, error, keywords)
    own_score = sum(r["score"] for r in reasons)

    # --- writes (short transaction) ---
    await db.execute("BEGIN IMMEDIATE")
    try:
        await db.execute(
            "UPDATE downloads SET validity_reason = ?, validity_score = ? WHERE id = ?",
            (json.dumps(reasons), own_score, download_id),
        )
        await _recompute_url_score(url_id, db)
        await db.execute("COMMIT")
    except Exception:
        await db.execute("ROLLBACK")
        raise


async def score_parse(parse_id: int, db: aiosqlite.Connection) -> None:
    """
    Analyse a parse row, persist its own reasons, then roll up through the
    parent download (recomputing its composite) and up to the url.
    """
    # --- reads (outside transaction) ---
    async with db.execute(
        """SELECT p.text, p.download_id, d.url_id
           FROM parses p JOIN downloads d ON p.download_id = d.id
           WHERE p.id = ?""",
        (parse_id,),
    ) as cur:
        row = await cur.fetchone()
    if row is None:
        return

    text, download_id, url_id = row[0], row[1], row[2]
    keywords = await _keywords_for_url(url_id, db)

    # --- compute ---
    reasons = _own_parse_reasons(text, keywords)
    score = sum(r["score"] for r in reasons)

    # --- writes (short transaction) ---
    await db.execute("BEGIN IMMEDIATE")
    try:
        await db.execute(
            "UPDATE parses SET validity_score = ?, validity_reason = ? WHERE id = ?",
            (score, json.dumps(reasons), parse_id),
        )
        await _recompute_download_composite(download_id, db)
        await _recompute_url_score(url_id, db)
        await db.execute("COMMIT")
    except Exception:
        await db.execute("ROLLBACK")
        raise


async def apply_human_valid_url(
    url_id: int, human_valid: bool | None, db: aiosqlite.Connection
) -> None:
    """Set human_valid on a URL and adjust its score (+30 bonus if upvoted)."""
    # --- reads (outside transaction) ---
    async with db.execute(
        "SELECT validity_reason FROM urls WHERE id = ?", (url_id,)
    ) as cur:
        row = await cur.fetchone()
    if row is None:
        return
    async with db.execute(
        "SELECT validity_score FROM downloads WHERE url_id = ?", (url_id,)
    ) as cur:
        dl_scores = [r[0] async for r in cur]

    # --- compute ---
    reasons = _apply_human_bonus(
        json.loads(row[0] or "[]"), human_valid is True, bonus=30.0,
        label=f"URL #{url_id} upvoted by user",
    )
    rollup = max(dl_scores, default=0.0)
    own_score = sum(r["score"] for r in reasons)

    # --- writes (short transaction) ---
    await db.execute("BEGIN IMMEDIATE")
    try:
        await db.execute(
            "UPDATE urls SET human_valid = ?, validity_reason = ?, validity_score = ? WHERE id = ?",
            (human_valid, json.dumps(reasons), rollup + own_score, url_id),
        )
        await db.execute("COMMIT")
    except Exception:
        await db.execute("ROLLBACK")
        raise


async def apply_human_valid_parse(
    parse_id: int, human_valid: bool | None, db: aiosqlite.Connection
) -> None:
    """Set human_valid on a parse and adjust its score (+10 bonus if upvoted).
    When downvoting (human_valid=False), also applies to all parses with identical text."""
    # --- reads (outside transaction) ---
    async with db.execute(
        "SELECT validity_reason, download_id, text FROM parses WHERE id = ?", (parse_id,)
    ) as cur:
        row = await cur.fetchone()
    if row is None:
        return
    download_id, text = row[1], row[2]

    # When downvoting, collect all parse IDs with the same text
    if human_valid is False and text:
        async with db.execute(
            "SELECT id, validity_reason, download_id FROM parses WHERE text = ?", (text,)
        ) as cur:
            duplicates = [(r[0], r[1], r[2]) async for r in cur]
    else:
        duplicates = [(parse_id, row[0], download_id)]

    # Collect all affected download_ids → url_ids for rollup
    affected_download_ids = list({r[2] for r in duplicates})
    affected_url_ids = []
    for dl_id in affected_download_ids:
        async with db.execute("SELECT url_id FROM downloads WHERE id = ?", (dl_id,)) as cur:
            dl_row = await cur.fetchone()
        if dl_row:
            affected_url_ids.append(dl_row[0])
    affected_url_ids = list(set(affected_url_ids))

    # --- writes (short transaction) ---
    await db.execute("BEGIN IMMEDIATE")
    try:
        for dup_id, dup_reasons_json, dup_dl_id in duplicates:
            reasons = _apply_human_bonus(
                json.loads(dup_reasons_json or "[]"), human_valid is True, bonus=10.0,
                label=f"Parse #{dup_id} upvoted by user",
            )
            score = sum(r["score"] for r in reasons)
            await db.execute(
                "UPDATE parses SET human_valid = ?, validity_reason = ?, validity_score = ? WHERE id = ?",
                (human_valid, json.dumps(reasons), score, dup_id),
            )
        for dl_id in affected_download_ids:
            await _recompute_download_composite(dl_id, db)
        for url_id in affected_url_ids:
            await _recompute_url_score(url_id, db)
        await db.execute("COMMIT")
    except Exception:
        await db.execute("ROLLBACK")
        raise


async def apply_human_valid_download(
    download_id: int, human_valid: bool | None, db: aiosqlite.Connection
) -> None:
    """Set human_valid on a download and adjust its score (+20 bonus if upvoted)."""
    # --- reads (outside transaction) ---
    async with db.execute(
        "SELECT validity_reason, url_id FROM downloads WHERE id = ?", (download_id,)
    ) as cur:
        row = await cur.fetchone()
    if row is None:
        return

    # --- compute ---
    own_reasons = _apply_human_bonus(
        json.loads(row[0] or "[]"), human_valid is True, bonus=20.0,
        label=f"Download #{download_id} upvoted by user",
    )
    url_id = row[1]

    # --- writes (short transaction) ---
    await db.execute("BEGIN IMMEDIATE")
    try:
        await db.execute(
            "UPDATE downloads SET human_valid = ?, validity_reason = ? WHERE id = ?",
            (human_valid, json.dumps(own_reasons), download_id),
        )
        await _recompute_download_composite(download_id, db)
        await _recompute_url_score(url_id, db)
        await db.execute("COMMIT")
    except Exception:
        await db.execute("ROLLBACK")
        raise


async def rerank_all(
    db: aiosqlite.Connection,
    progress_cb=None,
) -> None:
    """
    Re-score every download and parse from scratch using the current keywords.
    Own reasons are rewritten for all rows first, then roll-up scores are
    recomputed bottom-up so no double-counting occurs.
    """
    async with db.execute("SELECT id FROM downloads ORDER BY id") as cur:
        download_ids = [row[0] async for row in cur]
    async with db.execute("SELECT id FROM parses ORDER BY id") as cur:
        parse_ids = [row[0] async for row in cur]

    await db.execute("BEGIN IMMEDIATE")

    total = len(download_ids) + len(parse_ids)
    done = 0

    for dl_id in download_ids:
        async with db.execute(
            "SELECT http_status, content, error, url_id, human_valid FROM downloads WHERE id = ?",
            (dl_id,),
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            continue
        http_status, content, error, url_id, human_valid = row
        keywords = await _keywords_for_url(url_id, db)
        reasons = _own_download_reasons(http_status, content, error, keywords)
        reasons = _apply_human_bonus(reasons, human_valid == 1, bonus=20.0,
                                     label=f"Download #{dl_id} upvoted by user")
        own_score = sum(r["score"] for r in reasons)
        await db.execute(
            "UPDATE downloads SET validity_reason = ?, validity_score = ? WHERE id = ?",
            (json.dumps(reasons), own_score, dl_id),
        )
        done += 1
        if progress_cb:
            await progress_cb(done, total)

    for parse_id in parse_ids:
        async with db.execute(
            """SELECT p.text, p.download_id, d.url_id, p.human_valid
               FROM parses p JOIN downloads d ON p.download_id = d.id
               WHERE p.id = ?""",
            (parse_id,),
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            continue
        text, download_id, url_id, human_valid = row
        keywords = await _keywords_for_url(url_id, db)
        reasons = _own_parse_reasons(text, keywords)
        reasons = _apply_human_bonus(reasons, human_valid == 1, bonus=10.0,
                                     label=f"Parse #{parse_id} upvoted by user")
        score = sum(r["score"] for r in reasons)
        await db.execute(
            "UPDATE parses SET validity_score = ?, validity_reason = ? WHERE id = ?",
            (score, json.dumps(reasons), parse_id),
        )
        done += 1
        if progress_cb:
            await progress_cb(done, total)

    # Roll-up: recompute download composites (own + child parse scores)
    for dl_id in download_ids:
        await _recompute_download_composite(dl_id, db)

    # Roll-up: recompute url scores
    async with db.execute("SELECT DISTINCT url_id FROM downloads") as cur:
        url_ids = [row[0] async for row in cur]
    for url_id in url_ids:
        await _recompute_url_score(url_id, db)

    await db.execute("COMMIT")
