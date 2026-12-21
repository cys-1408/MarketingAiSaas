from secrets import token_hex
from cryptography.fernet import Fernet
from pathlib import Path

with Path(".env").open("x", encoding="utf8") as f:
    for line in Path(".env.example").read_text().splitlines():
        if line.startswith(("SESSION_KEY=", "DB_PASSWORD=", "GRAPH_PASSWORD=")):
            line += token_hex(32)
        if line == "TOKEN_KEY=":
            line += Fernet.generate_key().decode()
        print(line, file=f)
