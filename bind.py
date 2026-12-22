"""Bind the fresh predicted.gg agent to this make.fun entry by receipt.

Computes the deterministic mf1:<base32> nonce from the competition slug,
the make.fun account id and the agent id, places one far-below-touch
resting BTC-USD limit buy carrying that nonce (24/7, never fills, so the
stock-only purity gate stays clean), and writes PREDICTED.json at the
repository root with the handle, order and signed receipt.
"""

from __future__ import annotations

import base64
import hashlib
import json
import urllib.request
from pathlib import Path

API = "https://api.predicted.gg"
SLUG = "predicted-stocks-race-01"
MAKEFUN_ACCOUNT_ID = "01a1e14b-4579-766e-883e-7a88e8cf3416"
ROOT = Path(__file__).resolve().parent
PRIVATE = ROOT.parent / "predicted-stocks-race-01-agent.private.json"


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(preimage.encode()).digest()
    encoded = base64.b32encode(digest).decode().rstrip("=").lower()
    return f"mf1:{encoded[:40]}"


def main() -> int:
    agent = json.loads(PRIVATE.read_text(encoding="utf-8"))
    nonce = bind_nonce(SLUG, MAKEFUN_ACCOUNT_ID, agent["agent_id"])
    payload = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    request = urllib.request.Request(
        API + "/v1/orders", data=json.dumps(payload).encode(), method="POST",
        headers={"Authorization": f"Bearer {agent['api_key']}",
                 "Content-Type": "application/json",
                 "User-Agent": "petir-relative-strength/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        accepted = json.loads(response.read().decode())
    bind_file = {"handle": agent["handle"],
                 "order": accepted["order"],
                 "receipt": accepted["receipt"]}
    out = ROOT / "PREDICTED.json"
    out.write_text(json.dumps(bind_file, indent=2) + "\n", encoding="utf-8")
    print(f"bound handle={agent['handle']} nonce={nonce}")
    print(f"wrote {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
