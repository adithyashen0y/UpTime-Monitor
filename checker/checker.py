import os
import sqlite3
import time
import requests

DB_PATH = os.environ.get("DB_PATH", "uptime.db")
CHECK_INTERVAL = int(os.environ.get("CHECK_INTERVAL", "60"))
# The site answered but blocked us (login, bot protection, rate limit), so it is reachable
REACHABLE_CODES = {401, 403, 429}


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sites (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url  TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS checks (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id          INTEGER NOT NULL,
                status           TEXT NOT NULL,
                status_code      INTEGER,
                response_time_ms INTEGER,
                checked_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_checks_site_id
            ON checks (site_id, id)
        """)


def check_site(url):
    try:
        start = time.time()
        r = requests.get(url, timeout=10)
        ms = int((time.time() - start) * 1000)
        status = "UP" if r.status_code < 400 or r.status_code in REACHABLE_CODES else "DOWN"
        return status, r.status_code, ms
    except requests.RequestException:
        return "DOWN", None, None


def get_last_status(conn, site_id):
    row = conn.execute(
        "SELECT status FROM checks WHERE site_id = ? ORDER BY id DESC LIMIT 1",
        (site_id,),
    ).fetchone()
    return row["status"] if row else None


def send_alert(message):
    print(f"*** ALERT: {message} ***")


def run_checks():
    with get_db() as conn:
        sites = conn.execute("SELECT * FROM sites").fetchall()
        for site in sites:
            previous = get_last_status(conn, site["id"])
            status, code, ms = check_site(site["url"])

            conn.execute(
                "INSERT INTO checks (site_id, status, status_code, response_time_ms) "
                "VALUES (?, ?, ?, ?)",
                (site["id"], status, code, ms),
            )
            conn.commit()  # save now and release the write lock before the next slow check
            print(f"{site['name']}: {status} ({code}, {ms} ms)")

            if previous == "UP" and status == "DOWN":
                send_alert(f"{site['name']} is DOWN ({site['url']})")
            elif previous == "DOWN" and status == "UP":
                send_alert(f"{site['name']} is back UP ({site['url']})")


if __name__ == "__main__":
    init_db()
    while True:
        run_checks()
        time.sleep(CHECK_INTERVAL)