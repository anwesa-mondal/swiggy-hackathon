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


def run(url,port,browser_check=False):
    # Never run the preview identity overrides against the configured Supabase project.
    os.environ.update(DATABASE_URL=url,SUPABASE_URL="http://127.0.0.1:1",SUPABASE_PUBLISHABLE_KEY="local-preview")
    from fastapi import FastAPI
    from app.api.v1.router import api_router
    from app.dependencies import get_access_token,get_current_user,get_user_db
    from app.services.campus_db import connection
    from scripts import seed_showcase
    from app.services.transaction_database import TransactionDatabase
    from scripts.campus_worker import tick
    from threading import Event,Thread
    from app.config import settings
    settings.DATABASE_URL=url
    settings.ADMIN_USER_IDS=""
    app=FastAPI(title="Disposable campus preview")
    app.include_router(api_router,prefix="/api/v1")
    identities={}
    with connection() as db:
        db.execute("""create role anon; create role authenticated; create schema auth;
            create table auth.users(id uuid primary key,email text,email_confirmed_at timestamptz);
            create function auth.uid() returns uuid language sql as 'select null::uuid';
            create function auth.jwt() returns jsonb language sql as 'select null::jsonb';
            create publication supabase_realtime""")
        for path in sorted((Path(__file__).resolve().parents[1]/"supabase/migrations").glob("*.sql")):
            db.execute(path.read_text(encoding="utf-8"))
        for name in ("Student","Friend","Restaurant","Guest student"):
            uid=uuid4()
            email=f"{uid}@showcase.example"
            db.execute("insert into auth.users values (%s,%s,now())",(uid,email))
            identities[secrets.token_urlsafe(32)]=(name,SimpleNamespace(id=uid,email=email,email_confirmed_at=True,app_metadata={},user_metadata={}))
        seed_showcase.seed(db,"showcase.example",*[u.id for _,u in list(identities.values())[:3]])
        seed_showcase.preflight(db)
    def current(token=Depends(get_access_token)):
        if token not in identities:
            raise HTTPException(401,"Preview identity expired")
        return identities[token][1]
    def local_db():
        with connection() as db:
            yield TransactionDatabase(db)
    app.dependency_overrides[get_current_user]=current
    app.dependency_overrides[get_user_db]=local_db

    @app.get("/api/v1/preview")
    def preview():
        return [{"label":label,"token":token} for token,(label,_) in identities.items()]

    restart=Event()

    @app.post("/api/v1/preview/reset")
    def reset(user=Depends(current)):
        restart.set()
        server.should_exit=True
        return {"resetting":True}

    stop=Event()
    def worker():
        while not stop.wait(settings.CAMPUS_POLL_SECONDS):
            tick()
    thread=Thread(target=worker,daemon=True)
    thread.start()
    try:
        config=uvicorn.Config(app,host="127.0.0.1",port=port)
        server=uvicorn.Server(config)
        if browser_check:
            import subprocess,time,shutil
            frontend=Path(__file__).resolve().parents[2]/"frontend"
            http=Thread(target=server.run)
            http.start()
            try:
                for _ in range(150):
                    if server.started: break
                    time.sleep(.1)
                subprocess.run([shutil.which("node"),"node_modules/@playwright/test/cli.js","test","--workers=1"],
                    cwd=frontend,env={**os.environ,"PW_API_ORIGIN":f"http://127.0.0.1:{port}"},check=True)
            finally:
                server.should_exit=True
                http.join()
        else:
            server.run()
    finally:
        stop.set()
        thread.join()
    return restart.is_set()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin",type=Path,required=True)
    p.add_argument("--port",type=int,default=8000)
    p.add_argument("--check-browser",action="store_true")
    args=p.parse_args()
    while True:
        with local_cluster(args.pg_bin) as url:
            if not run(url,args.port,args.check_browser):
                break
        # A reset reuses this interpreter. Pick up seed and fixture edits before reseeding.
        from importlib import reload
        from scripts import seed_showcase
        reload(seed_showcase)
