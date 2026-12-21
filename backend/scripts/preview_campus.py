"""Launch the loopback-only presentation API against a newly created disposable database."""
import argparse
from pathlib import Path
import os
import secrets
from types import SimpleNamespace
from uuid import uuid4

from fastapi import Depends,HTTPException
import uvicorn
from scripts.demo_campus import local_cluster


def run(url,port):
    # Never run the preview identity overrides against the configured Supabase project.
    os.environ.update(DATABASE_URL=url,SUPABASE_URL="http://127.0.0.1:1",SUPABASE_PUBLISHABLE_KEY="local-preview")
    from app.main import app
    from app.dependencies import get_access_token,get_current_user,get_user_db
    from app.services.campus_db import connection
    from scripts.seed_showcase import seed,preflight
    from scripts.preview_database import PreviewDatabase
    from scripts.campus_worker import tick
    from threading import Event,Thread
    from app.config import settings
    identities={}
    with connection() as db:
        db.execute("""create role anon; create role authenticated; create schema auth;
            create table auth.users(id uuid primary key,email text,email_confirmed_at timestamptz);
            create function auth.uid() returns uuid language sql as 'select null::uuid';
            create function auth.jwt() returns jsonb language sql as 'select null::jsonb';
            create publication supabase_realtime""")
        for path in sorted((Path(__file__).resolve().parents[1]/"supabase/migrations").glob("*.sql")):
            db.execute(path.read_text(encoding="utf-8"))
        for name in ("Student","Friend","Restaurant"):
            uid=uuid4()
            email=f"{uid}@showcase.example"
            db.execute("insert into auth.users values (%s,%s,now())",(uid,email))
            identities[secrets.token_urlsafe(32)]=(name,SimpleNamespace(id=uid,email=email,email_confirmed_at=True,app_metadata={},user_metadata={}))
        seed(db,"showcase.example",*[u.id for _,u in identities.values()])
        preflight(db)
    def current(token=Depends(get_access_token)):
        if token not in identities:
            raise HTTPException(401,"Preview identity expired")
        return identities[token][1]
    def local_db():
        with connection() as db:
            yield PreviewDatabase(db)
    app.dependency_overrides[get_current_user]=current
    app.dependency_overrides[get_user_db]=local_db

    @app.get("/api/v1/preview")
    def preview():
        return [{"label":label,"token":token} for token,(label,_) in identities.items()]

    stop=Event()
    def worker():
        while not stop.wait(settings.CAMPUS_POLL_SECONDS):
            tick()
    thread=Thread(target=worker,daemon=True)
    thread.start()
    try:
        uvicorn.run(app,host="127.0.0.1",port=port)
    finally:
        stop.set()
        thread.join()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin",type=Path,required=True)
    p.add_argument("--port",type=int,default=8000)
    args=p.parse_args()
    with local_cluster(args.pg_bin) as url:
        run(url,args.port)
