import collections
import time

import requests
import json
import database
from lists import pre, during, post
import urllib.parse

ALL = pre.LIST + during.LIST + post.LIST

session = requests.Session()

conn = database.connect_html()


def ensure_not_existing(url: str):
    if conn.execute("SELECT * FROM html WHERE url = ?", (url,)).fetchone() is None:
        return True
    return False


errors_by_domain = collections.Counter()


def fetch_plain(url: str):
    parsed = urllib.parse.urlparse(url)
    if errors_by_domain[parsed.netloc] > 10:
        print("SKIP by domain", url)
        return
    if not ensure_not_existing(url):
        print("SKIP by existing", url)
        return

    try:
        now = int(round(time.time()))
        print("GET ", url)
        r = session.get(url, timeout=1)

        conn.execute(
            "INSERT INTO html (url, unix_time, mode, status, headers, content) VALUES (?, ?, ?, ?, ?, ?)",
            (url, now, "plain", r.status_code, json.dumps(dict(r.headers)), r.text),
        )
        conn.commit()
    except Exception as e:
        print("ERROR", url, e)
        conn.execute(
            "INSERT INTO errors (url, unix_time, error_text) VALUES (?, ?, ?)",
            (url, int(round(time.time())), str(e)),
        )
        conn.commit()

        errors_by_domain.update([parsed.netloc])
        print("Top errors:", *errors_by_domain.most_common(10), sep="\n")


for url in ALL:
    fetch_plain(url)
