"""Black-box compatibility check for two API versions sharing one database.

    python scripts/smoke.py http://127.0.0.1:8001 http://127.0.0.1:8002
                            (older step)          (newer step)

It only uses the parts of the HTTP contract that every step keeps (the `commitment`
display string), so the same script replays any pair of consecutive steps:

  1. both versions are healthy and list every fund
  2. both versions report the same money for every fund (amount + currency), even if
     one renders "USD 10,000,000" and the other "$10,000,000 USD"
  3. a write through either version is read back correctly through the other
  4. read-your-writes holds across instances: a row is visible to the other version the
     moment the create has returned
"""

import json
import re
import sys
import urllib.error
import urllib.request
import uuid
from decimal import Decimal

SYMBOLS = {"$": "USD", "£": "GBP", "€": "EUR", "¥": "JPY"}
failures = 0


def call(base, method, path, body=None):
    req = urllib.request.Request(
        base + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def money(text):
    """Loose, representation-independent reading of a commitment display string."""
    if text is None:
        return None
    number = re.search(r"\d[\d,]*(?:\.\d+)?", text)
    if not number:
        return None
    code = re.search(r"[A-Z]{3}", text.upper())
    symbol = next((SYMBOLS[ch] for ch in text if ch in SYMBOLS), None)
    return Decimal(number.group().replace(",", "")), code.group() if code else symbol


def check(label, ok, detail=""):
    global failures
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {label}{'  ' + detail if detail and not ok else ''}")


def main(old, new):
    listings = {}
    for name, base in (("old", old), ("new", new)):
        status, _ = call(base, "GET", "/api/health")
        check(f"{name}: health", status == 200, str(status))
        status, funds = call(base, "GET", "/api/funds")
        check(f"{name}: lists funds", status == 200 and len(funds) >= 500, str(status))
        listings[name] = {f["fund_id"]: f for f in funds} if status == 200 else {}

    diffs = [
        (fid, f["commitment"], listings["new"].get(fid, {}).get("commitment"))
        for fid, f in listings["old"].items()
        if money(f["commitment"]) != money(listings["new"].get(fid, {}).get("commitment"))
    ]
    check(
        f"old and new agree on the commitment of all {len(listings['old'])} funds",
        not diffs and listings["old"].keys() == listings["new"].keys(),
        f"{len(diffs)} differ, e.g. {diffs[:3]}",
    )

    for writer, reader, wname, rname in ((old, new, "old", "new"), (new, old, "new", "old")):
        fid = f"SMOKE-{uuid.uuid4().hex[:8]}"
        fund = {
            "fund_id": fid,
            "fund_name": "Smoke Test Fund",
            "manager": "Smoke",
            "strategy": "Buyout",
            "vintage_year": 2024,
            "commitment": "$1,234,567.89 USD",
            "reported_at": "2026-01-01",
        }
        status, _ = call(writer, "POST", "/api/funds", fund)
        check(f"create via {wname}", status == 201, str(status))
        for viewer, vname in ((reader, rname), (writer, wname)):
            status, got = call(viewer, "GET", f"/api/funds/{fid}")
            check(
                f"  read via {vname}",
                status == 200 and money(got["commitment"]) == (Decimal("1234567.89"), "USD"),
                str(got),
            )

        status, _ = call(writer, "PATCH", f"/api/funds/{fid}", {"commitment": "€2,000,000 EUR"})
        check(f"update via {wname}", status == 200, str(status))
        for viewer, vname in ((reader, rname), (writer, wname)):
            status, got = call(viewer, "GET", f"/api/funds/{fid}")
            check(
                f"  read via {vname}",
                status == 200 and money(got["commitment"]) == (Decimal("2000000"), "EUR"),
                str(got),
            )

        status, _ = call(reader, "PATCH", f"/api/funds/{fid}", {"commitment": None})
        check(f"clear via {rname}", status == 200, str(status))
        status, got = call(writer, "GET", f"/api/funds/{fid}")
        check(f"  read via {wname}", status == 200 and got["commitment"] is None, str(got))

    missing = 0
    for i in range(50):
        writer, reader = (old, new) if i % 2 else (new, old)
        fid = f"SMOKE-{uuid.uuid4().hex[:8]}"
        fund = {
            "fund_id": fid,
            "fund_name": "Smoke Test Fund",
            "manager": "Smoke",
            "strategy": "Buyout",
            "vintage_year": 2024,
            "commitment": None,
            "reported_at": "2026-01-01",
        }
        call(writer, "POST", "/api/funds", fund)
        missing += call(reader, "GET", f"/api/funds/{fid}")[0] != 200
    check("50 creates are each immediately visible to the other version", not missing, f"{missing} were not")

    print("\nPASS" if not failures else f"\n{failures} check(s) FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")))
