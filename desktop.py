"""Windows desktop bootstrap. Only the standard library is available initially."""

import os, sys, subprocess as sp, shutil, hashlib, json, time, threading, webbrowser
from urllib.request import build_opener, ProxyHandler
from pathlib import Path

origin = "http://127.0.0.1:8100"
model = "llama3.2:1b"
base = "http://127.0.0.1:11434/api/"
opener = build_opener(ProxyHandler({}))


def get(url):
    try:
        with opener.open(url, timeout=2) as r:
            return json.load(r)
    except (OSError, ValueError):
        return {}


def tool(exe, package):
    if not shutil.which(exe):
        print("Installing", package, flush=True)
        sp.run(
            ["winget", "install", "--id", package, "--exact", "--source", "winget"],
            check=True,
        )
    if not shutil.which(exe):
        raise RuntimeError("Reopen the launcher after installing " + package)
    return shutil.which(exe)


def prepare(key, inputs, required, command):
    marker = Path(".venv", key + ".hash")
    h = hashlib.sha256()
    for path in sorted(inputs):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    if (
        not Path(required).exists()
        or not marker.exists()
        or marker.read_text() != h.hexdigest()
    ):
        sp.run(command, check=True)
        marker.write_text(h.hexdigest())


def main():
    os.chdir(Path(__file__).resolve().parent)
    os.environ["OLLAMA_HOST"] = "127.0.0.1:11434"
    os.environ["COPILOT_LOCAL_MODEL"] = model
    browse = "--no-browser" not in sys.argv
    print("[1/4] Starting Ollama", flush=True)
    ollama = tool("ollama.exe", "Ollama.Ollama")
    if not get(base + "version").get("version"):
        sp.Popen(
            [ollama, "serve"],
            creationflags=sp.CREATE_NO_WINDOW,
            stdin=sp.DEVNULL,
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
        )
        for _ in range(40):
            if get(base + "version").get("version"):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Ollama did not start on port 11434")
    if not any(m["name"] == model for m in get(base + "tags").get("models", [])):
        print("Downloading local model (about 1.3 GB)", flush=True)
        sp.run([ollama, "pull", model], check=True)
    if get(origin + "/api/v1/desktop/status").get("model") == model:
        print("Already running at", origin)
        if browse:
            webbrowser.open(origin)
        return
    print("[2/4] Setting up Python and private configuration", flush=True)
    prepare(
        "python",
        [Path("requirements.lock")],
        ".venv/Lib/site-packages/uvicorn",
        ["uv", "pip", "install", "--python", sys.executable, "-r", "requirements.lock"],
    )
    if not Path(".env").exists():
        sp.run([sys.executable, "configure.py"], check=True)
    print("[3/4] Building the web app", flush=True)
    npm = tool("npm.cmd", "OpenJS.NodeJS.LTS")
    manifests = [Path("package.json"), Path("package-lock.json")]
    prepare("node", manifests, "node_modules/.bin/vite.cmd", [npm, "ci", "--no-audit"])
    inputs = (
        manifests
        + [Path("index.html"), Path("tsconfig.json")]
        + [
            p
            for p in Path(".").iterdir()
            if p.suffix in (".tsx", ".ts", ".css", ".webp")
        ]
    )
    prepare("frontend", inputs, "dist/index.html", [npm, "run", "build"])
    import uvicorn

    server = uvicorn.Server(
        uvicorn.Config("app:app", host="127.0.0.1", port=8100, access_log=False)
    )

    def open_when_ready():
        while not server.started:
            time.sleep(0.2)
        webbrowser.open(origin)

    if browse:
        threading.Thread(target=open_when_ready, daemon=True).start()
    print("[4/4] Keep this window open. Ctrl+C stops Marketing Copilot.", flush=True)
    server.run()


if __name__ == "__main__":
    main()
