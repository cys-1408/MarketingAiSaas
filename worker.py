import payments
import redis
from app import *

from lifecycle import maintain

queue = redis.Redis.from_url(
    os.environ["REDIS_URL"], socket_timeout=30, socket_connect_timeout=5
)
from providers import sync

next_check = 0
while True:
    try:
        queue.set("copilot:worker:heartbeat", str(time.time()), ex=180)
        item = queue.blpop(["merchant-events", "ingest"], timeout=5)
        if item:
            handler = payments.process_event if item[0] == b"merchant-events" else run
            handler(*json.loads(item[1]))
    except redis.RedisError:
        logging.warning("Redis unavailable. Retrying after database recovery scan.")
        time.sleep(5)
    except Exception:
        logging.exception("Ingestion attempt failed")
    with Session() as db:
        for s in db.scalars(
            select(Source).where(
                Source.status == "Queued", Source.at < time.time() - 60
            )
        ):
            run(s.w, s.id)

    if time.time() >= next_check:
        next_check = time.time() + 60
        try:
            payments.recover_events()
            growth_api.run_due()
        except Exception:
            logging.warning("Merchant recovery will retry on next sweep")
        with Session() as db:
            for w in db.scalars(select(Workspace.id)).all():
                try:
                    maintain(db, w, time.time())
                except Exception:
                    db.rollback()
                    logging.exception("Retention sweep failed")
            for a in db.scalars(select(Integration)):
                if (a.data.get("next") or float("inf")) > time.time():
                    continue
                u = db.get(User, a.data["owner"])
                try:
                    role(db, a.w, u, roles[:2])
                    sync(db, a, u, BackgroundTasks(), upload, audit)
                except HTTPException:
                    db.rollback()
                except Exception:
                    db.rollback()
                    logging.exception("Scheduled import failed")
