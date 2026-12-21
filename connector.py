import time, os, sys, httpx, json, getpass


def local(path, body=None, timeout=90):
    r = httpx.request(
        "GET" if body is None else "POST",
        "http://127.0.0.1:11434/api/" + path,
        json=body,
        timeout=timeout,
        trust_env=False,
    )
    if r.is_error:
        raise ValueError(
            "Out of memory"
            if "memory" in r.text.lower()
            else "Model unavailable or unsupported"
        )
    return r.json()


def status(model):
    try:
        info = local("show", {"model": model}, timeout=3)
        context = next(
            (
                v
                for k, v in info.get("model_info", {}).items()
                if k.endswith("context_length")
            ),
            None,
        )
        return {
            "model": model,
            "context": context,
            "status": "Online"
            if "completion" in info.get("capabilities", [])
            else "Unsupported model",
        }
    except httpx.HTTPError:
        return {"model": model, "status": "Offline"}
    except Exception as e:
        return {"model": model, "status": str(e)[:120]}


def generate(model, prompt, choices):
    a = local(
        "generate",
        {
            "model": model,
            "prompt": prompt,
            "format": {
                "type": "object",
                "properties": {
                    "choice": {
                        "type": "integer",
                        "enum": list(range(choices)),
                    }
                },
                "required": ["choice"],
            }
            if choices
            else {
                "type": "object",
                "properties": {
                    "a": {"type": "string"},
                    "b": {"type": "string"},
                },
                "required": ["a", "b"],
            },
            "stream": False,
            "options": {"temperature": 0, "num_predict": 220},
        },
    )
    result = json.loads(a["response"])
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return {
        "result": result,
        "tokens": a.get("eval_count"),
        "prompt_tokens": a.get("prompt_eval_count"),
        "latency": a["total_duration"] / 1e6,
    }


def main(url, model, code):
    u = httpx.URL(url)
    if u.scheme != "https" and not (
        u.scheme == "http" and u.host in ["127.0.0.1", "localhost"]
    ):
        raise ValueError("HTTPS required")
    with httpx.Client(
        base_url=url.rstrip("/") + "/api/v1/bridge/", timeout=15
    ) as client:
        r = client.post("pair", json={"code": code})
        r.raise_for_status()
        client.headers["Authorization"] = "Bearer " + r.json()["token"]
        while True:
            try:
                health = status(model)
                r = client.post("poll", json=health)
                if r.status_code == 401:
                    return
                r.raise_for_status()
                job = r.json()
                if job:
                    try:
                        body = generate(model, job["prompt"], job.get("choices"))
                    except Exception as e:
                        body = {"error": str(e)[:120]}
                    client.post("result/" + job["id"], json=body).raise_for_status()
            except httpx.HTTPError:
                print("Connection unavailable. Retrying…")
            time.sleep(2)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], getpass.getpass("Pairing code: "))
