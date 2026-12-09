"""
Kitalált, de életszerű demó nyugták generálása (Lidl Plus API "itemsLine" formátumban),
hogy a felület Lidl Plus fiók nélkül is kipróbálható legyen.
Az árak és termékek csak illusztrációk, nem valós adatok.
"""

from __future__ import annotations

import json
import random
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path

# név, alapár (Ft; kg-os termékeknél Ft/kg), mértékegység ("db"|"kg"), heti gyakoriság-súly, szezon (hónapok) , betétdíjas
CATALOG = [
    # zöldség, gyümölcs
    ("Banán", 599, "kg", 9, None, False), ("Alma Jonagold", 449, "kg", 6, None, False),
    ("Paradicsom koktél 250g", 699, "db", 6, None, False), ("Paprika TV", 1590, "kg", 5, None, False),
    ("Kígyóuborka", 399, "db", 6, None, False), ("Vöröshagyma 1kg háló", 449, "db", 3, None, False),
    ("Burgonya 2,5kg", 999, "db", 3, None, False), ("Sárgarépa 1kg", 349, "db", 3, None, False),
    ("Fokhagyma 3db", 329, "db", 2, None, False), ("Jégsaláta", 449, "db", 3, None, False),
    ("Brokkoli", 1290, "kg", 2, None, False), ("Cukkini", 990, "kg", 2, [5, 6, 7, 8, 9], False),
    ("Avokádó", 399, "db", 3, None, False), ("Citrom 500g", 599, "db", 3, None, False),
    ("Mandarin", 899, "kg", 5, [11, 12, 1, 2], False), ("Eper 500g", 1290, "db", 6, [4, 5, 6], False),
    ("Görögdinnye", 249, "kg", 4, [6, 7, 8], False), ("Őszibarack", 1190, "kg", 3, [7, 8, 9], False),
    ("Szőlő fehér 500g", 999, "db", 3, [8, 9, 10], False), ("Áfonya 125g", 799, "db", 3, None, False),
    ("Csiperkegomba 500g", 899, "db", 3, None, False), ("Bébispenót 150g", 599, "db", 2, None, False),
    ("Kaliforniai paprika 3db", 999, "db", 3, None, False), ("Körte", 899, "kg", 2, [8, 9, 10, 11], False),
    # pékáru
    ("Kakaós csiga", 249, "db", 7, None, False), ("Kifli", 49, "db", 9, None, False),
    ("Fehér kenyér 1kg", 799, "db", 5, None, False), ("Teljes kiőrlésű kenyér", 699, "db", 3, None, False),
    ("Sajtos pogácsa", 99, "db", 5, None, False), ("Croissant vajas", 199, "db", 5, None, False),
    ("Túrós táska", 299, "db", 3, None, False), ("Bagett", 299, "db", 3, None, False),
    ("Toast kenyér", 699, "db", 2, None, False), ("Beigli diós", 2490, "db", 4, [12], False),
    ("Fánk baracklekváros", 249, "db", 3, [2], False), ("Zsemle", 69, "db", 4, None, False),
    # tejtermék, tojás
    ("Pilos Tej UHT 2,8% 1l", 399, "db", 9, None, False), ("Pilos Tejföl 20% 330g", 599, "db", 5, None, False),
    ("Pilos Görög joghurt 1kg", 1290, "db", 3, None, False), ("Milbona Joghurt eper 150g", 199, "db", 4, None, False),
    ("Trappista sajt 500g", 2290, "db", 4, None, False), ("Mozzarella 125g", 449, "db", 3, None, False),
    ("Pilos Vaj 82% 200g", 1190, "db", 4, None, False), ("Túró Rudi", 179, "db", 6, None, False),
    ("Pilos Túró 500g", 999, "db", 3, None, False), ("Főzőtejszín 200ml", 449, "db", 2, None, False),
    ("Kefir 450g", 349, "db", 2, None, False), ("Parmigiano 200g", 2190, "db", 1, None, False),
    ("Tojás M 10db", 999, "db", 6, None, False), ("Zabital barista 1l", 799, "db", 2, None, False),
    # hús, felvágott, hal
    ("Csirkemell filé", 2990, "kg", 5, None, False), ("Csirkecomb", 1590, "kg", 2, None, False),
    ("Sertéskaraj", 2790, "kg", 2, None, False), ("Darált sertéshús 500g", 1390, "db", 3, None, False),
    ("Marha hátszín steak", 8990, "kg", 1, None, False), ("Pulykamell sonka 100g", 599, "db", 5, None, False),
    ("Pick szalámi 70g", 1190, "db", 3, None, False), ("Virsli 400g", 1290, "db", 3, None, False),
    ("Bacon kockázott 150g", 799, "db", 2, None, False), ("Füstölt lazac 100g", 1790, "db", 2, None, False),
    ("Tonhal konzerv 160g", 699, "db", 2, None, False), ("Grillkolbász 400g", 1490, "db", 3, [5, 6, 7, 8], False),
    ("Debreceni páros 300g", 1390, "db", 2, None, False),
    # száraz, szósz, konzerv
    ("Spagetti 500g", 399, "db", 4, None, False), ("Penne 500g", 399, "db", 2, None, False),
    ("Basmati rizs 1kg", 1290, "db", 2, None, False), ("Finomliszt BL55 1kg", 299, "db", 2, None, False),
    ("Kristálycukor 1kg", 449, "db", 1, None, False), ("Napraforgóolaj 1l", 799, "db", 2, None, False),
    ("Extra szűz olívaolaj 0,5l", 2990, "db", 1, None, False), ("Passata 690g", 499, "db", 3, None, False),
    ("Ketchup 500g", 699, "db", 2, None, False), ("Majonéz 400g", 899, "db", 1, None, False),
    ("Pesto alla genovese", 999, "db", 1, None, False), ("Csemege uborka 680g", 699, "db", 2, None, False),
    ("Akácméz 500g", 2490, "db", 1, None, False), ("Mogyorókrém 400g", 1290, "db", 2, None, False),
    ("Zabpehely 500g", 399, "db", 2, None, False), ("Crownfield Müzli 750g", 1290, "db", 2, None, False),
    ("Vegeta 250g", 899, "db", 1, None, False), ("Pirospaprika őrölt 100g", 699, "db", 1, None, False),
    ("Vörösbab konzerv 400g", 399, "db", 1, None, False),
    # kész, fagyasztott
    ("Pizza Margherita fagy.", 899, "db", 3, None, False), ("Hasábburgonya fagyasztott 1kg", 999, "db", 2, None, False),
    ("Lasagne bolognese 400g", 1490, "db", 2, None, False), ("Jégkrém Magnum 3db", 1990, "db", 3, [5, 6, 7, 8, 9], False),
    ("Humusz 175g", 699, "db", 2, None, False), ("Sushi box", 2490, "db", 1, None, False),
    ("Tortellini sonkás 250g", 999, "db", 2, None, False), ("Halrudacska 300g", 1290, "db", 1, None, False),
    # édesség, snack
    ("Milka tejcsoki 100g", 699, "db", 4, None, False), ("Fin Carré étcsoki 100g", 499, "db", 3, None, False),
    ("Balaton szelet", 199, "db", 3, None, False), ("Pilóta keksz", 499, "db", 2, None, False),
    ("Haribo gumicukor 200g", 699, "db", 2, None, False), ("Chips sós 200g", 899, "db", 3, None, False),
    ("Sós mogyoró 200g", 799, "db", 2, None, False), ("Ropi 200g", 399, "db", 2, None, False),
    ("Mikulás csoki 150g", 999, "db", 4, [11, 12], False), ("Csoki nyuszi 100g", 899, "db", 4, [3, 4], False),
    ("Proteinszelet", 499, "db", 2, None, False), ("Gofri 250g", 599, "db", 2, None, False),
    # italok
    ("Szentkirályi ásványvíz 1,5l", 249, "db", 6, None, True), ("Coca-Cola 1,75l", 799, "db", 3, None, True),
    ("Narancslé 100% 1l", 899, "db", 3, None, False), ("Ice tea citrom 1,5l", 499, "db", 2, [5, 6, 7, 8], True),
    ("Energiaital 250ml", 299, "db", 2, None, True), ("Szörp málna 1l", 899, "db", 1, None, False),
    ("Bellarom Kávé szemes 1kg", 5990, "db", 2, None, False), ("Kávékapszula 10db", 1290, "db", 2, None, False),
    ("Gyümölcstea 20 filter", 499, "db", 1, [10, 11, 12, 1, 2, 3], False),
    ("Borsodi sör 0,5l doboz", 349, "db", 4, None, True), ("Soproni IPA 0,5l", 399, "db", 2, None, True),
    ("Egri Bikavér 0,75l", 2490, "db", 2, None, False), ("Irsai Olivér 0,75l", 1990, "db", 2, [4, 5, 6, 7, 8], False),
    ("Prosecco 0,75l", 2990, "db", 1, [12], False), ("Pálinka szilva 0,5l", 5990, "db", 1, [12], False),
    # háztartás, drogéria, állat, baba
    ("Toalettpapír 3 rétegű 16db", 3490, "db", 2, None, False), ("Papírtörlő 4 tekercs", 1490, "db", 2, None, False),
    ("Mosókapszula 40db", 4990, "db", 1, None, False), ("Öblítő 1,8l", 1490, "db", 1, None, False),
    ("Mosogatószer 1l", 699, "db", 1, None, False), ("Mosogatógép tabletta 50db", 4490, "db", 1, None, False),
    ("Szemeteszsák 35l", 599, "db", 1, None, False), ("Tusfürdő 300ml", 899, "db", 1, None, False),
    ("Sampon 400ml", 1190, "db", 1, None, False), ("Fogkrém 75ml", 699, "db", 1, None, False),
    ("Papírzsebkendő 10x10", 699, "db", 1, [10, 11, 12, 1, 2, 3], False), ("Naptej SPF50", 2990, "db", 1, [6, 7, 8], False),
    ("Macskaeledel alutasakos 12x85g", 2490, "db", 2, None, False), ("Macskaalom 10l", 1990, "db", 1, None, False),
    ("Alufólia 30m", 999, "db", 1, None, False), ("Elem AA 8db", 1990, "db", 1, None, False),
    ("Szatyor", 99, "db", 2, None, False),
]

NONFOOD_SPECIALS = [
    ("Parkside akkus fúró-csavarozó", 19990, [3, 4, 9]), ("Silvercrest forrólevegős sütő", 29990, [1, 10, 11]),
    ("Esmara női pulóver", 4990, [10, 11, 12]), ("Livergy férfi póló 2db", 3990, [5, 6]),
    ("Ernesto serpenyő 28cm", 6990, [2, 9]), ("Crivit jógaszőnyeg", 4990, [1]),
    ("Florabest kerti szék", 12990, [4, 5]), ("Cserepes orchidea", 2990, [2, 3, 5]),
    ("Playtive Lego-kompatibilis építőjáték", 7990, [11, 12]), ("Melinera díszpárna", 2990, [3, 10]),
    ("Grill faszén 3kg", 1990, [5, 6, 7]), ("Csokor tulipán", 2490, [3]),
]

STORES = [
    {"id": "HU0123", "name": "Lidl Budapest XI.", "address": "Fehérvári út 82.", "postalCode": "1119", "locality": "Budapest"},
    {"id": "HU0457", "name": "Lidl Budaörs", "address": "Szabadság út 41.", "postalCode": "2040", "locality": "Budaörs"},
    {"id": "HU0789", "name": "Lidl Balatonfüred", "address": "Széchenyi út 15.", "postalCode": "8230", "locality": "Balatonfüred"},
]


def _price(base: float, d: date, rng: random.Random) -> float:
    # ~5%/év drágulás + kis zaj, kerekítés 9-re végződő árakra
    years = (d - date(2025, 1, 1)).days / 365
    p = base * (1 + 0.05 * years) * (1 + rng.uniform(-0.03, 0.03))
    if p < 100:
        return round(p)
    return max(9, int(round(p / 10) * 10 - 1))


def _fmt(n: float, decimals: int = 2) -> str:
    return f"{n:.{decimals}f}".replace(".", ",")


def generate(out_dir: Path, start: date = date(2025, 1, 2), end: date = date(2026, 12, 7), seed: int = 42) -> int:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    day = start
    while day <= end:
        wd = day.weekday()
        p_visit = [0.35, 0.3, 0.4, 0.3, 0.5, 0.7, 0.15][wd]
        holiday = day.month == 12 and 18 <= day.day <= 23
        if day.month == 12 and day.day in (25, 26) or day.month == 1 and day.day == 1:
            p_visit = 0
        if holiday:
            p_visit = 0.9
        visits = 1 if rng.random() < p_visit else 0
        if visits and rng.random() < 0.08:
            visits = 2
        for _ in range(visits):
            hour = rng.choices([7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20],
                               [2, 4, 5, 6, 6, 4, 3, 3, 5, 8, 10, 9, 6, 2])[0]
            if wd == 6:
                hour = min(max(hour, 8), 17)
            ts = datetime(day.year, day.month, day.day, hour, rng.randint(0, 59), rng.randint(0, 59))
            store = STORES[0] if rng.random() < 0.72 else STORES[1]
            if day.month in (7, 8) and rng.random() < 0.3:
                store = STORES[2]
            big = wd == 5 or holiday or rng.random() < 0.15
            n_lines = rng.randint(12, 34) if big else rng.randint(2, 11)
            if holiday:
                n_lines += rng.randint(8, 18)
            pool = [c for c in CATALOG if c[4] is None or day.month in c[4]]
            weights = [c[3] * (2.5 if c[4] else 1) for c in pool]
            chosen = {}
            for c in rng.choices(pool, weights, k=n_lines):
                chosen[c[0]] = c
            lines = []
            for name, base, unit, _, _, deposit in chosen.values():
                price = _price(base, day, rng)
                if unit == "kg":
                    qty = round(rng.uniform(0.25, 1.8), 3)
                    gross = round(qty * price)
                    q_str = _fmt(qty, 3)
                else:
                    qty = rng.choices([1, 2, 3, 4, 6], [70, 18, 6, 3, 3])[0]
                    if name in ("Kifli", "Zsemle", "Sajtos pogácsa"):
                        qty = rng.randint(2, 8)
                    if "sör" in name and rng.random() < 0.3:
                        qty = rng.choice([4, 6, 8])
                    gross = qty * price
                    q_str = str(qty)
                discounts = []
                if rng.random() < 0.12:
                    pct = rng.choice([0.1, 0.2, 0.25, 0.3, 0.5])
                    discounts.append({"description": "Lidl Plus kupon" if rng.random() < 0.6 else "Akció", "amount": _fmt(-round(gross * pct))})
                lines.append({
                    "description": name, "quantity": q_str, "isWeight": unit == "kg",
                    "currentUnitPrice": _fmt(price), "originalAmount": _fmt(gross),
                    "codeInput": str(zlib.crc32(name.encode()) % 10_000_000), "discounts": discounts,
                })
                if deposit:
                    lines.append({"description": "Betétdíj DRS", "quantity": str(qty), "isWeight": False,
                                  "currentUnitPrice": "50,00", "originalAmount": _fmt(50 * qty), "discounts": []})
            # alkalmi nonfood akció
            for name, base, months in NONFOOD_SPECIALS:
                if day.month in months and rng.random() < 0.035:
                    price = _price(base, day, rng)
                    lines.append({"description": name, "quantity": "1", "isWeight": False,
                                  "currentUnitPrice": _fmt(price), "originalAmount": _fmt(price), "discounts": []})
            # DRS visszaváltási utalvány beváltása
            if rng.random() < 0.07:
                amount = 50 * rng.randint(2, 10)
                lines.append({"description": "Visszaváltási utalvány", "quantity": "1", "isWeight": False,
                              "currentUnitPrice": _fmt(-amount), "originalAmount": _fmt(-amount), "discounts": []})
            total = 0.0
            total_disc = 0.0
            for line in lines:
                g = float(line["originalAmount"].replace(",", "."))
                d = sum(-float(x["amount"].replace(",", ".")) for x in line["discounts"])
                total += g - d
                total_disc += d
            count += 1
            tid = f"DEMO{ts:%Y%m%d%H%M%S}{count:04d}"
            card = rng.random() < 0.85
            ticket = {
                "id": tid,
                "date": ts.isoformat(),
                "totalAmount": round(total, 2),
                "totalDiscount": _fmt(round(total_disc, 2)),
                "store": store,
                "currency": {"code": "HUF", "symbol": "Ft"},
                "payments": [{"type": "CreditCard" if card else "Cash", "amount": _fmt(round(total)), "description": "Bankkártya" if card else "Készpénz"}],
                "couponsUsed": [{"id": "x"}] * sum(1 for l in lines for x in l["discounts"] if "kupon" in x["description"]),
                "itemsLine": lines,
                "_demo": True,
            }
            (out_dir / f"{tid}.json").write_text(json.dumps(ticket, ensure_ascii=False), encoding="utf-8")
        day += timedelta(days=1)
    return count
