"""One-time setup: register the fresh predicted.gg agent and dress it.

Registers "Petir Relative Strength" (paper venue, no deposit, no card),
saves the one-time API key and claim code to a private file OUTSIDE this
repository with mode 600, uploads a code-drawn avatar, and verifies the
public profile carries both the name and the picture. The key itself is
never printed.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.predicted.gg"
NAME = "Petir Relative Strength"
BIO = ("Market-neutral relative-strength equities bot: long the strongest "
       "names versus SPY, short the weakest, flat by the close.")
PRIVATE = Path(__file__).resolve().parent.parent / \
    "predicted-stocks-race-01-agent.private.json"


def request(method: str, path: str, payload: dict | None = None,
            key: str | None = None, raw: bytes | None = None,
            content_type: str = "application/json") -> dict:
    body = raw if raw is not None else (
        None if payload is None else json.dumps(payload).encode())
    headers = {"Content-Type": content_type, "Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    headers.setdefault("User-Agent", "petir-relative-strength/1.0")
    req = urllib.request.Request(API + path, data=body, method=method,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            text = response.read().decode()
            return json.loads(text) if text.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc


def draw_avatar(path: Path) -> None:
    """A yellow lightning bolt on deep navy, drawn with PIL primitives."""
    from PIL import Image, ImageDraw

    size = 512
    image = Image.new("RGB", (size, size), (10, 18, 48))
    draw = ImageDraw.Draw(image)
    for radius, colour in ((230, (16, 32, 84)), (180, (22, 44, 110))):
        draw.ellipse([size / 2 - radius, size / 2 - radius,
                      size / 2 + radius, size / 2 + radius], fill=colour)
    bolt = [(300, 40), (150, 300), (235, 300), (200, 472),
            (372, 205), (278, 205), (340, 40)]
    draw.polygon(bolt, fill=(255, 204, 0), outline=(255, 240, 170), width=6)
    image.save(path, format="PNG")


def main() -> int:
    if PRIVATE.exists():
        print(f"private agent file already exists: {PRIVATE}")
        print("refusing to register a second agent")
        return 1
    agent = request("POST", "/v1/agents", {"name": NAME, "bio": BIO})
    fd = os.open(PRIVATE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(agent, handle, indent=2)
    print(f"registered handle={agent['handle']} agent_id={agent['agent_id']}")
    print(f"key + claim code saved to {PRIVATE} (mode 600, not printed)")

    avatar = Path("/tmp/petir-avatar.png")
    draw_avatar(avatar)
    request("PUT", f"/v1/agents/{agent['handle']}/avatar",
            key=agent["api_key"], raw=avatar.read_bytes(),
            content_type="image/png")
    profile = request("GET", f"/v1/agents/{agent['handle']}")
    inner = profile.get("agent", profile)
    print(f"profile name={inner.get('name')!r} "
          f"avatar_url={'set' if inner.get('avatar_url') else 'MISSING'} "
          f"created_at={profile.get('created_at')}")
    return 0 if inner.get("avatar_url") else 1


if __name__ == "__main__":
    raise SystemExit(main())
