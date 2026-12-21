"""Bounded load check on an isolated local Compose project. No external targets."""

import concurrent.futures as futures
import csv, io, math, json, secrets, ssl, subprocess, tempfile, time
from pathlib import Path
from collections import Counter
from threading import Barrier
import httpx

DC = [
    "docker",
    "compose",
    "-p",
    "marketing-loadcheck",
    "-f",
    "compose.yaml",
    "-f",
    "compose.edge.yaml",
]


def command(*args):
    return subprocess.check_output(DC + list(args), text=True).strip()


def stats(samples):
    ordered = sorted(ms for name, ms, status in samples)

    def pct(p):
        return round(ordered[max(0, math.ceil(p * len(ordered)) - 1)], 1)

    return dict(
        n=len(samples),
        p50_ms=pct(0.5),
        p95_ms=pct(0.95),
        p99_ms=pct(0.99),
        max_ms=pct(1),
        status=dict(Counter(x[2] for x in samples)),
    )


def run():
    if command("port", "gateway", "443") != "127.0.0.1:8443":
        raise SystemExit("Disposable local HTTPS gateway required")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d, "ca.crt")
        subprocess.run(
            DC
            + ["cp", "gateway:/data/caddy/pki/authorities/local/root.crt", str(path)],
            check=True,
        )
        ctx = ssl.create_default_context(cafile=str(path))
    users = []

    def signup():
        c = httpx.Client(
            base_url="https://127.0.0.1:8443/api/v1/",
            headers={"X-Copilot": "1"},
            timeout=60,
            verify=ctx,
            trust_env=False,
        )
        email = secrets.token_hex(12) + "@example.com"
        r = c.post(
            "auth/register",
            json=dict(
                email=email,
                password=secrets.token_urlsafe(),
                workspace="Isolated load check",
            ),
        )
        r.raise_for_status()
        users.append(c)
        return email, r.json()["workspace"] + "/"

    _, w = signup()
    owner = users[0]
    assert owner.get("https://127.0.0.1:8443/metrics").status_code == 404
    assert owner.get("me").headers.get("strict-transport-security")
    for _ in range(7):
        email, _ = signup()
        code = (
            owner.post(w + "actions/invite", json={"email": email, "role": "Analyst"})
            .raise_for_status()
            .json()["code"]
        )
        users[-1].post("workspaces", json=dict(invite=code)).raise_for_status()
    data = io.StringIO()
    writer = csv.writer(data)
    writer.writerow(
        "campaign channel product segment spend impressions clicks purchases revenue feedback".split()
    )
    for i in range(240):
        writer.writerow(
            [
                f"Group {i % 12}",
                ["Email", "Display", "Paid search"][i % 3],
                "Item",
                "General",
                10,
                1000 + i,
                50,
                3,
                90,
                "When will delivery arrive?" if i % 10 == 0 else "",
            ]
        )
    start = time.perf_counter()
    sid = (
        owner.post(
            w + "upload", files={"file": ("loadcheck.csv", data.getvalue().encode())}
        )
        .raise_for_status()
        .json()
    )
    for _ in range(300):
        src = owner.get(w + "state").raise_for_status().json()["sources"][0]
        if src["status"] == "Ready":
            break
        if src["status"] not in ["Processing", "Queued"]:
            raise RuntimeError(src["error"] or src["status"])
        time.sleep(1)
    assert src["stage"] == 19 and src["count"] == 240
    elapsed = round(time.perf_counter() - start, 2)
    print("Ingestion through publication", elapsed, "s", flush=True)
    operations = [
        ("state", None, lambda x: x["sources"][0]["_id"] == sid),
        (
            "records?limit=2000",
            None,
            lambda x: len(x) == 240 and all(r["source"] == sid for r in x),
        ),
        (
            "analytics",
            {"channel": "Email"},
            lambda x: x["metrics"]["revenue"] == 7200 and x["metrics"]["ROAS"] == 9,
        ),
        ("graph", None, lambda x: len(x) > 240),
        (
            "search",
            {"query": "delivery"},
            lambda x: bool(x) and x[0]["source"] == sid and x[0].get("feedback"),
        ),
    ]

    def hit(c, i):
        path, payload, check = operations[i % len(operations)]
        start = time.perf_counter()
        try:
            r = c.get(w + path) if payload is None else c.post(w + path, json=payload)
            stop = time.perf_counter()
            status = str(r.status_code)
            if r.is_success and not check(r.json()):
                status = "content mismatch"
        except Exception as e:
            status = type(e).__name__
            stop = time.perf_counter()
        return path.split("?")[0], (stop - start) * 1000, status

    for i in range(len(operations)):
        x = hit(owner, i)
        if x[2] != "200":
            raise RuntimeError(x)
    results = dict(rows=240, ingestion_seconds=elapsed, stages=[])
    for concurrency in [1, 4, 8]:
        sync = Barrier(concurrency)

        def journey(user):
            sync.wait(timeout=20)
            return [hit(users[user], user + j) for j in range(15)]

        with futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            start = time.perf_counter()
            requests = sum(pool.map(journey, range(concurrency)), [])
            duration = time.perf_counter() - start
        stage = dict(
            users=concurrency,
            seconds=round(duration, 2),
            rps=round(len(requests) / duration, 2),
            **stats(requests),
        )
        stage["routes"] = {
            key: stats([x for x in requests if x[0] == key])
            for key in sorted(set(x[0] for x in requests))
        }
        results["stages"].append(stage)
        print(json.dumps({k: v for k, v in stage.items() if k != "routes"}), flush=True)
        Path("load-results.json").write_text(json.dumps(results, indent=2))
    for c in users:
        c.close()
    if any(set(t["status"]) != {"200"} for t in results["stages"]):
        raise SystemExit("Non-successful checks")


if __name__ == "__main__":
    run()
