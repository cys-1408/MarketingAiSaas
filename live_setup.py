"""Private interactive configuration. No remote writes or DNS changes."""

from pathlib import Path
from getpass import getpass
import argparse, os, re, secrets, sys, tempfile
from cryptography.fernet import Fernet
from dotenv import dotenv_values
from mailer import authenticated, settings
from pydantic import EmailStr, TypeAdapter

target = Path(".env.live")


def prompt(key, default="", private=False):
    message = (
        key
        + (
            " [already set]"
            if private and default
            else " [" + default + "]"
            if default
            else ""
        )
        + " > "
    )
    value = (getpass(message) if private else input(message)).strip()
    return value or default


def configure():
    if not sys.stdin.isatty():
        raise SystemExit("Run from a private interactive terminal.")
    env = dict(dotenv_values(target, interpolate=False)) if target.exists() else {}
    for key in ("SESSION_KEY", "DB_PASSWORD", "GRAPH_PASSWORD"):
        env.setdefault(key, secrets.token_hex(32))
    env.setdefault("TOKEN_KEY", Fernet.generate_key().decode())
    host = prompt(
        "Public hostname", env.get("PUBLIC_URL", "").removeprefix("https://")
    ).lower()
    if (
        not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}", host)
        or host == "copilot.example.org"
    ):
        raise SystemExit("Enter the DNS hostname only.")
    env.update(
        PRIVATE_SIGNUP="1",
        COPILOT_ENV_FILE=".env.live",
        PUBLIC_URL="https://" + host,
        EDGE_ORIGIN="https://" + host,
        EDGE_BIND="0.0.0.0",
        EDGE_HTTP_PORT="80",
        EDGE_HTTPS_PORT="443",
    )
    print(
        "Press Enter to retain existing values. Leave optional Google credentials empty to skip."
    )
    env["SMTP_HOST"] = prompt("SMTP_HOST", env.get("SMTP_HOST", "smtp.gmail.com"))
    env["SMTP_SECURITY"] = prompt("SMTP_SECURITY", env.get("SMTP_SECURITY", "ssl"))
    env["SMTP_PORT"] = prompt("SMTP_PORT", env.get("SMTP_PORT", "465"))
    env["SMTP_USER"] = prompt("SMTP_USER", env.get("SMTP_USER", ""))
    env["SMTP_FROM"] = prompt("SMTP_FROM", env.get("SMTP_FROM", env["SMTP_USER"]))
    env["SMTP_PASSWORD"] = prompt(
        "SMTP app password", env.get("SMTP_PASSWORD", ""), True
    )
    if env["SMTP_HOST"] == "smtp.gmail.com":
        env["SMTP_PASSWORD"] = env["SMTP_PASSWORD"].replace(" ", "")
    try:
        TypeAdapter(EmailStr).validate_python(env["SMTP_FROM"])
        settings(env)
    except ValueError:
        raise SystemExit("Check sender, SMTP port, security and credentials.")
    for key in (
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_ADS_DEVELOPER_TOKEN",
        "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
    ):
        env[key] = prompt(key, env.get(key, ""), "SECRET" in key or "TOKEN" in key)
    if bool(env["GOOGLE_CLIENT_ID"]) != bool(env["GOOGLE_CLIENT_SECRET"]):
        raise SystemExit("Enter both OAuth fields or neither.")
    if any(any(c in v for c in "\r\n'\x00\\") for v in env.values()):
        raise SystemExit("Unsupported characters in configuration")
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf8", dir=target.parent, prefix=".env.live.", delete=False
    ) as f:
        for key, v in env.items():
            f.write(f"{key}='{v}'\n")
    os.replace(f.name, target)
    print(
        "Private configuration saved. No ports opened. Google redirect URI",
        env["PUBLIC_URL"] + "/api/v1/oauth/google",
    )


def check():
    env = dotenv_values(target, interpolate=False)
    try:
        with authenticated(env) as smtp:
            if smtp.noop()[0] != 250:
                raise ValueError()
    except Exception:
        raise SystemExit(
            "SMTP check failed. Review the host, TLS mode, username and app password."
        )
    print("SMTP TLS and authentication passed. No email was sent.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--check-smtp", action="store_true")
    p.add_argument("--invite", action="store_true")
    args = p.parse_args()
    if args.invite:
        from itsdangerous import URLSafeTimedSerializer

        env = dotenv_values(target, interpolate=False)
        if not env.get("SESSION_KEY") or env.get("PRIVATE_SIGNUP") != "1":
            raise SystemExit("Configure private signup with live_setup.py first.")
        email = TypeAdapter(EmailStr).validate_python(prompt("Account email")).lower()
        print("Private registration code valid for 24 hours")
        print(URLSafeTimedSerializer(env["SESSION_KEY"]).dumps(email, salt="signup"))
    elif args.check_smtp:
        check()
    else:
        configure()
