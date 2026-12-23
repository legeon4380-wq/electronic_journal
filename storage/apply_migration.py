import os
from pathlib import Path

import psycopg2


def main():
    dsn = os.getenv("EJ_DSN")
    if dsn:
        conn = psycopg2.connect(dsn)
    else:
        password = os.getenv("EJ_PASSWORD")
        if not password:
            raise SystemExit("??????? EJ_DSN ??? EJ_PASSWORD")
        conn = psycopg2.connect(
            host=os.getenv("EJ_HOST", "localhost"),
            port=int(os.getenv("EJ_PORT", "5432")),
            dbname=os.getenv("EJ_DB", "jornal"),
            user=os.getenv("EJ_USER", "postgres"),
            password=password,
        )
    base = Path(__file__).parent
    migrations = sorted(base.glob("migration_*.sql"))
    if not migrations:
        print("SQL-????? ???????? ?? ???????")
        return
    with conn:
        with conn.cursor() as cur:
            for path in migrations:
                raw = path.read_text(encoding="utf-8-sig").strip()
                if not raw:
                    print(f"????????? ?????? {path.name}")
                    continue
                print(f"???????? {path.name}")
                cur.execute(raw)
    conn.close()
    print("???????? ?????????")


if __name__ == "__main__":
    main()
