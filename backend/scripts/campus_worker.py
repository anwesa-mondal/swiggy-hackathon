"""Run with python -m scripts.campus_worker alongside the API."""

import logging
from time import sleep
from app.services.timed_groups import advance_group

from app.config import settings
from app.services.auction import advance_pool
from app.services.campus_db import connection


def tick():
    with connection() as db:
        due = db.execute("""select g.id from public.group_orders g join campus.shared s on s.id=g.id
            where (g.status='open' and g.deadline<=now()) or
            (g.status='locked' and s.pay_until<=now()) order by g.id""").fetchall()
        rows = db.execute(
            """select distinct b.pool,c.* from campus.bids b join campus.pools p on p.id=b.pool
            join campus.colleges c on c.id=p.college where (b.status='open' and b.deadline<=now())
            or (b.status in ('payment','replacement') and b.pay_until<=now()) order by b.pool"""
        ).fetchall()
    for group in due:
        try:
            with connection() as db:
                advance_group(db,group["id"])
        except Exception:
            logging.exception("Could not advance cart %s", group["id"])
    for row in rows:
        with connection() as db:
            advance_pool(db, row["pool"], row)


if __name__ == "__main__":
    while True:
        tick()
        sleep(settings.CAMPUS_POLL_SECONDS)
