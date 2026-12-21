"""A read-only MCP server for a single approved workspace, over stdio."""

import os, httpx
from mcp.server.mcpserver import MCPServer
from uuid import UUID

server = MCPServer("Marketing Copilot")


def call(path, body=None):
    url = os.environ["COPILOT_URL"]
    u = httpx.URL(url)
    if u.scheme != "https" and u.host not in ("localhost", "127.0.0.1"):
        raise ValueError("HTTPS required")
    workspace = UUID(os.environ["COPILOT_WORKSPACE"]).hex
    with httpx.Client(
        base_url=url.rstrip("/") + "/api/v1/", headers={"X-Copilot": "1"}, timeout=30
    ) as c:
        c.post(
            "auth/login",
            json=dict(
                email=os.environ["COPILOT_EMAIL"],
                password=os.environ["COPILOT_PASSWORD"],
            ),
        ).raise_for_status()
        return (
            c.request(
                "GET" if body is None else "POST", workspace + "/" + path, json=body
            )
            .raise_for_status()
            .json()
        )


@server.tool()
def analytics(
    campaign: str = "", channel: str = "", start: str = "", end: str = ""
) -> dict:
    """Aggregate spend, revenue and attribution ratios in the configured workspace. Dates are YYYY-MM-DD."""
    return call(
        "analytics", dict(campaign=campaign, channel=channel, start=start, end=end)
    )


@server.tool()
def evidence(query: str, campaign: str = "") -> list[dict]:
    """Return the five strongest matching source records with lineage."""
    return call("search", dict(query=query, campaign=campaign))


if __name__ == "__main__":
    server.run()
