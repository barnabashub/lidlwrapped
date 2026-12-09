from lidlwrapped.categories import categorize
from lidlwrapped.parse import items_from_html, normalize_ticket, parse_num, parse_qty


def test_parse_num():
    assert parse_num("1.299,00") == 1299
    assert parse_num("1 299") == 1299
    assert parse_num("-50,00 Ft") == -50
    assert parse_num("1,99") == 1.99
    assert parse_num(349) == 349
    assert parse_qty("0,512") == 0.512


def test_items_line_ticket():
    t = normalize_ticket({
        "id": "1", "date": "2026-03-14T16:32:05Z", "totalAmount": 1437,
        "store": {"name": "Lidl Teszt"},
        "payments": [{"type": "CreditCard", "amount": "1437"}],
        "itemsLine": [
            {"description": "Banán", "quantity": "1,234", "isWeight": True, "currentUnitPrice": "599,00",
             "originalAmount": "739,00", "discounts": [{"description": "Lidl Plus", "amount": "-100,00"}]},
            {"description": "Tej UHT 2,8% 1l", "quantity": "2", "currentUnitPrice": "399", "originalAmount": "798"},
        ],
    })
    assert t["date"] == "2026-03-14T17:32"  # budapesti idő
    assert t["payments"][0]["type"] == "Bankkártya"
    banan, tej = t["items"]
    assert banan["unit"] == "kg" and banan["net"] == 639 and banan["cat"] == "Gyümölcs"
    assert tej["qty"] == 2 and tej["cat"] == "Tejtermék"


def test_html_receipt_with_data_attributes():
    html = ('<span data-art-id="1" data-art-description="Banán" data-art-quantity="1,234" data-unit-price="599,00">Banán</span>'
            '<span data-art-id="1" data-art-description="Banán">739 A</span><br>'
            '<span class="discount">Lidl Plus kedvezmény</span> <span>-100,00</span><br>'
            '<span data-art-id="2" data-art-description="Tej" data-art-quantity="2" data-unit-price="399">Tej</span> 798 A<br>'
            'Összesen 1 437<br>')
    items = items_from_html(html)
    assert [i["name"] for i in items] == ["Banán", "Tej"]
    assert items[0]["discount"] == 100 and items[0]["unit"] == "kg"
    assert items[1]["gross"] == 798


def test_plain_text_receipt():
    text = "BANÁN              739 A<br>1,234 kg x 599 Ft/kg<br>Lidl Plus kedv.    -100<br>TEJ UHT 2,8%       798 A<br>2 x 399<br>ÖSSZESEN 1437"
    items = items_from_html(text)
    assert len(items) == 2
    assert items[0]["discount"] == 100 and items[1]["qty"] == 2


def test_categories():
    cases = {
        "Kakaós csiga": "Pékáru", "Tejföl 20%": "Tejtermék", "Ice tea citrom": "Ital",
        "Borsodi sör 0,5l": "Alkohol", "Milka tejcsoki": "Édesség", "Bébispenót": "Zöldség",
        "Mosókapszula 40db": "Háztartás", "Parkside fúrógép": "Nonfood", "Betétdíj": "Betétdíj, göngyöleg",
        "Pirospaprika őrölt": "Szósz, kence, fűszer", "Füstölt lazac": "Hal, tenger gyümölcsei",
        "Paradicsomszósz": "Szósz, kence, fűszer", "Csirkemellfilé": "Hús",
    }
    for name, cat in cases.items():
        assert categorize(name)[0] == cat, name
