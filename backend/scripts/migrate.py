from pathlib import Path
from urllib.parse import quote, unquote, urlparse
import os
import sys

from dotenv import load_dotenv
import psycopg

ROOT_DIR = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = ROOT_DIR / "supabase" / "migrations"


def normalize_database_url(raw_url: str) -> str:
    """URL-encode credentials if the password contains unescaped special characters like '@'."""
    if "://" not in raw_url:
        return raw_url

    scheme, rest = raw_url.split("://", 1)
    if "@" not in rest:
        return raw_url

    # Split on the LAST '@' so any '@' inside the password stays part of credentials.
    creds, host_and_path = rest.rsplit("@", 1)
    if ":" in creds:
        user, password = creds.split(":", 1)
        encoded_creds = f"{quote(unquote(user), safe='')}:{quote(unquote(password), safe='')}"
    else:
        encoded_creds = quote(unquote(creds), safe="")

    # Verify host parses cleanly
    normalized = f"{scheme}://{encoded_creds}@{host_and_path}"
    urlparse(normalized)
    return normalized


def main() -> None:
    load_dotenv(ROOT_DIR / ".env")
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url or "YOUR_DB_PASSWORD" in database_url:
        print("Error: Set DATABASE_URL in backend/.env before running migrations.")
        sys.exit(1)

    database_url = normalize_database_url(database_url)

    sql_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not sql_files:
        print("No migration files found.")
        return

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                create table if not exists public._migrations (
                    filename text primary key,
                    applied_at timestamptz not null default now()
                );
                """
            )
            cur.execute("select filename from public._migrations;")
            applied = {row[0] for row in cur.fetchall()}

        for path in sql_files:
            if path.name in applied:
                print(f"Skipping already applied: {path.name}")
                continue

            print(f"Applying {path.name}...")
            sql = path.read_text(encoding="utf-8")
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(sql)
                    cur.execute(
                        "insert into public._migrations (filename) values (%s);",
                        (path.name,),
                    )
            print(f"Applied {path.name}")

        admin_ids = [
            uid.strip()
            for uid in os.getenv("ADMIN_USER_IDS", "").split(",")
            if uid.strip()
        ]
        if admin_ids:
            with conn.transaction():
                with conn.cursor() as cur:
                    for uid in admin_ids:
                        cur.execute(
                            "insert into public.admin_users (user_id) values (%s) on conflict (user_id) do nothing;",
                            (uid,),
                        )
            print(f"Synced {len(admin_ids)} admin user(s) to public.admin_users.")

    print("All migrations complete.")


if __name__ == "__main__":
    main()
