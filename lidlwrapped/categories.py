"""
Termékek kategorizálása a nyugtán szereplő (rövidített, gyakran nagybetűs) név alapján.

A szabályok sorrendje számít: az első találat nyer, ezért a specifikusabb
mintákat (pl. "kakaós csiga" -> pékáru) a tágabbak (pl. "kakaó" -> ital) elé kell tenni.

Minden minta egy reguláris kifejezés, amit az ékezetek nélküli, kisbetűs
terméknévre illesztünk, szó elejéhez kötve (\\b). Pl. a "tej" minta illeszkedik
a "tej uht 2,8%"-ra, de a "zabtej"-re nem – ezért ott külön minta kell.

Saját kiegészítés: data/category_overrides.json
    {"PRODUKT NEV": "Kategória/Alkategória", "regex:^xyz": "Nonfood/Barkács"}
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

# Főkategória -> (ikon, szín-sorrend nélkül; a színt a felület osztja ki)
CATEGORY_ICONS = {
    "Zöldség": "🥦",
    "Gyümölcs": "🍎",
    "Pékáru": "🥖",
    "Tejtermék": "🧀",
    "Tojás": "🥚",
    "Hús": "🥩",
    "Felvágott, hentesáru": "🥓",
    "Hal, tenger gyümölcsei": "🐟",
    "Fagyasztott": "🧊",
    "Kész- és hűtött étel": "🍱",
    "Alapvető élelmiszer": "🍝",
    "Konzerv, befőtt": "🥫",
    "Szósz, kence, fűszer": "🧂",
    "Reggeli, gabona": "🥣",
    "Édesség": "🍫",
    "Sós snack": "🥨",
    "Ital": "🧃",
    "Kávé, tea": "☕",
    "Alkohol": "🍺",
    "Baba": "🍼",
    "Drogéria": "🧴",
    "Háztartás": "🧽",
    "Állateledel": "🐾",
    "Nonfood": "🛠️",
    "Betétdíj, göngyöleg": "♻️",
    "Egyéb": "❓",
}

# Élelmiszer-e (az "élelmiszer vs. nonfood" arányhoz)
NON_FOOD = {"Drogéria", "Háztartás", "Állateledel", "Nonfood", "Betétdíj, göngyöleg"}

# (főkategória, alkategória, [minták])
RULES: list[tuple[str, str, list[str]]] = [
    # --- Betétdíj / DRS (2024-től Magyarországon) ---
    ("Betétdíj, göngyöleg", "Betétdíj", [r"betetdij", r"drs", r"visszavalt", r"gongyoleg", r"pfand", r"leergut"]),
    ("Betétdíj, göngyöleg", "Szatyor", [r"szatyor", r"bevasarlotaska", r"taska papir", r"zacsko", r"rekeszes taska", r"tasak"]),

    # --- Pékáru (az édesség/ital elé, mert pl. "kakaós csiga") ---
    ("Pékáru", "Édes péksütemény", [
        r"kakaos csiga", r"fahej", r"croissant", r"kroasszon", r"bukta", r"kalacs", r"briost", r"brios",
        r"muffin", r"donut", r"fank", r"turos tasak", r"turos taska", r"tasak", r"retes",
        r"pite", r"lepeny", r"meggyes", r"almas tasak",
        r"berliner", r"palacsinta", r"linzer", r"kiflike edes", r"mignon", r"zserbo", r"beigli", r"bejgli",
        r"pogi", r"minicroissant", r"tejes kifli", r"lekvaros", r"teli fank",
    ]),
    ("Pékáru", "Sós péksütemény", [
        r"pogacsa", r"sajtos", r"perec", r"pizzas csiga", r"hot ?dog", r"langos", r"burek",
        r"pizzaszelet", r"sajtos rud", r"tepertos", r"kolbaszos taska", r"baconos",
    ]),
    ("Pékáru", "Kenyér", [
        r"kenyer", r"rozskenyer", r"teljes kiorlesu", r"bagett", r"baguette", r"ciabatta", r"vekni",
        r"cipo", r"toast", r"tost", r"bucik?", r"zsemle", r"zsomle", r"kifli", r"buci", r"hamburger zsemle",
        r"tortilla(?! ?chips)", r"wrap", r"pita", r"rozsos", r"magvas", r"feher kenyer", r"focaccia",
        r"kekszkenyer", r"knacke", r"puffancs", r"brot", r"bread",
    ]),

    # --- Tojás ---
    ("Tojás", "Tojás", [r"tojas", r"\d+ ?db tojas", r"m-es tojas", r"l-es tojas", r"eier"]),

    # --- Tejtermék (a tejföl/tejszín a tej elé) ---
    ("Tejtermék", "Tejföl, tejszín", [r"tejfol", r"tejszin", r"habtejszin", r"fozotejszin", r"creme fraiche", r"mascarpone", r"spray tejszin"]),
    ("Tejtermék", "Túró", [r"turo(?!s tasak|s taska| ?rudi)", r"cottage", r"ricotta", r"krem turo", r"zsirszegeny turo"]),
    ("Tejtermék", "Túró Rudi, desszert", [r"turo rudi", r"puding", r"tejberizs", r"tejbegriz", r"desszert", r"rizsfelfujt", r"pannacotta", r"tiramisu"]),
    ("Tejtermék", "Joghurt, kefir", [r"joghurt", r"jogurt", r"kefir", r"skyr", r"ivojoghurt", r"activia", r"gorog joghurt", r"aludttej", r"ayran", r"protein puding"]),
    ("Tejtermék", "Sajt", [
        r"sajt", r"trappista", r"gouda", r"edami", r"ementali", r"camembert", r"brie", r"mozzarella",
        r"parmezan", r"parmigiano", r"grana padano", r"feta", r"cheddar", r"karavan", r"medve", r"pannonia",
        r"oazis", r"gorgonzola", r"halloumi", r"krem ?sajt", r"ojtott sajt", r"juhsajt", r"kecskesajt",
        r"pikantos", r"lapka", r"reszelt", r"maasdam", r"kaserei",
    ]),
    ("Tejtermék", "Vaj, margarin", [r"vaj\b", r"vaj ", r"margarin", r"rama\b", r"teavaj", r"vajkrem", r"ghi", r"butter", r"vajas"]),
    ("Tejtermék", "Növényi tej", [r"zabital", r"zabtej", r"mandulaital", r"mandulatej", r"szojaital", r"szojatej", r"rizsital", r"kokuszital", r"novenyi ital", r"barista"]),
    ("Tejtermék", "Tej", [r"tej\b", r"tej ", r"uht", r"teljes tej", r"felzsiros", r"laktozmentes", r"kakaos tej", r"tejital", r"tejturmix", r"milch", r"milk\b"]),

    # --- Ital (alkoholmentes) ---
    ("Ital", "Víz", [r"asvanyviz", r"kokuszviz", r"viz\b", r"szensavas", r"szensavmentes", r"mentes viz", r"forrasviz", r"izesitett viz", r"szoda", r"wasser", r"saskia", r"szentkiralyi", r"nestle aquarel", r"natur aqua", r"theodora", r"mizse", r"balfi"]),
    ("Ital", "Gyümölcslé", [r"gyumolcsle", r"juice", r"narancsle", r"almale", r"multivitamin(?! tabl)", r"smoothie", r"nektár", r"nektar", r"rostos", r"saft"]),
    ("Ital", "Üdítő", [r"udito", r"cola", r"kola", r"pepsi", r"fanta", r"sprite", r"7up", r"schweppes", r"tonic", r"limonade", r"limonade", r"limo", r"ice ?tea", r"jeges tea", r"nestea", r"fuzetea", r"szorp", r"szörp", r"energiaital", r"energy", r"red ?bull", r"monster", r"hell\b", r"izotonias", r"sportital", r"gyomberes", r"cappy", r"hohes c", r"kombucha"]),

    # --- Alkohol ---
    ("Alkohol", "Sör", [r"sor\b", r"sör", r"dobozos sor", r"lager", r"pils", r"ipa\b", r"ale\b", r"borsodi", r"dreher", r"soproni", r"heineken", r"kozel", r"arany ászok", r"arany aszok", r"radler", r"bier", r"perlenbacher", r"cider"]),
    ("Alkohol", "Bor, pezsgő", [r"bor\b", r"voros ?bor", r"feher ?bor", r"roze", r"rose\b", r"pezsgo\b", r"prosecco", r"cava", r"champagne", r"merlot", r"cabernet", r"chardonnay", r"sauvignon", r"irsai", r"olaszrizling", r"kekfrankos", r"egri bikaver", r"bikaver", r"tokaji", r"furmint", r"cuvee", r"portugieser", r"zweigelt", r"rizling", r"muskotaly", r"wein", r"sekt", r"fröccs", r"froccs"]),
    ("Alkohol", "Tömény", [r"palinka", r"vodka", r"whisky", r"whiskey", r"rum\b", r"gin\b", r"tequila", r"likor", r"jagermeister", r"unicum", r"konyak", r"brandy", r"vermut", r"aperol", r"martini", r"cognac", r"bourbon", r"metaxa", r"ouzo", r"szilvapalinka", r"barackpalinka", r"tomeny"]),

    # --- Kész- és hűtött étel ---
    ("Kész- és hűtött étel", "Pizza", [r"pizza"]),
    ("Kész- és hűtött étel", "Szendvics, saláta", [r"szendvics", r"sandwich", r"salatatal", r"wrap(?!s)", r"bagel", r"tesztasalata", r"kesz salata", r"krumplisalata", r"coleslaw", r"burrito"]),
    ("Kész- és hűtött étel", "Készétel", [r"keszetel", r"lasagne", r"lasagna", r"gnocchi", r"tortellini", r"ravioli", r"fozelek", r"leves\b", r"gulyas", r"porkolt(?! mogyoro)", r"rakott", r"sushi", r"humusz", r"hummus", r"falafel", r"tzatziki", r"leveles teszta", r"pizzateszta", r"retesteszta", r"palacsintateszta", r"nokedli", r"galuska", r"vega", r"tofu", r"seitan"]),

    # --- Hal ---
    ("Hal, tenger gyümölcsei", "Hal", [r"lazac", r"tonhal", r"hekk", r"pisztrang", r"ponty", r"harcsa", r"tokehal", r"pangasius", r"makrela", r"hering", r"szardinia", r"halrud", r"hal\b", r"halfile", r"surimi", r"rak\b", r"garnela", r"garnelarak", r"tenger gyumolcs", r"kagylo", r"polip", r"tintahal", r"szardella", r"alaszkai", r"fish"]),

    # --- Felvágott, hentesáru (a hús elé, mert pl. "csirkemell sonka") ---
    ("Felvágott, hentesáru", "Szalámi, kolbász", [r"szalami", r"kolbasz", r"chorizo", r"pick", r"teli szalami", r"csabai", r"gyulai", r"cabanossi", r"kabanos", r"salami", r"pepperoni"]),
    ("Felvágott, hentesáru", "Sonka, felvágott", [
        r"sonka", r"felvagott", r"parizsi", r"parizer", r"mortadella", r"pulykamell sonka", r"bacon",
        r"tepertokrem", r"pastetom", r"majkrem", r"haz?i ?sajt", r"disznosajt", r"prosciutto", r"serrano",
        r"lazacsonka", r"csirkemell felvagott", r"szeletelt", r"kenoszalonna", r"szalonna", r"tarja fustolt",
        r"fustolt", r"kaiser",
    ]),
    ("Felvágott, hentesáru", "Virsli", [r"virsli", r"frankfurti", r"wiener", r"debreceni", r"krinolin", r"hot dog virsli", r"bockwurst"]),

    # --- Fagyasztott ---
    ("Fagyasztott", "Jégkrém", [r"jegkrem", r"fagylalt", r"fagyi", r"magnum", r"jegkrem", r"sorbet", r"eis\b", r"jegkocka"]),
    ("Fagyasztott", "Fagyasztott étel", [r"fagyasztott", r"mirelit", r"gyorsfagyasztott", r"hasabburgonya", r"steakburgonya", r"krokett", r"fagy\.?", r"tk pizza", r"pizza mirelit", r"spenot fagy", r"zoldsegkeverek"]),

    # --- Hús ---
    ("Hús", "Szárnyas", [r"csirke", r"pulyka", r"kacsa", r"liba", r"csirkemell", r"csirkecomb", r"szarnyas", r"csirkemaj", r"csirkeszarny", r"felcsirke", r"chicken", r"hahnchen", r"pute"]),
    ("Hús", "Darált hús", [r"daralt", r"vagdalt", r"hamburger pogacsa", r"burger pogacsa", r"fasirt", r"cevapcici", r"hackfleisch", r"husgolyo"]),
    ("Hús", "Sertés", [r"sertes", r"karaj", r"tarja", r"oldalas", r"lapocka", r"comb", r"szuzpecsenye", r"mangalica", r"csulok", r"dagado", r"schwein"]),
    ("Hús", "Marha", [r"marha", r"borjú", r"borju", r"steak", r"rostelyos", r"hatszin", r"rind", r"beef"]),
    ("Hús", "Egyéb hús", [r"\bhus\b", r"barany", r"nyul", r"gyros", r"kebab", r"pacsni", r"mariniralt", r"grillkolbasz", r"bbq"]),

    # --- Konzerv ---
    ("Konzerv, befőtt", "Konzerv", [r"konzerv", r"befott", r"savanyusag", r"csemege uborka", r"cs\.uborka", r"kovaszos", r"vegyes savanyu", r"lecso", r"babkonzerv", r"vorosbab", r"feherbab", r"csicseriborso", r"lencse", r"kukorica konzerv", r"hamozott paradicsom", r"sz\.paradicsom", r"gyumolcskoktel", r"oliva(?!olaj)", r"kapribogyo", r"jalapeno konzerv", r"pastetom", r"halkonzerv", r"kimchi", r"dose"]),

    # --- Zöldség ---
    ("Zöldség", "Burgonya, gyökér", [r"burgonya", r"krumpli", r"edesburgonya", r"batata", r"sargarepa", r"repa", r"petrezselyemgyoker", r"zeller", r"cekla", r"retek", r"torma", r"gyomber", r"paszternak", r"karalabe", r"kartoffel"]),
    ("Zöldség", "Hagyma, fokhagyma", [r"hagyma", r"vöröshagyma", r"voroshagyma", r"lilahagyma", r"fokhagyma", r"ujhagyma", r"metelohagyma", r"zwiebel", r"poreehagyma", r"porehagyma", r"medgyhagyma"]),
    ("Zöldség", "Paradicsom, paprika, uborka", [r"paradicsom(?!szosz|pure|le\b|ivole)", r"koktelparadicsom", r"(?<!piros)(?<!fuszer)paprika(?! ?por| ?krem|s chips)", r"tv paprika", r"kaliforniai", r"kapia", r"uborka", r"kigyouborka", r"chili", r"jalapeno", r"tomate", r"gurke"]),
    ("Zöldség", "Saláta, leveles", [r"salata", r"jegsalata", r"rukkola", r"spenot", r"madarsalata", r"bebi spenot", r"kaposzta", r"kelkaposzta", r"lilakaposzta", r"kinai kel", r"brokkoli", r"karfiol", r"kelbimbo", r"mangold", r"kale"]),
    ("Zöldség", "Egyéb zöldség", [r"cukkini", r"padlizsan", r"tok\b", r"sutotok", r"spargatok", r"kukorica", r"zoldbab", r"zoldborso", r"borso\b", r"bab\b", r"gomba", r"csiperke", r"laskagomba", r"avokado", r"avocado", r"spargel", r"sparga", r"olivabogyo", r"oliva bogyo", r"zoldseg", r"fokhagymas?", r"petrezselyem", r"kapor", r"bazsalikom", r"menta", r"snidling", r"fuszernoveny", r"csira", r"gemuse"]),

    # --- Gyümölcs ---
    ("Gyümölcs", "Déligyümölcs", [r"banan", r"narancs(?!le)", r"mandarin", r"citrom", r"lime", r"grapefruit", r"ananasz", r"mango", r"kiwi", r"granatalma", r"maracuja", r"papaya", r"kokuszdio", r"pomelo", r"clementin", r"klementin", r"datolya", r"fuge", r"banane"]),
    ("Gyümölcs", "Bogyós", [r"eper", r"malna", r"afonya", r"szeder", r"ribizli", r"egres", r"bogyos", r"aronia"]),
    ("Gyümölcs", "Hazai gyümölcs", [r"alma\b", r"almas\b", r"korte", r"szilva\b", r"barack\b", r"oszibarack", r"sargabarack", r"nektarin", r"cseresznye", r"meggy", r"szolo", r"dinnye", r"gorogdinnye", r"sargadinnye", r"birs", r"apfel"]),
    ("Gyümölcs", "Aszalt gyümölcs, olajos mag", [r"aszalt", r"mazsola", r"dio\b", r"diobel", r"(?<!sos )(?<!porkolt )mogyoro(?!krem|vaj)", r"mandula", r"kesudio", r"pisztacia", r"tokmag", r"napraforgomag", r"chia", r"lenmag", r"studentenfutter", r"diakcsemege", r"magkeverek", r"pekandio", r"makadamia"]),
    ("Gyümölcs", "Egyéb gyümölcs", [r"gyumolcs(?!tea|le|joghurt|szorp)", r"obst"]),

    # --- Reggeli, gabona ---
    ("Reggeli, gabona", "Müzli, gabonapehely", [r"muzli", r"musli", r"granola", r"zabpehely", r"zabkasa", r"gabonapehely", r"cornflakes", r"kukoricapehely", r"crunchy", r"porridge", r"zabfalat", r"muzliszelet", r"gabonaszelet", r"pufi", r"puffasztott rizs"]),

    # --- Szósz, kence, fűszer (a tészta/rizs elé: "paradicsomszósz") ---
    ("Szósz, kence, fűszer", "Szósz, öntet", [r"ketchup", r"paradicsomszosz", r"tesztaszosz", r"salataontet", r"pizzaszosz", r"kecsap", r"majonez", r"mustar", r"szosz", r"salsa", r"pesto", r"ontet", r"dresszing", r"bbq szosz", r"szojaszosz", r"chiliszosz", r"tabasco", r"remulad", r"tartar", r"aioli", r"sriracha", r"passata", r"paradicsompure", r"suritett paradicsom", r"sauce"]),
    ("Szósz, kence, fűszer", "Édes kence", [r"lekvar", r"dzsem", r"jam\b", r"mez\b", r"akacmez", r"viragmez", r"nutella", r"mogyorokrem", r"kakaokrem", r"mogyorovaj", r"foldimogyorovaj", r"szirup", r"juharszirup", r"izzito"]),
    ("Szósz, kence, fűszer", "Fűszer", [r"fuszer", r"so\b", r"tengeri so", r"bors\b", r"feketebors", r"orolt bors", r"fuszerpaprika", r"paprikapor", r"oregano", r"kakukkfu", r"rozmaring", r"fahejas?", r"kurkuma", r"curry", r"koriander", r"komeny", r"szerecsendio", r"vegeta", r"leveskocka", r"alaple", r"husleves kocka", r"babérlevel", r"baberlevel", r"pirospaprika", r"gyros fuszer", r"salz", r"pfeffer"]),
    ("Szósz, kence, fűszer", "Ecet, olaj", [r"ecet", r"balzsamecet", r"olaj", r"olivaolaj", r"napraforgoolaj", r"repceolaj", r"kokuszzsir", r"zsir\b", r"sertészsír", r"sertészsir", r"sutospray", r"essig"]),

    # --- Alapvető élelmiszer ---
    ("Alapvető élelmiszer", "Tészta", [r"teszta", r"spagetti", r"spaghetti", r"penne", r"fusilli", r"makaroni", r"farfalle", r"tagliatelle", r"metelt", r"csiga teszta", r"cerna", r"eperlevel", r"tarhonya", r"kuszkusz", r"lasagne lap", r"pasta", r"nudel", r"noodle", r"ramen"]),
    ("Alapvető élelmiszer", "Rizs, gabona", [r"rizs", r"basmati", r"jazmin", r"bulgur", r"quinoa", r"koles", r"hajdina", r"arpagyongy", r"polenta", r"gríz", r"griz", r"reis"]),
    ("Alapvető élelmiszer", "Liszt, cukor, sütés", [r"liszt", r"finomliszt", r"retesliszt", r"cukor", r"porcukor", r"nadcukor", r"kristalycukor", r"vanilias cukor", r"sutopor", r"elesztő", r"eleszto", r"kakaopor", r"zselatin", r"pudingpor", r"zsemlemorzsa", r"panir", r"keményito", r"kemenyito", r"etkezesi keményito", r"edesito", r"xilit", r"eritrit", r"tortadara", r"csokidarabok", r"mehl", r"zucker"]),

    # --- Kávé, tea ---
    ("Kávé, tea", "Kávé", [r"kave", r"kavekapszula", r"(?<!moso)kapszula", r"espresso", r"eszpresszo", r"cappuccino", r"latte", r"nescafe", r"jacobs", r"bellarom", r"crema", r"szemes", r"orolt", r"instant kave", r"kaffee", r"coffee"]),
    ("Kávé, tea", "Tea", [r"tea\b", r"gyumolcstea", r"teafilter", r"filteres", r"teafilter", r"zold tea", r"fekete tea", r"gyumolcstea", r"kamilla", r"borsmenta tea", r"tee\b"]),
    ("Kávé, tea", "Kakaó, forró csoki", [r"kakao(?!s)", r"forro csoki", r"forrocsoki", r"cappy kakao"]),

    # --- Édesség ---
    ("Édesség", "Csokoládé", [r"csoki", r"csokolade", r"tablas", r"milka", r"toblerone", r"kinder", r"twix", r"snickers", r"mars\b", r"bounty", r"kit ?kat", r"m&m", r"duplo", r"balaton", r"boci", r"praline", r"bonbon", r"desszert csoki", r"mogyoros csoki", r"schoko", r"fin carre", r"choco", r"merci", r"raffaello", r"ferrero", r"mikulas", r"nyuszi"]),
    ("Édesség", "Keksz, ostya", [r"keksz", r"ostya", r"napolyi", r"cookie", r"babapiskota", r"piskota", r"hoxa", r"oreo", r"leibniz", r"jo reggelt", r"zabkeksz", r"hoppa", r"messzelato", r"teasutemeny", r"linzer", r"pilotakeksz", r"mézeskalács", r"mezeskalacs", r"gofri", r"wafer", r"waffel", r"keks"]),
    ("Édesség", "Cukorka, gumicukor", [r"cukorka", r"gumicukor", r"haribo", r"nyalóka", r"nyaloka", r"rago", r"ragogumi", r"orbit", r"mentos", r"tic tac", r"drazse", r"zselecukor", r"marcipan", r"halva", r"toffee", r"karamella"]),
    ("Édesség", "Sütemény, torta", [r"torta", r"sutemeny", r"keksztekercs", r"piskotatekercs", r"brownie", r"kremes", r"eclair", r"profiterol", r"makaron", r"sutemeny", r"kuchen"]),
    ("Édesség", "Szelet, desszert", [r"szelet", r"proteinszelet", r"protein bar", r"rudi", r"fitness szelet", r"riegel"]),

    # --- Sós snack ---
    ("Sós snack", "Chips, ropi", [r"chips", r"csipsz", r"ropi", r"ropogtato", r"tortilla chips", r"nachos", r"popcorn", r"pattogatott", r"sos perec", r"kréker", r"kreker", r"crackers?", r"pringles", r"chio", r"lays", r"rudacska", r"snack", r"puffancs", r"chipsy", r"tuc\b", r"sosmogyoro", r"sos mogyoro", r"pörkölt mogyoro", r"porkolt mogyoro", r"pufi sos"]),

    # --- Baba ---
    ("Baba", "Pelenka, babaápolás", [r"pelenka", r"pelus", r"popsitorlo", r"nedves torlo kendo baba", r"baba\b", r"babaetel", r"babaapol", r"lupilu", r"toujours", r"pampers", r"huggies", r"tapszer", r"bebietel", r"bebiital", r"hipp"]),

    # --- Állateledel ---
    ("Állateledel", "Állateledel", [r"kutya", r"macska", r"cica", r"kutyaeledel", r"macskaeledel", r"orlotti", r"coshida", r"whiskas", r"pedigree", r"felix", r"almos", r"macskaalom", r"jutalomfalat", r"rago csont", r"madareledel", r"hal eledel", r"hundefutter", r"katzenfutter", r"pet\b"]),

    # --- Drogéria ---
    ("Drogéria", "Higiénia", [r"wc papir", r"toalettpapir", r"papirzsebkendo", r"zsebkendo", r"papirtorlo", r"konyhai torlo", r"szalveta", r"nedves torlo", r"torlokendo", r"vatta", r"vattakorong", r"fultisztito", r"betet", r"tampon", r"intim", r"cien", r"kozmetikai kendo"]),
    ("Drogéria", "Szépségápolás", [r"sampon", r"balzsam", r"hajbalzsam", r"tusfurdo", r"tusolo", r"szappan", r"folyekony szappan", r"dezodor", r"deo\b", r"izzadsaggatlo", r"testapolo", r"krem\b", r"arckrem", r"kezkrem", r"ajakbalzsam", r"naptej", r"napvedo", r"smink", r"szempillaspiral", r"koromlakk", r"parfum", r"illatszer", r"borotva", r"borotvahab", r"borotvazselé", r"borotvazsele", r"hajfesték", r"hajfestek", r"hajlakk", r"hajzsele", r"habfürdő", r"habfurdo", r"furdoso", r"testradir", r"arclemoso", r"micellas", r"cien"]),
    ("Drogéria", "Fogápolás", [r"fogkrem", r"fogkefe", r"fogselyem", r"szajviz", r"fogkrém", r"elmex", r"colgate", r"signal", r"blend-a-med", r"sensodyne", r"aquafresh"]),
    ("Drogéria", "Gyógyhatású, vitamin", [r"vitamin", r"magnezium", r"pezsgotabletta", r"etrend-kiegeszito", r"tapanyag", r"probiotikum", r"ragtapasz", r"sebtapasz", r"szemcsepp", r"fajdalomcsillapito", r"multivitamin tabl", r"omega"]),

    # --- Háztartás ---
    ("Háztartás", "Mosás", [r"mososzer", r"mosopor", r"mosogel", r"mosokapszula", r"oblito", r"textil", r"folteltavolito", r"mososzer", r"formil", r"ariel", r"persil", r"lenor", r"silan", r"perwoll", r"waschmittel"]),
    ("Háztartás", "Mosogatás", [r"mosogato", r"mosogatoszer", r"mosogatogep", r"mosogatotabletta", r"tabletta mosogato", r"oblitoszer gep", r"regeneralo so", r"jar\b", r"fairy", r"finish", r"w5", r"szivacs", r"suroszivacs", r"mosogatoszivacs", r"dörzsi", r"dorzsi"]),
    ("Háztartás", "Tisztítószer", [r"tisztito", r"tisztitoszer", r"fertotlenito", r"hypo", r"domestos", r"klor", r"vizkooldo", r"ablaktisztito", r"padlotisztito", r"zsiroldo", r"wc gel", r"wc tisztito", r"wc illatosito", r"wc frissito", r"legfrissito", r"illatosito", r"mikroszalas", r"torlokendo haztartasi", r"felmoso", r"partvis", r"seprű", r"sepru", r"szemeteszsak", r"szemetes zsak", r"zsak\b", r"gumikeszty", r"kesztyu"]),
    ("Háztartás", "Konyhai fogyóeszköz", [r"alufolia", r"folia", r"frissentarto", r"sutopapir", r"zacsko", r"uzsonnas zacsko", r"fagyasztotasak", r"gyujto", r"gyufa", r"gyertya", r"teamecses", r"elem\b", r"elemek", r"batteri", r"izzo", r"led izzo", r"papirpohar", r"muanyag poh", r"egyszer haszn", r"szivoszal"]),

    # --- Nonfood (Lidl akciós "középső sor") ---
    ("Nonfood", "Ruházat, cipő", [r"polo", r"pulover", r"pulcsi", r"nadrag", r"farmer", r"leggings", r"zokni", r"harisnya", r"alsonemu", r"boxer", r"melltarto", r"pizsama", r"kabat", r"dzseki", r"mellény", r"melleny", r"ing\b", r"szoknya", r"ruha\b", r"papucs", r"cipo\b", r"sportcipo", r"csizma", r"szandal", r"sapka", r"sal\b", r"kesztyu ", r"esernyo", r"furdonadrag", r"bikini", r"esmara", r"livergy", r"pepperts", r"melegito", r"trikó", r"triko", r"hoodie", r"t-shirt"]),
    ("Nonfood", "Játék, sport, szabadidő", [r"jatek", r"plüss", r"pluss", r"lego", r"kirako", r"puzzle", r"tarsasjatek", r"labda", r"kerekpar", r"bicikli", r"roller", r"joga", r"jogaszonyeg", r"sulyzo", r"sator", r"halozsak", r"uszo", r"playtive", r"kartya", r"zsírkréta", r"zsirkreta", r"szinezo", r"kifesto", r"ceruza", r"toll\b", r"fuzet", r"irószer", r"iroszer", r"ajandek", r"csomagolopapir", r"diszdoboz", r"lufi", r"party", r"konyv\b", r"magazin", r"ujsag", r"matrica"]),
    ("Nonfood", "Konyha, otthon", [r"serpenyo", r"edeny", r"labas", r"fazék", r"fazek", r"kes\b", r"keskeszlet", r"vagodeszka", r"tanyer", r"pohar", r"bogre", r"evoeszkoz", r"tarolodoboz", r"etelhordo", r"termosz", r"kulacs", r"ernesto", r"silvercrest", r"turmix", r"botmixer", r"kenyerpirito", r"vizforralo", r"kavefozo", r"sutoforma", r"tepsi", r"airfryer", r"forrolevegos", r"agynemu", r"parna", r"takaro", r"torolkozo", r"furdolepedo", r"fuggony", r"szonyeg", r"livarno", r"melinera", r"lampa", r"dekor", r"vaza", r"kepkeret", r"diszpárna", r"diszparna", r"ora\b", r"ebresztoora"]),
    ("Nonfood", "Barkács, autó", [r"parkside", r"furo", r"furogep", r"csavar", r"csavarhuzo", r"kalapacs", r"fogo\b", r"szerszam", r"szerszamkeszlet", r"letra", r"festek", r"ecset", r"ragaszto", r"szigetelo", r"kabel", r"hosszabbito", r"elosztó", r"eloszto", r"akkumulator", r"akku", r"auto\b", r"ablakmoso", r"jegoldo", r"fagyallo", r"ultra speed", r"flex", r"csiszolo"]),
    ("Nonfood", "Kert, virág", [r"virag", r"cserepes", r"orchidea", r"csokor", r"tulipan", r"rozsa", r"muskatli", r"ültetőföld", r"ultetofold", r"virágföld", r"viragfold", r"mutragya", r"vetomag", r"palanta", r"locsolo", r"kerti", r"grill\b", r"faszén", r"faszen", r"florabest", r"fuszernoveny cserepes", r"fikusz", r"kaktusz", r"pozsgas"]),
    ("Nonfood", "Elektronika", [r"usb", r"tolto", r"fulhallgato", r"hangszoro", r"kabel usb", r"powerbank", r"egér", r"eger\b", r"billentyuzet", r"mikro sd", r"pendrive", r"elektromos", r"tapegyseg", r"okos", r"smart", r"bluetooth", r"tv\b", r"monitor"]),
]

# Lidl bolti saját márkák, amik semmit nem mondanak a termékről – a kategorizálás előtt eltávolíthatók
BRAND_NOISE = [
    r"pilos", r"milbona", r"chef select", r"deluxe", r"favorina", r"crownfield", r"solevita", r"freeway",
    r"cien", r"w5", r"dentalux", r"bellarom", r"fin carre", r"snack day", r"alesto", r"tastino",
    r"vitasia", r"italiamo", r"eridanous", r"sondey", r"mcennedy", r"baresa", r"kania", r"combino",
    r"golden seafood", r"nixe", r"vemondo", r"realvalley", r"freshona", r"bio organic", r"lidl",
    r"dulano", r"pikok", r"chef", r"gelatelli", r"maribel", r"belbake", r"rivercote", r"envia",
    r"vitafit", r"perlenbacher", r"saskia", r"oaklands", r"crusti croc", r"mister choc", r"ocean sea",
]


def normalize(text: str) -> str:
    """kisbetű, ékezetek nélkül, egyszerűsített szóközök"""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[_*#|]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()


def _compile(pattern: str) -> re.Pattern:
    # A rövid mintákat (pl. "tej", "bor", "sor") szó elejéhez kötjük, a hosszabbak
    # összetett szó belsejében is illeszkedhetnek (pl. "bebispenot", "gyumolcsjoghurt").
    p = _strip_accents(pattern)
    letters = re.sub(r"\\[a-z]|\(\?<?[!=][^)]*\)|[^a-z]", "", p)
    if len(letters) < 6 or p.startswith("(?<"):
        p = r"(?<![a-z0-9])" + p
    return re.compile(p)


_COMPILED = [(cat, sub, [_compile(p) for p in pats]) for cat, sub, pats in RULES]
_BRAND_RE = re.compile(r"(?<![a-z])(" + "|".join(BRAND_NOISE) + r")(?![a-z])")


@lru_cache(maxsize=1)
def load_overrides(path: str = str(Path(__file__).resolve().parent.parent / "data" / "category_overrides.json")) -> tuple[dict, list]:
    exact: dict[str, tuple[str, str]] = {}
    regexes: list[tuple[re.Pattern, tuple[str, str]]] = []
    p = Path(path)
    if not p.exists():
        return exact, regexes
    raw = json.loads(p.read_text(encoding="utf-8"))
    for key, value in raw.items():
        if key.startswith("_"):
            continue
        cat, _, sub = value.partition("/")
        target = (cat.strip(), (sub or cat).strip())
        if key.startswith("regex:"):
            regexes.append((re.compile(normalize(key[6:])), target))
        else:
            exact[normalize(key)] = target
    return exact, regexes


def categorize(name: str) -> tuple[str, str]:
    """(főkategória, alkategória) a terméknév alapján"""
    norm = normalize(name)
    exact, regexes = load_overrides()
    if norm in exact:
        return exact[norm]
    for rx, target in regexes:
        if rx.search(norm):
            return target
    # Először a teljes névvel, aztán a saját márkanevek nélkül próbáljuk
    candidates = [norm]
    stripped = _BRAND_RE.sub(" ", norm).strip()
    if stripped and stripped != norm:
        candidates.insert(0, stripped)
    for text in candidates:
        for cat, sub, patterns in _COMPILED:
            for rx in patterns:
                if rx.search(text):
                    return cat, sub
    return "Egyéb", "Besorolatlan"


def is_food(category: str) -> bool:
    return category not in NON_FOOD and category != "Egyéb"
