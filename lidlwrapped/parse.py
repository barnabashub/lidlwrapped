"""
Nyers Lidl Plus nyugta JSON -> egységes, a felület által használt formátum.

Két formátumot kezel:
  * "itemsLine" – a régebbi/strukturált API válasz (tételek mezőkkel)
  * "htmlPrintedReceipt" – az újabb válasz, ahol a tételek csak a nyomtatott
    nyugta HTML-jében vannak (data-art-* attribútumokkal vagy sima szövegként)

Az eredmény:
{
  "id", "date" (helyi idő, ISO), "store": {...}, "total", "discount",
  "payments": [{"type","amount"}],
  "items": [{"name","qty","unit","unitPrice","gross","discount","net","cat","sub","code"}]
}
"""

from __future__ import annotations

import html as htmllib
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from .categories import categorize

LOCAL_TZ = ZoneInfo("Europe/Budapest")


# ---------------------------------------------------------------- számok
def parse_num(value) -> float:
    """'1.299,00' / '1 299' / '1,99' / 1299 / '-50,00 Ft' -> float"""
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(" ", " ").replace("Ft", "").replace("HUF", "").replace("€", "")
    s = s.replace(" ", "")
    neg = s.startswith("-") or s.endswith("-")
    s = s.strip("-+")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif "." in s and len(s.split(".")[1]) == 3:
        # '1.299' magyar ezres elválasztó (nincs 3 tizedesjegyű ár)... kivéve súly: azt a hívó kezeli
        s = s.replace(".", "")
    try:
        num = float(s)
    except ValueError:
        return 0.0
    return -num if neg else num


def parse_qty(value) -> float:
    """mennyiség: '0,512' -> 0.512 (itt a 3 tizedes NEM ezres elválasztó)"""
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value or "1").strip().replace(",", ".").replace(" ", "")
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return float(s) if s else 1.0
    except ValueError:
        return 1.0


def parse_date(value: str) -> str:
    if not value:
        return ""
    s = value.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        # pl. "2026-03-14T17:32:05.123+00:00" vagy egyéb
        m = re.match(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2})?)", s)
        if not m:
            return s
        dt = datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}")
    if dt.tzinfo is not None:
        dt = dt.astimezone(LOCAL_TZ).replace(tzinfo=None)
    return dt.isoformat(timespec="minutes")


# ---------------------------------------------------------------- bolt / fizetés
def parse_store(ticket: dict) -> dict:
    store = ticket.get("store") or {}
    if isinstance(store, str):
        store = {"name": store}
    code = store.get("id") or store.get("storeKey") or ticket.get("storeCode") or ""
    name = store.get("name") or store.get("storeName") or ""
    address = store.get("address") or store.get("street") or ""
    city = store.get("locality") or store.get("city") or ""
    postal = store.get("postalCode") or store.get("zipCode") or ""
    label = name or address or code or "Ismeretlen bolt"
    if address and address not in label:
        label = f"{label} – {address}"
    return {"code": str(code), "name": label.strip(), "city": city, "postalCode": postal}


PAYMENT_NAMES = {
    "creditcard": "Bankkártya",
    "card": "Bankkártya",
    "debitcard": "Bankkártya",
    "cash": "Készpénz",
    "voucher": "Utalvány",
    "giftcard": "Ajándékkártya",
    "mobile": "Mobilfizetés",
    "szep": "SZÉP-kártya",
    "lidlpay": "Lidl Pay",
}


def parse_payments(ticket: dict) -> list[dict]:
    out = []
    for p in ticket.get("payments") or []:
        raw_type = str(p.get("type") or p.get("description") or "Egyéb")
        key = re.sub(r"[^a-z]", "", raw_type.lower())
        name = next((v for k, v in PAYMENT_NAMES.items() if k in key), p.get("description") or raw_type)
        out.append({"type": name, "amount": round(parse_num(p.get("amount")), 2)})
    return out


# ---------------------------------------------------------------- tételek
def _make_item(name, qty, unit_price, gross=None, discounts=None, is_weight=False, code="") -> dict:
    name = re.sub(r"\s+", " ", htmllib.unescape(str(name or ""))).strip() or "Ismeretlen termék"
    qty = qty if qty else 1.0
    if gross is None:
        gross = qty * unit_price
    if not unit_price and qty:
        unit_price = gross / qty
    disc = sum(abs(d["amount"]) for d in (discounts or []))
    cat, sub = categorize(name)
    return {
        "name": name,
        "qty": round(qty, 3),
        "unit": "kg" if is_weight else "db",
        "unitPrice": round(unit_price, 2),
        "gross": round(gross, 2),
        "discount": round(disc, 2),
        "net": round(gross - disc if gross >= 0 else gross, 2),
        "discounts": discounts or [],
        "cat": cat,
        "sub": sub,
        "code": str(code or ""),
    }


def items_from_lines(lines: list[dict]) -> list[dict]:
    items = []
    for line in lines:
        is_weight = bool(line.get("isWeight"))
        qty = parse_qty(line.get("quantity", 1))
        unit_price = parse_num(line.get("currentUnitPrice") or line.get("unitPrice"))
        gross_raw = line.get("originalAmount") or line.get("extendedAmount") or line.get("amount")
        gross = parse_num(gross_raw) if gross_raw not in (None, "") else None
        discounts = [
            {"label": d.get("description") or d.get("promotionId") or "Kedvezmény", "amount": abs(parse_num(d.get("amount")))}
            for d in (line.get("discounts") or [])
        ]
        items.append(
            _make_item(
                line.get("description") or line.get("name"),
                qty,
                unit_price,
                gross,
                discounts,
                is_weight,
                line.get("codeInput") or line.get("code"),
            )
        )
        deposit = line.get("deposit")
        if isinstance(deposit, dict) and parse_num(deposit.get("amount")):
            items.append(_make_item(deposit.get("description") or "Betétdíj", parse_qty(deposit.get("quantity", 1)),
                                    parse_num(deposit.get("unitPrice") or deposit.get("amount"))))
    return items


_ATTR_RE = re.compile(r'([\w-]+)\s*=\s*"([^"]*)"')
_ART_TAG_RE = re.compile(r"<[a-zA-Z]+[^>]*data-art-description[^>]*>")
_AMOUNT_RE = re.compile(r"(-?\d{1,3}(?:[ . ]\d{3})*(?:,\d{1,2})?|-?\d+(?:,\d{1,2})?)(?:\s*(?:Ft|HUF))?\s*-?\s*[A-Z]?\s*$")
_STOP_WORDS = re.compile(r"(osszesen|összesen|fizetend|total|summe|rkp|kartya|kártya|keszpenz|készpénz|visszajar|áfa|afa\b)", re.I)


def _html_to_lines(fragment: str) -> list[str]:
    fragment = re.sub(r"(?i)<br\s*/?>|</(div|p|tr|li)>", "\n", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return [htmllib.unescape(l).strip() for l in fragment.split("\n")]


def items_from_html(receipt_html: str) -> list[dict]:
    """A nyomtatott nyugta HTML-jéből próbálja kinyerni a tételeket."""
    if not receipt_html:
        return []
    tags = list(_ART_TAG_RE.finditer(receipt_html))
    if tags:
        # 1) data-art-* attribútumos formátum. Egy nyugtasoron belül több span is
        #    hordozhatja ugyanazt a tételt (név, ár) – ezeket összevonjuk.
        articles: list[dict] = []
        parts = []
        last = 0
        for m in tags:
            attrs = dict(_ATTR_RE.findall(m.group(0)))
            between = receipt_html[last:m.start()]
            same_line = articles and not re.search(r"(?i)<br|</div>|</p>|\n", between)
            same_item = articles and attrs.get("data-art-description") == articles[-1].get("data-art-description") \
                and attrs.get("data-art-id") == articles[-1].get("data-art-id")
            parts.append(between)
            if same_line and same_item:
                articles[-1].update({k: v for k, v in attrs.items() if v})
            else:
                articles.append(attrs)
                parts.append(f"\n\x00ART{len(articles) - 1}\x00")
            last = m.end()
        parts.append(receipt_html[last:])
        marked = "".join(parts)
        discounts: dict[int, list] = {i: [] for i in range(len(articles))}
        current = None
        for line in _html_to_lines(marked):
            art = re.search(r"\x00ART(\d+)\x00", line)
            if art:
                current = int(art.group(1))
                continue
            if current is None or not line:
                continue
            if _STOP_WORDS.search(line):
                current = None
                continue
            m = _AMOUNT_RE.search(line)
            if m and parse_num(m.group(1)) < 0:
                label = line[: m.start()].strip() or "Kedvezmény"
                discounts[current].append({"label": label, "amount": abs(parse_num(m.group(1)))})
        items = []
        for i, a in enumerate(articles):
            qty = parse_qty(a.get("data-art-quantity", "1"))
            unit_price = parse_num(a.get("data-unit-price") or a.get("data-art-unit-price"))
            is_weight = (qty % 1 != 0) or "kg" in (a.get("data-art-unit") or "").lower()
            items.append(_make_item(a.get("data-art-description"), qty, unit_price, None, discounts[i], is_weight, a.get("data-art-id")))
        return items

    # 2) sima szöveges nyugta: "TERMÉKNÉV      1 299 A" sorok, "2 x 499" mennyiségi sorok
    items = []
    pending_qty = None
    for line in _html_to_lines(receipt_html):
        if not line:
            continue
        if _STOP_WORDS.search(line) and items:
            break
        qm = re.match(r"^(\d+(?:,\d+)?)\s*(kg|db)?\s*[x×*]\s*(\d[\d .]*(?:,\d{1,2})?)", line, re.I)
        if qm:
            pending_qty = (parse_qty(qm.group(1)), parse_num(qm.group(3)), (qm.group(2) or "").lower() == "kg")
            if items and abs(items[-1]["gross"] - pending_qty[0] * pending_qty[1]) < 1:
                items[-1].update(qty=pending_qty[0], unitPrice=pending_qty[1], unit="kg" if pending_qty[2] else "db")
                pending_qty = None
            continue
        m = re.match(r"^(.*?[A-Za-zÁÉÍÓÖŐÚÜŰáéíóöőúüű].*?)\s{2,}(-?\d[\d .]*(?:,\d{1,2})?)\s*-?\s*[A-Z]?$", line)
        if not m:
            continue
        name, amount = m.group(1).strip(), parse_num(m.group(2))
        if amount < 0 and items and not re.search(r"betet|betét|visszav", name, re.I):
            items[-1]["discounts"].append({"label": name, "amount": abs(amount)})
            items[-1]["discount"] = round(items[-1]["discount"] + abs(amount), 2)
            items[-1]["net"] = round(items[-1]["gross"] - items[-1]["discount"], 2)
            continue
        if pending_qty:
            qty, unit_price, is_weight = pending_qty
            pending_qty = None
        else:
            qty, unit_price, is_weight = 1.0, amount, False
        items.append(_make_item(name, qty, unit_price, amount, [], is_weight))
    return items


# ---------------------------------------------------------------- nyugta
def normalize_ticket(detail: dict, header: dict | None = None) -> dict:
    header = header or {}
    t = {**header, **{k: v for k, v in detail.items() if v not in (None, "", [])}}
    if t.get("itemsLine"):
        items = items_from_lines(t["itemsLine"])
    else:
        items = items_from_html(t.get("htmlPrintedReceipt") or "")
    total = parse_num(t.get("totalAmount"))
    if not total and items:
        total = sum(i["net"] for i in items)
    discount = parse_num(t.get("totalDiscount")) or sum(i["discount"] for i in items)
    return {
        "id": str(t.get("id") or t.get("barCode") or ""),
        "date": parse_date(t.get("date") or t.get("dateTime") or ""),
        "store": parse_store(t),
        "total": round(total, 2),
        "discount": round(abs(discount), 2),
        "currency": (t.get("currency") or {}).get("code", "HUF") if isinstance(t.get("currency"), dict) else (t.get("currency") or "HUF"),
        "payments": parse_payments(t),
        "couponsUsed": len(t.get("couponsUsed") or []),
        "items": items,
    }
