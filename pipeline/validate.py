from __future__ import annotations

from typing import Awaitable, Callable

import aiosqlite

_BLOCK_PATTERNS = [
    "<h1>403 Forbidden</h1>",
    "<h1>Forbidden</h1>",
    "<hr><center>nginx</center>",
    "Access to resource was blocked",
    "The script encountered an error and will be aborted.",
    '<script src="/__qrator/qauth.js" charset="utf-8"></script>',
    "<p>Для разблокировки предоставьте информацию с этой страницы в службу поддержки сайта</p>",
    "<h1>403</h1>",
    "<title>Страница не найдена</title>",
    "You don't have permission to access",
    "Client does not have access rights to the content",
    "<p>If you are not a bot, please copy the report and send it to our support team.</p>",
    "Страница, на которую Вы пытаетесь перейти не найдена.",
    "<title>Document</title>",
    'href="https://yandex.ru/support/smart-captcha/problems.html',
    "<h1>Центр вакцинопрофилактики «ДИАВАКС» прекратил свою работу</h1>",
    "You need to enable JavaScript to run this app.",
]


def _check_html(content: str, status: int) -> bool:
    if len(content) < 10:
        return False
    if status >= 400:
        return False
    for pattern in _BLOCK_PATTERNS:
        if pattern in content:
            return False
    return True


def _check_parsed(content: str) -> bool:
    return content not in ("", "null")


async def validate_all(
    html_db: aiosqlite.Connection,
    parse_db: aiosqlite.Connection,
    progress_cb: Callable[[int, int], Awaitable[None]] | None = None,
) -> None:
    async with html_db.execute(
        "SELECT id, content, status FROM html WHERE is_valid IS NULL"
    ) as cur:
        html_rows = [{"id": row[0], "content": row[1], "status": row[2]} async for row in cur]

    async with parse_db.execute(
        "SELECT id, content FROM parsed WHERE is_valid IS NULL"
    ) as cur:
        parse_rows = [{"id": row[0], "content": row[1]} async for row in cur]

    total = len(html_rows) + len(parse_rows)
    done = 0

    for row in html_rows:
        verdict = _check_html(row["content"], row["status"])
        await html_db.execute(
            "UPDATE html SET is_valid = ? WHERE id = ?", (verdict, row["id"])
        )
        done += 1
        if progress_cb:
            await progress_cb(done, total)
    await html_db.commit()

    for row in parse_rows:
        verdict = _check_parsed(row["content"])
        await parse_db.execute(
            "UPDATE parsed SET is_valid = ? WHERE id = ?", (verdict, row["id"])
        )
        done += 1
        if progress_cb:
            await progress_cb(done, total)
    await parse_db.commit()
