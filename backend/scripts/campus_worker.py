"""Run with python -m scripts.campus_worker alongside the API."""

from time import sleep

from app.config import settings
from app.services.auction import advance_pool
from app.services.campus_db import connection


def tick():
    with connection() as db:
        rows = db.execute(
            """select distinct b.pool,c.* from campus.bids b join campus.pools p on p.id=b.pool
            join campus.colleges c on c.id=p.college where (b.status='open' and b.deadline<=now())
            or (b.status in ('payment','replacement') and b.pay_until<=now()) order by b.pool"""
        ).fetchall()
    for row in rows:
        with connection() as db:
            advance_pool(db, row["pool"], row)


if __name__ == "__main__":
    while True:
        tick()
        sleep(settings.CAMPUS_POLL_SECONDS)
