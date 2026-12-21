"""SMTP transport for account recovery. Never fall back to plaintext."""

import os, ssl, smtplib
from contextlib import contextmanager
from urllib.parse import urlsplit
from email.message import EmailMessage


def settings(env):
    mode = env.get("SMTP_SECURITY") or "ssl"
    port = int(env.get("SMTP_PORT") or (465 if mode == "ssl" else 587))
    if mode not in ("ssl", "starttls") or not 0 < port < 65536:
        raise ValueError("Invalid SMTP mode or port")
    if not all(
        env.get(k) for k in ("SMTP_HOST", "SMTP_FROM", "SMTP_USER", "SMTP_PASSWORD")
    ):
        raise ValueError("Missing SMTP settings")
    public = urlsplit(env.get("PUBLIC_URL", ""))
    if (
        not public.hostname
        or public.hostname == "copilot.example.org"
        or public.username
        or public.query
        or public.fragment
        or public.path not in ("", "/")
        or public.scheme != "https"
    ):
        raise ValueError("Configure the public HTTPS origin")
    return mode, port


@contextmanager
def authenticated(env):
    mode, port = settings(env)
    ctx = ssl.create_default_context()
    server = env["SMTP_HOST"]
    smtp = (
        smtplib.SMTP_SSL(server, port, timeout=12, context=ctx)
        if mode == "ssl"
        else smtplib.SMTP(server, port, timeout=12)
    )
    with smtp:
        if mode == "starttls":
            smtp.ehlo()
            smtp.starttls(context=ctx)
            smtp.ehlo()
        smtp.login(env["SMTP_USER"], env["SMTP_PASSWORD"])
        yield smtp


def send_reset(address, token):
    msg = EmailMessage()
    msg["To"] = address
    msg["From"] = os.environ["SMTP_FROM"]
    msg["Subject"] = "Reset your Marketing Copilot password"
    msg.set_content(
        "This link expires in 30 minutes. Ignore this email if you did not request a reset.\n\n"
        + os.environ["PUBLIC_URL"].rstrip("/")
        + "/?reset="
        + token
    )
    try:
        with authenticated(os.environ) as smtp:
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException, ValueError):
        import logging

        logging.error("Password reset delivery failed. Check SMTP configuration.")
