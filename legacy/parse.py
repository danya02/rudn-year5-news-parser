import json

import trafilatura
import database

conn_html = database.connect_html()
conn_parse = database.connect_parse()


def ensure_not_parsed(url: str):
    if (
        conn_parse.execute("SELECT * FROM parsed WHERE src_url = ?", (url,)).fetchone()
        is None
    ):
        return True
    return False


for html in conn_html.execute("SELECT * FROM html"):
    if not ensure_not_parsed(html["url"]):
        continue

    if html["is_valid"] == False:
        continue

    print(html["url"])
    extracted = trafilatura.extract(
        html["content"], output_format="json", with_metadata=True
    )

    conn_parse.execute(
        "INSERT INTO parsed (unix_time, src_url, mode, content) VALUES (?, ?, ?, ?)",
        (html["unix_time"], html["url"], "trafilatura", json.dumps(extracted)),
    )
    conn_parse.commit()
