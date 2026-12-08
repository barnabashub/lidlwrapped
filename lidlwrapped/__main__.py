"""
Lidl Wrapped – parancssor

    python -m lidlwrapped fetch            # nyugták letöltése a Lidl Plus API-ból (data/raw/)
    python -m lidlwrapped import FÁJL      # `lidl-plus receipt --all` JSON kimenetének importálása
    python -m lidlwrapped demo             # kitalált demó nyugták (data/demo_raw/)
    python -m lidlwrapped build            # web/data.js előállítása a felülethez
    python -m lidlwrapped uncategorized    # besorolatlan termékek listája (overrides-hoz)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from .categories import CATEGORY_ICONS, NON_FOOD, categorize, load_overrides
from .parse import normalize_ticket

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
DEMO_RAW = DATA / "demo_raw"
TOKEN_FILE = DATA / ".refresh_token"
WEB_DATA = ROOT / "web" / "data.js"


def _token(args) -> str:
    token = args.token or os.environ.get("LIDL_REFRESH_TOKEN") or (TOKEN_FILE.read_text().strip() if TOKEN_FILE.exists() else "")
    if not token:
        sys.exit(
            "Nincs refresh token.\n"
            "  1) pip install \"lidl-plus[auth]\"   (Chrome/Chromium kell hozzá)\n"
            "  2) lidl-plus --language=hu --country=HU auth\n"
            "  3) a kapott tokent mentsd ide: data/.refresh_token  (vagy LIDL_REFRESH_TOKEN env)"
        )
    return token


def cmd_fetch(args) -> None:
    from .client import LidlClient

    client = LidlClient(_token(args), country=args.country, language=args.language)
    RAW.mkdir(parents=True, exist_ok=True)
    headers = list(client.tickets())
    # a token frissül – mentsük el az újat, hogy legközelebb is működjön
    DATA.mkdir(exist_ok=True)
    TOKEN_FILE.write_text(client.refresh_token)
    print(f"{len(headers)} nyugta a fiókban")
    new = 0
    for i, h in enumerate(headers, 1):
        tid = str(h.get("id"))
        path = RAW / f"{tid}.json"
        if path.exists() and not args.force:
            continue
        if args.year and not str(h.get("date", "")).startswith(str(args.year)):
            continue
        detail = client.ticket(tid)
        path.write_text(json.dumps({"_header": h, **detail}, ensure_ascii=False, indent=1), encoding="utf-8")
        new += 1
        print(f"  [{i}/{len(headers)}] {h.get('date', '')[:10]}  {h.get('totalAmount', '')}  -> {path.name}")
    print(f"Kész: {new} új nyugta letöltve ide: {RAW}")
    TOKEN_FILE.write_text(client.refresh_token)


def cmd_import(args) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    n = 0
    for src in args.files:
        p = Path(src)
        files = sorted(p.glob("*.json")) if p.is_dir() else [p]
        for f in files:
            data = json.loads(f.read_text(encoding="utf-8"))
            tickets = data if isinstance(data, list) else data.get("tickets", [data]) if isinstance(data, dict) else []
            for t in tickets:
                tid = str(t.get("id") or t.get("barCode") or f"{f.stem}-{n}")
                (RAW / f"{tid}.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
                n += 1
    print(f"{n} nyugta importálva ide: {RAW}")


def cmd_demo(args) -> None:
    from .demo import generate

    out = DEMO_RAW
    for old in out.glob("*.json") if out.exists() else []:
        old.unlink()
    n = generate(out, seed=args.seed)
    print(f"{n} demó nyugta generálva ide: {out}")
    if not args.no_build:
        args.raw = str(out)
        args.demo = True
        cmd_build(args)


def load_receipts(raw_dir: Path) -> list[dict]:
    receipts = []
    for f in sorted(raw_dir.glob("*.json")):
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print(f"  ! hibás JSON: {f.name}")
            continue
        header = raw.pop("_header", {}) if isinstance(raw, dict) else {}
        r = normalize_ticket(raw, header)
        if not r["date"]:
            print(f"  ! nincs dátum: {f.name}")
            continue
        receipts.append(r)
    receipts.sort(key=lambda r: r["date"])
    return receipts


def cmd_build(args) -> None:
    raw_dir = Path(args.raw) if args.raw else (RAW if any(RAW.glob("*.json")) else DEMO_RAW)
    is_demo = getattr(args, "demo", False) or raw_dir.resolve() == DEMO_RAW.resolve()
    receipts = load_receipts(raw_dir)
    if not receipts:
        sys.exit(f"Nincs nyugta itt: {raw_dir}. Futtasd: python -m lidlwrapped fetch  (vagy demo)")
    # kompakt tárolás a böngészőnek
    for r in receipts:
        for it in r["items"]:
            if not it["discounts"]:
                del it["discounts"]
            if not it["code"]:
                del it["code"]
    payload = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "demo": is_demo,
        "source": str(raw_dir.relative_to(ROOT)) if raw_dir.is_relative_to(ROOT) else str(raw_dir),
        "categories": {k: {"icon": v, "food": k not in NON_FOOD and k != "Egyéb"} for k, v in CATEGORY_ICONS.items()},
        "receipts": receipts,
    }
    WEB_DATA.parent.mkdir(parents=True, exist_ok=True)
    WEB_DATA.write_text("window.LIDL_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    n_items = sum(len(r["items"]) for r in receipts)
    unc = sum(1 for r in receipts for i in r["items"] if i["cat"] == "Egyéb")
    print(f"{len(receipts)} nyugta, {n_items} tétel -> {WEB_DATA.relative_to(ROOT)}  (besorolatlan tétel: {unc})")
    print(f"Nyisd meg a böngészőben: {(ROOT / 'web' / 'index.html').as_uri()}")


def cmd_uncategorized(args) -> None:
    raw_dir = Path(args.raw) if args.raw else (RAW if any(RAW.glob("*.json")) else DEMO_RAW)
    counter: Counter = Counter()
    spend: Counter = Counter()
    for r in load_receipts(raw_dir):
        for it in r["items"]:
            if it["cat"] == "Egyéb":
                counter[it["name"]] += 1
                spend[it["name"]] += it["net"]
    if not counter:
        print("Minden termék be van sorolva. 🎉")
        return
    print("Besorolatlan termékek (gyakoriság, költés). Add hozzá őket a data/category_overrides.json-hoz:")
    for name, n in counter.most_common(args.limit):
        print(f"  {n:4d}x  {spend[name]:>10,.0f} Ft   {name}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="lidlwrapped", description="Éves Lidl Plus vásárlási összefoglaló")
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="nyugták letöltése a Lidl Plus API-ból")
    f.add_argument("--token", help="refresh token (alapból: LIDL_REFRESH_TOKEN vagy data/.refresh_token)")
    f.add_argument("--country", default="HU")
    f.add_argument("--language", default="hu")
    f.add_argument("--year", type=int, help="csak ennek az évnek a nyugtái")
    f.add_argument("--force", action="store_true", help="a már letöltötteket is újra")
    f.set_defaults(func=cmd_fetch)

    i = sub.add_parser("import", help="`lidl-plus receipt --all` JSON kimenet importálása")
    i.add_argument("files", nargs="+")
    i.set_defaults(func=cmd_import)

    d = sub.add_parser("demo", help="demó adatok generálása és build")
    d.add_argument("--seed", type=int, default=42)
    d.add_argument("--no-build", action="store_true")
    d.set_defaults(func=cmd_demo)

    b = sub.add_parser("build", help="web/data.js előállítása")
    b.add_argument("--raw", help="nyers nyugták mappája (alapból data/raw, ha üres: data/demo_raw)")
    b.set_defaults(func=cmd_build)

    u = sub.add_parser("uncategorized", help="besorolatlan termékek listája")
    u.add_argument("--raw")
    u.add_argument("--limit", type=int, default=60)
    u.set_defaults(func=cmd_uncategorized)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
