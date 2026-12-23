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
            raise SystemExit("Задайте EJ_DSN или EJ_PASSWORD")
        conn = psycopg2.connect(
            host=os.getenv("EJ_HOST", "localhost"),
            port=int(os.getenv("EJ_PORT", "5432")),
            dbname=os.getenv("EJ_DB", "jornal"),
            user=os.getenv("EJ_USER", "postgres"),
            password=password,
        )
    sql = (Path(__file__).parent / "migration_v2.sql").read_text(encoding="utf-8")
    with conn:
        with conn.cursor() as cur:
            cur.execute(sql)
    conn.close()
    print("Миграция применена")


if __name__ == "__main__":
    main()