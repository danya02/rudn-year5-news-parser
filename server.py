from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from dataclasses import asdict

from sanic import Sanic
from sanic.response import json as sanic_json

import db
import jobs
from pipeline import fetch as fetch_pipeline
from pipeline import parse as parse_pipeline
from pipeline import score as score_pipeline

app = Sanic("news-corpus")


def _bool(v):
    """Convert SQLite 0/1/None to Python bool/None for JSON serialisation."""
    return None if v is None else bool(v)


# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------

@app.middleware("response")
async def add_cors_headers(request, response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"


@app.route("/api/<path:path>", methods=["OPTIONS"])
async def options_preflight(request, path: str):
    return sanic_json({}, status=204)


# ---------------------------------------------------------------------------
# Database lifecycle
# ---------------------------------------------------------------------------

@app.before_server_start
async def setup(app):
    app.ctx.db = await db.open_db()


@app.after_server_stop
async def teardown(app):
    await app.ctx.db.close()


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------

@app.get("/api/stats")
async def get_stats(request):
    d = request.app.ctx.db

    async def n(sql: str) -> int:
        async with d.execute(sql) as cur:
            return (await cur.fetchone())[0]

    return sanic_json({
        "urls": {
            "total":         await n("SELECT COUNT(*) FROM urls"),
            "positive":      await n("SELECT COUNT(*) FROM urls WHERE validity_score > 0"),
            "negative":      await n("SELECT COUNT(*) FROM urls WHERE validity_score < 0"),
            "human_valid":   await n("SELECT COUNT(*) FROM urls WHERE human_valid = 1"),
            "human_invalid": await n("SELECT COUNT(*) FROM urls WHERE human_valid = 0"),
        },
        "downloads": {
            "total":           await n("SELECT COUNT(*) FROM downloads"),
            "urls_fetched":    await n("SELECT COUNT(*) FROM urls WHERE EXISTS (SELECT 1 FROM downloads WHERE url_id = urls.id)"),
            "urls_fetched_ok": await n("SELECT COUNT(*) FROM urls WHERE validity_score > 0 AND EXISTS (SELECT 1 FROM downloads WHERE url_id = urls.id)"),
            "positive":        await n("SELECT COUNT(*) FROM downloads WHERE validity_score > 0"),
            "negative":        await n("SELECT COUNT(*) FROM downloads WHERE validity_score < 0"),
            "human_valid":     await n("SELECT COUNT(*) FROM downloads WHERE human_valid = 1"),
            "human_invalid":   await n("SELECT COUNT(*) FROM downloads WHERE human_valid = 0"),
        },
        "parses": {
            "total":           await n("SELECT COUNT(*) FROM parses"),
            "urls_parsed_ok":  await n("SELECT COUNT(*) FROM urls WHERE validity_score > 0 AND EXISTS (SELECT 1 FROM downloads d JOIN parses p ON p.download_id = d.id WHERE d.url_id = urls.id AND p.validity_score > 0)"),
            "positive":        await n("SELECT COUNT(*) FROM parses WHERE validity_score > 0"),
            "negative":        await n("SELECT COUNT(*) FROM parses WHERE validity_score < 0"),
            "human_valid":     await n("SELECT COUNT(*) FROM parses WHERE human_valid = 1"),
            "human_invalid": await n("SELECT COUNT(*) FROM parses WHERE human_valid = 0"),
        },
    })


# ---------------------------------------------------------------------------
# URL management
# ---------------------------------------------------------------------------

@app.post("/api/urls")
async def add_urls(request):
    """Bulk-add URLs.  Body: {"urls": [...], "category": "pre"}"""
    body = request.json or {}
    category = (body.get("category") or "").strip()
    if not category:
        return sanic_json({"error": "category is required"}, status=400)

    now = int(time.time())
    added = skipped = 0

    for raw_url in body.get("urls", []):
        url = (raw_url or "").strip()
        if not url:
            continue
        try:
            await request.app.ctx.db.execute(
                "INSERT INTO urls (url, category, added_at) VALUES (?, ?, ?)",
                (url, category, now),
            )
            added += 1
        except sqlite3.IntegrityError:
            skipped += 1

    await request.app.ctx.db.commit()
    return sanic_json({"added": added, "skipped": skipped})


_URLS_SORT = {'id', 'url', 'category', 'added_at', 'validity_score', 'validity_score_abs'}

_URLS_SORT_COL = {
    'validity_score_abs': 'ABS(validity_score)',
}

@app.get("/api/urls")
async def list_urls(request):
    d = request.app.ctx.db
    page      = max(1, int(request.args.get("page", 1)))
    page_size = max(1, min(100, int(request.args.get("page_size", 25))))
    category  = request.args.get("category", "").strip()
    sort_by   = request.args.get("sort_by", "id").strip()
    sort_desc = request.args.get("sort_desc", "1") != "0"
    if sort_by not in _URLS_SORT:
        sort_by = "id"
    sort_col = _URLS_SORT_COL.get(sort_by, sort_by)
    order = f"{sort_col} {'DESC' if sort_desc else 'ASC'}"

    conditions: list[str] = []
    params: list = []
    if category:
        conditions.append("category = ?")
        params.append(category)

    where  = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    offset = (page - 1) * page_size

    async with d.execute(f"SELECT COUNT(*) FROM urls {where}", params) as cur:
        total = (await cur.fetchone())[0]

    async with d.execute(
        f"""SELECT id, url, category, added_at, validity_score, human_valid, validity_reason,
                   (SELECT COUNT(*) FROM downloads WHERE url_id = urls.id) AS download_count,
                   (SELECT COUNT(*) FROM parses p JOIN downloads dl ON p.download_id = dl.id WHERE dl.url_id = urls.id) AS parse_count,
                   (SELECT MAX(dl2.validity_score) FROM downloads dl2 WHERE dl2.url_id = urls.id) AS best_download_score,
                   (SELECT dl2.id FROM downloads dl2 WHERE dl2.url_id = urls.id ORDER BY dl2.validity_score DESC LIMIT 1) AS best_download_id
            FROM urls {where} ORDER BY {order} LIMIT ? OFFSET ?""",
        params + [page_size, offset],
    ) as cur:
        rows = await cur.fetchall()

    def _try_json(s):
        if not s:
            return None
        try:
            return json.loads(s)
        except (json.JSONDecodeError, TypeError):
            return None

    return sanic_json({
        "total":     total,
        "page":      page,
        "page_size": page_size,
        "urls": [
            {"id": r[0], "url": r[1], "category": r[2],
             "added_at": r[3], "validity_score": r[4], "human_valid": _bool(r[5]),
             "validity_reason": _try_json(r[6]),
             "download_count": r[7], "parse_count": r[8],
             "best_download_score": r[9], "best_download_id": r[10]}
            for r in rows
        ],
    })


@app.patch("/api/urls/<url_id:int>")
async def patch_url(request, url_id: int):
    """Set human_valid on a URL.  Body: {"human_valid": true|false|null}"""
    body = request.json or {}
    human_valid = body.get("human_valid")  # True / False / None
    await score_pipeline.apply_human_valid_url(url_id, human_valid, request.app.ctx.db)
    return sanic_json({"ok": True})


# ---------------------------------------------------------------------------
# Articles (parses)
# ---------------------------------------------------------------------------

_ARTICLES_SORT = {
    'id':                   'p.id',
    'parsed_at':            'p.parsed_at',
    'validity_score':       'p.validity_score',
    'validity_score_abs':   'ABS(p.validity_score)',
    'category':             'u.category',
}

@app.get("/api/articles")
async def list_articles(request):
    d = request.app.ctx.db
    page      = max(1, int(request.args.get("page", 1)))
    page_size = max(1, min(100, int(request.args.get("page_size", 25))))
    search      = request.args.get("search", "").strip()
    category    = request.args.get("category", "").strip()
    url_id_s    = request.args.get("url_id", "").strip()
    download_id_s = request.args.get("download_id", "").strip()
    sort_by     = request.args.get("sort_by", "id").strip()
    sort_desc   = request.args.get("sort_desc", "1") != "0"
    sort_col    = _ARTICLES_SORT.get(sort_by, 'p.id')
    order       = f"{sort_col} {'DESC' if sort_desc else 'ASC'}"

    conditions: list[str] = []
    params: list = []
    if category:
        conditions.append("u.category = ?")
        params.append(category)
    if search:
        conditions.append("p.text LIKE ?")
        params.append(f"%{search}%")
    if url_id_s:
        conditions.append("u.id = ?")
        params.append(int(url_id_s))
    if download_id_s:
        conditions.append("p.download_id = ?")
        params.append(int(download_id_s))

    where  = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    offset = (page - 1) * page_size

    base = """FROM parses p
              JOIN downloads dl ON p.download_id = dl.id
              JOIN urls u ON dl.url_id = u.id"""

    async with d.execute(f"SELECT COUNT(*) {base} {where}", params) as cur:
        total = (await cur.fetchone())[0]

    async with d.execute(
        f"""SELECT p.id, p.mode, p.parsed_at, p.validity_score, p.human_valid,
                   p.metadata, u.url, u.category, p.validity_reason,
                   p.download_id, dl.url_id
            {base} {where}
            ORDER BY {order} LIMIT ? OFFSET ?""",
        params + [page_size, offset],
    ) as cur:
        rows = await cur.fetchall()

    def _try_json(s):
        if not s:
            return None
        try:
            return json.loads(s)
        except (json.JSONDecodeError, TypeError):
            return None

    articles = []
    for row in rows:
        meta: dict = {}
        if row[5]:
            try:
                m = json.loads(row[5])
                if isinstance(m, dict):
                    meta = {k: m.get(k) for k in ("title", "author", "date")}
            except (json.JSONDecodeError, TypeError):
                pass
        articles.append({
            "id":               row[0],
            "mode":             row[1],
            "parsed_at":        row[2],
            "validity_score":   row[3],
            "human_valid":      _bool(row[4]),
            "url":              row[6],
            "category":         row[7],
            "validity_reason":  _try_json(row[8]),
            "download_id":      row[9],
            "url_id":           row[10],
            **meta,
        })

    return sanic_json({"total": total, "page": page, "page_size": page_size,
                       "articles": articles})


@app.get("/api/articles/<article_id:int>")
async def get_article(request, article_id: int):
    d = request.app.ctx.db

    async with d.execute(
        """SELECT p.id, p.mode, p.parsed_at, p.text, p.metadata,
                  p.validity_score, p.validity_reason, p.human_valid,
                  u.url, u.category
           FROM parses p
           JOIN downloads dl ON p.download_id = dl.id
           JOIN urls u ON dl.url_id = u.id
           WHERE p.id = ?""",
        (article_id,),
    ) as cur:
        row = await cur.fetchone()

    if row is None:
        return sanic_json({"error": "not found"}, status=404)

    def _try_json(s):
        if not s:
            return None
        try:
            return json.loads(s)
        except (json.JSONDecodeError, TypeError):
            return s

    return sanic_json({
        "id":              row[0],
        "mode":            row[1],
        "parsed_at":       row[2],
        "text":            row[3],
        "metadata":        _try_json(row[4]),
        "validity_score":  row[5],
        "validity_reason": _try_json(row[6]),
        "human_valid":     _bool(row[7]),
        "url":             row[8],
        "category":        row[9],
    })


@app.get("/api/articles/random")
async def get_random_article(request):
    """Return a random parse for voting.
    Drawing probabilities:
      93% — unvoted, URL has no upvoted parse yet (primary interesting pool), uncertainty-weighted
       5% — already voted (attention check), uniform random
       2% — unvoted, but URL already has an upvoted parse (lower priority), uncertainty-weighted
    Falls back to a wider pool if the desired pool is empty.
    Uses COUNT+OFFSET instead of ORDER BY RANDOM() to avoid full-table sort.
    """
    import random as _random
    d = request.app.ctx.db

    r = _random.random()
    attention_check  = r < 0.05
    url_dup_check    = not attention_check and r < 0.07  # 0.05..0.07 = 2%
    # remaining 93%: primary pool (unvoted, no upvoted sibling)

    # Clause: URL has no other upvoted parse
    _no_upvoted_url = """AND NOT EXISTS (
        SELECT 1 FROM parses p2
        JOIN downloads dl2 ON p2.download_id = dl2.id
        WHERE dl2.url_id = (SELECT url_id FROM downloads WHERE id = p.download_id)
          AND p2.human_valid = 1
    )"""

    id_query = """SELECT p.id, p.validity_score
                  FROM parses p
                  WHERE p.text IS NOT NULL {where}
                  LIMIT {limit} OFFSET {offset}"""

    count_query = "SELECT COUNT(*) FROM parses p WHERE p.text IS NOT NULL {where}"

    full_query = """SELECT p.id, p.mode, p.parsed_at, p.text, p.metadata,
                           p.validity_score, p.validity_reason, p.human_valid,
                           u.url, u.category
                    FROM parses p
                    JOIN downloads dl ON p.download_id = dl.id
                    JOIN urls u ON dl.url_id = u.id
                    WHERE p.id = ?"""

    async def pick_id(where_clause, pool_size=50, uniform=False):
        async with d.execute(count_query.format(where=where_clause)) as cur:
            total = (await cur.fetchone())[0]
        if total == 0:
            return None
        offset = _random.randrange(total)
        limit = min(pool_size, total)
        async with d.execute(id_query.format(where=where_clause, limit=limit, offset=offset)) as cur:
            candidates = await cur.fetchall()
        if len(candidates) < limit:
            remaining = limit - len(candidates)
            async with d.execute(id_query.format(where=where_clause, limit=remaining, offset=0)) as cur:
                candidates += await cur.fetchall()
        if uniform:
            return _random.choice(candidates)[0]
        weights = [1.0 / (1.0 + abs(r[1])) for r in candidates]
        return _random.choices(candidates, weights=weights, k=1)[0][0]

    if attention_check:
        chosen_id = await pick_id("AND p.human_valid IS NOT NULL", pool_size=1, uniform=True)
    elif url_dup_check:
        # Unvoted parses whose URL already has an upvoted sibling
        chosen_id = await pick_id(f"AND p.human_valid IS NULL AND NOT {_no_upvoted_url[4:]}", pool_size=50)
    else:
        # Primary: unvoted, URL not yet covered
        chosen_id = await pick_id(f"AND p.human_valid IS NULL {_no_upvoted_url}", pool_size=50)

    # Fallback cascade: widen pool if preferred tier is empty
    if chosen_id is None and not attention_check:
        chosen_id = await pick_id("AND p.human_valid IS NULL", pool_size=50)
    if chosen_id is None:
        chosen_id = await pick_id("", pool_size=1, uniform=True)

    if chosen_id is None:
        return sanic_json({"error": "no articles"}, status=404)

    async with d.execute(full_query, (chosen_id,)) as cur:
        row = await cur.fetchone()

    if row is None:
        return sanic_json({"error": "no articles"}, status=404)

    def _try_json(s):
        if not s:
            return None
        try:
            return json.loads(s)
        except (json.JSONDecodeError, TypeError):
            return s

    return sanic_json({
        "id":              row[0],
        "mode":            row[1],
        "parsed_at":       row[2],
        "text":            row[3],
        "metadata":        _try_json(row[4]),
        "validity_score":  row[5],
        "validity_reason": _try_json(row[6]),
        "human_valid":     _bool(row[7]),
        "url":             row[8],
        "category":        row[9],
    })


@app.patch("/api/articles/<article_id:int>")
async def patch_article(request, article_id: int):
    """Set human_valid on a parse.  Body: {"human_valid": true|false|null}"""
    body = request.json or {}
    human_valid = body.get("human_valid")
    await score_pipeline.apply_human_valid_parse(article_id, human_valid, request.app.ctx.db)
    return sanic_json({"ok": True})


# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------

_DOWNLOADS_SORT = {
    'id':                   'dl.id',
    'downloaded_at':        'dl.downloaded_at',
    'validity_score':       'dl.validity_score',
    'validity_score_abs':   'ABS(dl.validity_score)',
    'http_status':          'dl.http_status',
    'mode':                 'dl.mode',
    'category':             'u.category',
}

@app.get("/api/downloads")
async def list_downloads(request):
    d = request.app.ctx.db
    page      = max(1, int(request.args.get("page", 1)))
    page_size = max(1, min(100, int(request.args.get("page_size", 25))))
    category  = request.args.get("category", "").strip()
    mode      = request.args.get("mode", "").strip()
    url_id_s  = request.args.get("url_id", "").strip()
    sort_by   = request.args.get("sort_by", "id").strip()
    sort_desc = request.args.get("sort_desc", "1") != "0"
    sort_col  = _DOWNLOADS_SORT.get(sort_by, 'dl.id')
    order     = f"{sort_col} {'DESC' if sort_desc else 'ASC'}"

    conditions: list[str] = []
    params: list = []
    if category:
        conditions.append("u.category = ?")
        params.append(category)
    if mode:
        conditions.append("dl.mode = ?")
        params.append(mode)
    if url_id_s:
        conditions.append("dl.url_id = ?")
        params.append(int(url_id_s))

    where  = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    offset = (page - 1) * page_size

    base = "FROM downloads dl JOIN urls u ON dl.url_id = u.id"

    async with d.execute(f"SELECT COUNT(*) {base} {where}", params) as cur:
        total = (await cur.fetchone())[0]

    async with d.execute(
        f"""SELECT dl.id, dl.url_id, dl.mode, dl.downloaded_at, dl.http_status,
                   dl.error, dl.validity_score, dl.validity_reason, dl.human_valid,
                   u.url, u.category,
                   (SELECT COUNT(*) FROM parses WHERE download_id = dl.id) AS parse_count
            {base} {where}
            ORDER BY {order} LIMIT ? OFFSET ?""",
        params + [page_size, offset],
    ) as cur:
        rows = await cur.fetchall()

    def _try_json(s):
        if not s:
            return None
        try:
            return json.loads(s)
        except (json.JSONDecodeError, TypeError):
            return s

    return sanic_json({
        "total":     total,
        "page":      page,
        "page_size": page_size,
        "downloads": [
            {
                "id":             r[0],
                "url_id":         r[1],
                "mode":           r[2],
                "downloaded_at":  r[3],
                "http_status":    r[4],
                "error":          r[5],
                "validity_score": r[6],
                "validity_reason": _try_json(r[7]),
                "human_valid":    _bool(r[8]),
                "url":            r[9],
                "category":       r[10],
                "parse_count":    r[11],
            }
            for r in rows
        ],
    })


@app.get("/api/downloads/<download_id:int>")
async def get_download(request, download_id: int):
    d = request.app.ctx.db

    async with d.execute(
        """SELECT dl.id, dl.url_id, dl.mode, dl.downloaded_at, dl.http_status,
                  dl.headers, dl.content, dl.error,
                  dl.validity_score, dl.validity_reason, dl.human_valid,
                  u.url, u.category
           FROM downloads dl
           JOIN urls u ON dl.url_id = u.id
           WHERE dl.id = ?""",
        (download_id,),
    ) as cur:
        row = await cur.fetchone()

    if row is None:
        return sanic_json({"error": "not found"}, status=404)

    def _try_json(s):
        if not s:
            return None
        try:
            return json.loads(s)
        except (json.JSONDecodeError, TypeError):
            return s

    return sanic_json({
        "id":              row[0],
        "url_id":          row[1],
        "mode":            row[2],
        "downloaded_at":   row[3],
        "http_status":     row[4],
        "headers":         _try_json(row[5]),
        "content":         row[6],
        "error":           row[7],
        "validity_score":  row[8],
        "validity_reason": _try_json(row[9]),
        "human_valid":     _bool(row[10]),
        "url":             row[11],
        "category":        row[12],
    })


@app.patch("/api/downloads/<download_id:int>")
async def patch_download(request, download_id: int):
    """Set human_valid on a download.  Body: {"human_valid": true|false|null}"""
    body = request.json or {}
    human_valid = body.get("human_valid")
    await score_pipeline.apply_human_valid_download(download_id, human_valid, request.app.ctx.db)
    return sanic_json({"ok": True})


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

async def _run_job(job: jobs.Job, coro) -> None:
    try:
        await coro
        job.status = "done"
    except Exception as exc:
        job.status = "error"
        job.error = str(exc)


def _progress_cb(job: jobs.Job):
    async def cb(done: int, total: int) -> None:
        job.progress = done
        job.total = total
    return cb


@app.post("/api/jobs/download")
async def start_download(request):
    body      = request.json or {}
    mode      = body.get("mode", "direct")
    max_score = float(body.get("max_score", 0.0))

    job = jobs.create_job("download", mode, max_score)
    asyncio.create_task(_run_job(
        job,
        fetch_pipeline.fetch_all(
            request.app.ctx.db,
            mode=mode,
            max_score=max_score,
            progress_cb=_progress_cb(job),
        ),
    ))
    return sanic_json(asdict(job))


@app.post("/api/jobs/rerank")
async def start_rerank(request):
    job = jobs.create_job("rerank", "score", 0.0)
    asyncio.create_task(_run_job(
        job,
        score_pipeline.rerank_all(
            request.app.ctx.db,
            progress_cb=_progress_cb(job),
        ),
    ))
    return sanic_json(asdict(job))


@app.post("/api/jobs/parse")
async def start_parse(request):
    body      = request.json or {}
    mode      = body.get("mode", "trafilatura")
    max_score = float(body.get("max_score", 0.0))

    job = jobs.create_job("parse", mode, max_score)
    asyncio.create_task(_run_job(
        job,
        parse_pipeline.parse_all(
            request.app.ctx.db,
            mode=mode,
            max_score=max_score,
            progress_cb=_progress_cb(job),
        ),
    ))
    return sanic_json(asdict(job))


@app.get("/api/jobs/<job_id>")
async def get_job_status(request, job_id: str):
    job = jobs.get_job(job_id)
    if job is None:
        return sanic_json({"error": "not found"}, status=404)
    return sanic_json(asdict(job))


@app.get("/api/jobs")
async def list_jobs_endpoint(request):
    return sanic_json([asdict(j) for j in jobs.all_jobs()])


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

@app.get("/api/categories")
async def list_categories(request):
    d = request.app.ctx.db
    async with d.execute(
        "SELECT DISTINCT category FROM urls ORDER BY category"
    ) as cur:
        rows = await cur.fetchall()
    return sanic_json([r[0] for r in rows])


# ---------------------------------------------------------------------------
# Keywords
# ---------------------------------------------------------------------------

@app.get("/api/keywords")
async def list_keywords(request):
    d = request.app.ctx.db
    category = request.args.get("category", "").strip()
    sql = "SELECT id, category, keyword, score FROM keywords"
    params: list = []
    if category:
        sql += " WHERE category = ?"
        params.append(category)
    sql += " ORDER BY category, keyword"
    async with d.execute(sql, params) as cur:
        rows = await cur.fetchall()
    return sanic_json([
        {"id": r[0], "category": r[1], "keyword": r[2], "score": r[3]}
        for r in rows
    ])


@app.post("/api/keywords")
async def add_keyword(request):
    body     = request.json or {}
    category = (body.get("category") or "").strip()
    keyword  = (body.get("keyword") or "").strip()
    score    = body.get("score")
    if not keyword or score is None:
        return sanic_json({"error": "keyword and score are required"}, status=400)
    try:
        score = float(score)
    except (TypeError, ValueError):
        return sanic_json({"error": "score must be a number"}, status=400)
    
    if not keyword: keyword = None

    try:
        async with request.app.ctx.db.execute(
            "INSERT INTO keywords (category, keyword, score) VALUES (?, ?, ?)",
            (category, keyword, score),
        ) as cur:
            kw_id = cur.lastrowid
        await request.app.ctx.db.commit()
    except sqlite3.IntegrityError:
        return sanic_json({"error": "keyword already exists in this category"}, status=409)
    return sanic_json({"id": kw_id, "category": category, "keyword": keyword, "score": score}, status=201)


@app.patch("/api/keywords/<kw_id:int>")
async def patch_keyword(request, kw_id: int):
    body  = request.json or {}
    score = body.get("score")
    if score is None:
        return sanic_json({"error": "score is required"}, status=400)
    try:
        score = float(score)
    except (TypeError, ValueError):
        return sanic_json({"error": "score must be a number"}, status=400)
    await request.app.ctx.db.execute(
        "UPDATE keywords SET score = ? WHERE id = ?", (score, kw_id)
    )
    await request.app.ctx.db.commit()
    return sanic_json({"ok": True})


@app.delete("/api/keywords/<kw_id:int>")
async def delete_keyword(request, kw_id: int):
    await request.app.ctx.db.execute("DELETE FROM keywords WHERE id = ?", (kw_id,))
    await request.app.ctx.db.commit()
    return sanic_json({"ok": True})


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True, single_process=True)
