"""Loopback-only TLS integration test. Use exclusively with the disposable Compose project."""

import os, ssl, tempfile, threading, secrets, datetime, time, json, ipaddress, httpx
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from connector import main
from uuid import uuid4
import subprocess


class Proxy(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        n = int(self.headers.get("Content-Length", 0))
        with httpx.Client(timeout=145, trust_env=False) as c:
            headers = {
                k: self.headers[k]
                for k in ["Cookie", "Authorization", "Content-Type", "X-Copilot"]
                if k in self.headers
            }
            r = c.request(
                self.command,
                "http://127.0.0.1:8200" + self.path,
                headers=headers,
                content=self.rfile.read(n),
            )
            self.send_response(r.status_code)
            for k in ["Content-Type", "Set-Cookie"]:
                if k in r.headers:
                    self.send_header(k, r.headers[k])
            self.end_headers()
            self.wfile.write(r.content)

    do_POST = do_GET


def local_certificate(root):
    cert, keyfile = root / "cert.pem", root / "test.key"
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.datetime.now(datetime.UTC)
    crt = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=1))
        .not_valid_after(now + datetime.timedelta(minutes=30))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    cert.write_bytes(crt.public_bytes(serialization.Encoding.PEM))
    keyfile.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, keyfile)
    return ctx, cert


def run(root):
    ctx, cert = local_certificate(root)
    os.environ["SSL_CERT_FILE"] = str(cert)
    with ThreadingHTTPServer(("127.0.0.1", 0), Proxy) as gateway:
        gateway.socket = ctx.wrap_socket(gateway.socket, server_side=True)
        threading.Thread(target=gateway.serve_forever, daemon=True).start()
        url = f"https://127.0.0.1:{gateway.server_port}"
        with httpx.Client(
            base_url=url + "/api/v1/", headers={"X-Copilot": "1"}, timeout=145
        ) as c:
            w = (
                c.post(
                    "auth/register",
                    json=dict(
                        email=uuid4().hex + "@example.com",
                        password=secrets.token_hex(22),
                        workspace="TLS verification",
                    ),
                )
                .raise_for_status()
                .json()["workspace"]
                + "/"
            )
            rows = [
                dict(
                    campaign="Check",
                    channel="Email",
                    clicks=19,
                    purchases=1,
                    feedback="When is delivery?",
                ),
                dict(product="Item", document="Item has two pockets."),
                dict(document="Use plain language and avoid exaggeration."),
            ]
            s = (
                c.post(
                    w + "upload",
                    files={"file": ("check.json", json.dumps(rows).encode())},
                )
                .raise_for_status()
                .json()
            )

            def state():
                return c.get(w + "state").raise_for_status().json()

            for _ in range(80):
                if state()["sources"][0]["status"] == "Ready":
                    break
                time.sleep(1)
            assert state()["sources"][0]["status"] == "Ready"
            c.post(w + "sources/" + s + "/approve", json={}).raise_for_status()
            code = c.post(w + "actions/pair", json={}).raise_for_status().json()["code"]
            t = threading.Thread(
                target=main, args=(url, "llama3.2:1b", code), daemon=True
            )
            t.start()
            try:
                for _ in range(25):
                    if state()["model"]["status"] == "Online":
                        break
                    time.sleep(1)
                assert state()["model"]["status"] == "Online"
                print("HTTPS verified and connector online", flush=True)
                answer = (
                    c.post(
                        w + "chat",
                        json={
                            "question": "Why did email generate clicks but few purchases?"
                        },
                    )
                    .raise_for_status()
                    .text
                )
                assert (
                    "Model-selected" in answer
                    and state()["chats"][0]["usage"]["tokens"] > 0
                )
                print("Verified model choice and token accounting", flush=True)
                c.post(
                    w + "actions/generate",
                    json=dict(
                        product="Item", type="Email campaign", objective="Discover Item"
                    ),
                ).raise_for_status()
                drafts = state()["drafts"]
                assert len(drafts) == 2 and all(
                    len(a["citations"]) == 2 for a in drafts
                )
                print("Two cited variants", flush=True)
            finally:
                c.post(w + "actions/revoke", json={}).raise_for_status()
                t.join(6)
            assert not t.is_alive() and state()["model"]["status"] == "Unpaired"
            print("Revocation passed")
        gateway.shutdown()


if __name__ == "__main__":
    container = subprocess.check_output(
        ["docker", "compose", "-p", "copilot-verify", "port", "api", "8000"], text=True
    ).strip()
    if container != "127.0.0.1:8200":
        raise SystemExit("Start the isolated copilot-verify project")
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
