import asyncio
import httpx
import time
import math
import threading
from collections import Counter
from sqlalchemy import text
from auth.database import SessionLocal

URL="http://127.0.0.1:8000/r/batman"
USERS=500
REQUESTS_PER_USER=50

results=[]
latencies=[]
success_latencies=[]
samples=[]
stop=threading.Event()

def monitor_db():
    with SessionLocal() as db:
        while not stop.is_set():
            row=db.execute(text("""
                SELECT COUNT(*) AS connections,
                COUNT(*) FILTER (
                    WHERE state='active'
                ) AS active,
                COUNT(*) FILTER (
                    WHERE wait_event_type='Lock'
                ) AS lock_waits
                FROM pg_stat_activity
                WHERE datname=current_database()
                AND backend_type='client backend'
                AND pid<>pg_backend_pid()
            """)).one()

            samples.append(tuple(row))
            db.rollback()
            stop.wait(0.2)

async def user(i):
    ip=f"127.0.0.{2+i%200}"

    transport=httpx.AsyncHTTPTransport(
        local_address=ip
    )

    async with httpx.AsyncClient(
    transport=transport,
    follow_redirects=False,
    timeout=15,
    headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    }
) as client:
        for _ in range(REQUESTS_PER_USER):
            start=time.perf_counter()

            try:
                r=await client.get(URL)
                status=r.status_code
            except httpx.RequestError as e:
                status=type(e).__name__

            latency=(time.perf_counter()-start)*1000
            results.append(status)
            latencies.append(latency)

            if status==302:
                success_latencies.append(latency)

def percentile(values,p):
    if not values:
        return None
    ordered=sorted(values)
    index=math.ceil(len(ordered)*p/100)-1
    return round(ordered[index],2)

async def main():
    monitor=threading.Thread(
        target=monitor_db,
        daemon=True
    )
    monitor.start()

    start=time.perf_counter()

    await asyncio.gather(
        *(user(i) for i in range(USERS))
    )

    elapsed=time.perf_counter()-start
    stop.set()
    monitor.join()

    print("\n--- LOAD TEST REPORT ---")
    print("Concurrent clients:",USERS)
    print("Total requests:",len(results))
    print("Duration:",round(elapsed,2),"seconds")
    print("Requests/sec:",round(len(results)/elapsed,2))
    print("Successful redirects/sec:",
          round(results.count(302)/elapsed,2))
    print("Status codes:",dict(Counter(results)))
    print("p50 latency:",percentile(latencies,50),"ms")
    print("p95 latency:",percentile(latencies,95),"ms")
    print("302 p95 latency:",
          percentile(success_latencies,95),"ms")

    if samples:
        print("Peak DB connections:",
              max(s[0] for s in samples))
        print("Peak active DB connections:",
              max(s[1] for s in samples))
        print("Peak lock waits:",
              max(s[2] for s in samples))

def snapshot():
    import redis
    from auth.tenant_context import set_public_redirect_context

    with SessionLocal() as db:
        set_public_redirect_context(db)

        rows=db.execute(text("""
            SELECT relname,n_live_tup,n_dead_tup,n_tup_ins
            FROM pg_stat_user_tables
            WHERE relname IN (
                'short_links',
                'link_clicks',
                'link_shares'
            )
        """))

        for row in rows:
            print(dict(row._mapping))

        clicks=db.execute(text("""
            SELECT COUNT(*)
            FROM link_clicks c
            JOIN short_links l ON l.link_id=c.link_id
            WHERE l.slug='batman'
        """)).scalar()

        print("Batman clicks:",clicks)

    r=redis.Redis(host="localhost",port=6379)
    memory=r.info("memory")
    stats=r.info("stats")

    print("Redis memory:",memory["used_memory_human"])
    print("Redis peak memory:",memory["used_memory_peak_human"])
    print("Redis commands:",stats["total_commands_processed"])
    print("Redis errors:",stats["total_error_replies"])
    print("Redis evictions:",stats["evicted_keys"])

print("\n--- BEFORE LOAD TEST ---")
snapshot()

asyncio.run(main())

time.sleep(2)

print("\n--- AFTER LOAD TEST ---")
snapshot()