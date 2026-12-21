"""Opt-in check on an explicitly designated test workspace. Replaces the existing pairing."""

import os, getpass, sys, time, httpx, threading
from connector import main

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8100"
client = httpx.Client(
    base_url=url + "/api/v1/", headers={"X-Copilot": "1"}, timeout=130
)
w = os.environ["CHECK_WORKSPACE"]
client.post(
    "auth/login", json=dict(email=os.environ["CHECK_EMAIL"], password=getpass.getpass())
).raise_for_status()


def post(path, p={}):
    r = client.post(w + "/" + path, json=p)
    if r.is_error:
        print(r.text)
    return r.raise_for_status()


code = post("actions/pair").json()["code"]
t = threading.Thread(target=main, args=(url, "llama3.2:1b", code), daemon=True)
try:
    t.start()
    for _ in range(12):
        time.sleep(1)
        m = client.get(w + "/state").json()["model"]
        if m["status"] == "Online":
            break
    print(m, flush=True)
    assert m["status"] == "Online"
    answer = post(
        "chat", dict(question="Why did email generate clicks but few purchases?")
    ).text
    print(answer, flush=True)
    assert "Model-selected" in answer
    post(
        "actions/generate",
        dict(
            product=os.environ["CHECK_PRODUCT"],
            type="Email subject",
            objective="Explore bags",
        ),
    )
    print("Draft count", len(client.get(w + "/state").json()["drafts"]))
finally:
    post("actions/revoke")
    t.join(4)
