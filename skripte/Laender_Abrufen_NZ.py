# -*- coding: utf-8 -*-
"""
Laender_Abrufen_NZ.py - Datenabruf fuer die Laenderanalyse Neuseeland (Stand 2026-12-22, Grundgeruest).

Quellen (am 2026-12-20/21 vom PC und vom GitHub-Server geprueft, ohne Zugangsschluessel):
  - Stats NZ "CSV files for download" (https://www.stats.govt.nz/large-datasets/csv-files-for-download/):
    Die Seite listet die aktuellen Dateien mit Link (Quartal/Monat steht im Dateinamen). Das Skript liest die Seite
    und waehlt die Datei ueber einen Titelanfang (csv_link), damit neue Veroeffentlichungen automatisch gefunden werden.
NICHT erreichbar (auch vom Server): RBNZ, Treasury, MBIE, elections.nz. Stats-NZ-Daten-API braucht Schluessel (Registrierung scheitert).
Jeder Teil ist einzeln abgesichert: faellt eine Quelle aus, bleibt der letzte gute Stand stehen.
Schreibt laender/daten/nz.js (window.NZ_DATEN = {...}).
Aufruf: python -X utf8 Laender_Abrufen_NZ.py [teil ...]   (ohne Teil: alles; LAENDER_DATEN setzt den Zielordner)
"""
import json, os, sys, csv, io, re, time, zipfile, html, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
ZIEL = os.environ.get("LAENDER_DATEN") or os.path.normpath(os.path.join(HIER, "..", "laender", "daten"))
DATEI = os.path.join(ZIEL, "nz.js")
UA = {"User-Agent": "Mozilla/5.0 (JPM-Prozess Laenderanalyse)"}
SNZ = "https://www.stats.govt.nz"
_LISTE = {}


def get_bytes(url, wiederholen=3, timeout=180):
    letzte = None
    for i in range(wiederholen):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except Exception as e:
            letzte = e
            time.sleep(2 + i * 4)
    raise letzte


def csv_liste():
    """{Titel: Link} aller Dateien der Stats-NZ-Seite 'CSV files for download'."""
    if not _LISTE:
        t = html.unescape(get_bytes(SNZ + "/large-datasets/csv-files-for-download/").decode("utf-8", "replace")).replace(chr(92) + "/", "/")
        for m in re.finditer(r'"Title":"([^"]+)".{0,500}?"DocumentLink":"([^"]+)"', t):
            titel = json.loads('"' + m.group(1) + '"')
            _LISTE.setdefault(titel, m.group(2))
    return _LISTE


def csv_link(titelanfang, enthaelt=""):
    """Link der Datei, deren Titel mit titelanfang beginnt und enthaelt (Quartal/Monat im Titel darf wechseln)."""
    for t, l in csv_liste().items():
        if t.startswith(titelanfang) and enthaelt in t:
            return t, SNZ + l
    raise KeyError("Keine Stats-NZ-Datei mit Titelanfang: " + titelanfang)


def csv_zeilen(titelanfang, enthaelt="", innen=None):
    """Liest eine Stats-NZ-CSV (direkt oder in ZIP; innen = Teil des Dateinamens im ZIP). Rueckgabe: (Titel, Zeilen als Dicts)."""
    titel, url = csv_link(titelanfang, enthaelt)
    roh = get_bytes(url, timeout=300)
    if url.lower().endswith(".zip"):
        z = zipfile.ZipFile(io.BytesIO(roh))
        namen = [n for n in z.namelist() if n.lower().endswith(".csv") and (innen is None or innen.lower() in n.lower())]
        roh = z.read(namen[0])
    txt = roh.decode("utf-8-sig", "replace")
    return titel, list(csv.DictReader(io.StringIO(txt)))


def quartal(p):
    """'2026.09' -> '2026-09' (Stats NZ: Periode JJJJ.MM)"""
    return p.replace(".", "-")


def zahl(v):
    try:
        return round(float(v), 4)
    except (TypeError, ValueError):
        return None


# CPI-Gewichte (relative importance je Gruppe, Dezember-2024-Quartal, Ausgaben Jahr bis Juni 2023), statisch.
# Quelle: Stats NZ, "Consumers price index review: 2024", Abschnitte je Gruppe (PDF
# https://www.stats.govt.nz/assets/Methods/Consumers-price-indexes-review-2024/consumers-price-index-review-2024-report.pdf, abgerufen 2026-12-26).
# Neu pruefen, sobald Stats NZ neue Gewichte veroeffentlicht (Gewichte werden bei Basis-Ueberpruefungen erneuert).
CPI_GEWICHTE = {"Food": 18.45, "Alcoholic beverages and tobacco": 5.31, "Clothing and footwear": 4.45,
                "Housing and household utilities": 29.41, "Household contents and services": 3.58, "Health": 3.47,
                "Transport": 14.34, "Communication": 2.69, "Recreation and culture": 9.73, "Education": 1.43,
                "Miscellaneous goods and services": 7.15}


# ---------------- Teil: inflation ----------------
def inflation(alt=None):
    """CPI (Stats NZ, Quartal). 'reihen': Indexreihen Gesamt + 11 Hauptgruppen (Datei 'index numbers');
    'beitrag': Beitrag in Prozentpunkten zur Jahresrate je Position (Infoshare-Datei, letzter Wert, mit Ebene Group/Subgroup/Class);
    'handelbar': Indexreihen handelbar/nicht handelbar (Datei 'tradeables and non-tradeables'). Jahresraten rechnet die Seite aus dem Index."""
    t, zl = csv_zeilen("Consumers price index: ", "index numbers")
    out = {"quelle": t, "reihen": {}, "gewichte": CPI_GEWICHTE,
           "gewichte_quelle": "Stats NZ, Consumers price index review 2024 (relative importance, Dezember-2024-Quartal, Ausgaben Jahr bis Juni 2023)"}
    for r in zl:
        if r["Group"] not in ("CPI All Groups for New Zealand", "CPI Level 1 Groups for New Zealand"):
            continue
        v = zahl(r["Data_value"])
        if v is None or r["Period"] < "1990":
            continue
        out["reihen"].setdefault(r["Series_title_1"], []).append([quartal(r["Period"]), v])
    t2, inf = csv_zeilen("Consumers price index: ", "Infoshare")
    out["quelle_infoshare"] = t2
    bt = {}
    for r in inf:
        if r["Type"] == "Percentage points contribution annual" and r["Group"] in ("Group", "Subgroup", "Class"):
            bt.setdefault((r["Group"], r["Description"]), []).append((r["Period"], zahl(r["Data_Value"])))
    out["beitrag"] = [{"ebene": g, "n": n, "p": max(v)[0].replace(".", "-"), "v": max(v)[1]} for (g, n), v in bt.items()]
    t3, th = csv_zeilen("Consumers price index: ", "tradeables")
    out["quelle_handelbar"] = t3
    hb = {}
    for r in th:
        if r["Group"] == "CPI All Groups for New Zealand" or r["Series_title_1"] in ("Tradable All Groups", "Non-Tradable All Groups"):
            v = zahl(r["Data_value"])
            if v is not None and r["Period"] >= "1990":
                hb.setdefault(r["Series_title_1"], []).append([quartal(r["Period"]), v])
    out["handelbar"] = hb
    return out


# ---------------- Hilfen: FRED ----------------
def fred(serie, ab="1990-01-01"):
    """FRED-Reihe [[Datum, Wert]] (Schluessel aus Umgebungsvariable FRED_API_KEY oder lokaler Zugangsdatei)."""
    key = os.environ.get("FRED_API_KEY")
    if not key:
        pfad = os.path.normpath(os.path.join(HIER, "..", "..", "05_Dashboard", "02_Datenskripte", "zugangsdaten.txt"))
        key = re.search(r"FRED_API_KEY=(\S+)", open(pfad, encoding="utf-8").read()).group(1)
    d = json.loads(get_bytes("https://api.stlouisfed.org/fred/series/observations?series_id=%s&api_key=%s&file_type=json&observation_start=%s" % (serie, key, ab)).decode("utf-8"))
    return [[o["date"][:7] if len(o["date"]) == 10 else o["date"], float(o["value"])] for o in d["observations"] if o["value"] not in (".", "")]


def jmq(q):
    """'2026Q3' -> '2026-09'"""
    return q[:4] + "-" + {"1": "03", "2": "06", "3": "09", "4": "12"}[q[5]]


# ---------------- Teil: wirtschaft ----------------
def sne_reihe(zeilen, gruppe, t1, t2=None, t3=None, prefix="SNEQ"):
    out = []
    for r in zeilen:
        if r["Group"] == gruppe and r["Series_title_1"] == t1 and (t2 is None or r["Series_title_2"] == t2) and (t3 is None or r["Series_title_3"] == t3) and r["Series_reference"].startswith(prefix):
            v = zahl(r["Data_value"])
            if v is not None:
                out.append([quartal(r["Period"]), v])
    return sorted(out)


def wirtschaft(alt=None):
    out = {}
    t, z = csv_zeilen("Gross domestic product: ", "September 2026 quarter")
    out["quelle"] = t
    out["bip_real"] = sne_reihe(z, "Series, GDP(P), Chain volume, Seasonally adjusted, Total", "Gross Domestic Product - production measure", "")
    G = "Series, GDP(E), Nominal, Actual, Total"
    out["ausgaben"] = {
        "bip": [x for x in sne_reihe(z, G, "Gross Domestic Product - expenditure measure", "Total All Institutional Sectors") ][-0:],
        "konsum": sne_reihe(z, G, "Final Consumption Expenditure", "Total All Institutional Sectors"),
        "investitionen": sne_reihe(z, G, "Gross Fixed Capital Formation", "Total All Institutional Sectors"),
        "lager": sne_reihe(z, G, "Changes in Inventories", "Total All Institutional Sectors"),
        "exporte": sne_reihe(z, "Series, External account, Nominal, Actual, Total", "Exports of Goods and Services"),
        "importe": sne_reihe(z, "Series, External account, Nominal, Actual, Total", "Imports of Goods and Services")}
    # Quartalsreihen (SNEQ) sind die mit Periode im Quartalsabstand: nur Zeilen der Quartalsreihen behalten
    for k, v in out["ausgaben"].items():
        out["ausgaben"][k] = [p for p in v if p[0][5:7] in ("03", "06", "09", "12")]
    # Preisbereinigte Verwendung (Kettenvolumen, saisonbereinigt) fuer die Beitraege zum BIP-Wachstum
    CH = "Series, GDP(E), Chain volume, Seasonally adjusted, Total"
    FCE = "Series, GDP(E), Chain volume, SA, Institutional sector, FCE"
    SO = "Series, GDP(E), Chain volume, Seasonally adjusted, Sector of ownership"
    EX = "Series, External account, Chain volume, Seasonally adjusted, Total"
    out["real"] = {
        "bip": sne_reihe(z, CH, "Gross Domestic Product - expenditure measure", ""),
        "lager": sne_reihe(z, CH, "Changes in Inventories", ""),
        "konsum_h": sne_reihe(z, FCE, "Final Consumption Expenditure", "Private Non Profit Organisations and Households Combined"),
        "konsum_staat": sne_reihe(z, FCE, "Final Consumption Expenditure", "General Government"),
        "invest_priv": sne_reihe(z, SO, "Gross Fixed Capital Formation", "Total Market and Non-Market", "Private"),
        "invest_oeff": sne_reihe(z, SO, "Gross Fixed Capital Formation", "Total Market and Non-Market", "General Government"),
        "export": sne_reihe(z, EX, "Exports of Goods and Services"),
        "import": sne_reihe(z, EX, "Imports of Goods and Services")}
    t2, v = csv_zeilen("Gross domestic product: ", "visualisation")
    q_max = max(r["Quarter"] for r in v)
    ind = {}
    for r in v:
        if r["Level"] in ("High level industry groups", "Industry aggregates"):
            e = ind.setdefault(r["Description"], {"ebene": r["Level"], "r": [], "w": None})
            a = zahl(r["Amount"])
            if a is not None:
                e["r"].append([jmq(r["Quarter"]), a])
            if r["Quarter"] == q_max:
                e["w"] = zahl(r["Weight"])
    for e in ind.values():
        e["r"].sort()
    out["branchen"] = ind
    out["branchen_quartal"] = jmq(q_max)
    out["branchen_quelle"] = t2
    # Regionen: BIP und BIP je Person (jaehrlich bis Maerz 2025)
    t3, rg = csv_zeilen("Regional gross domestic product: ", "")
    regs = {}
    for r in rg:
        t1 = r["Series_title_2"]
        if r["Group"] == "Gross domestic product, by region and industry" and r["Series_title_3"] == "Gross Domestic Product":
            regs.setdefault(t1, {})["bip"] = regs.get(t1, {}).get("bip", []) + [[r["Period"][:4], zahl(r["Data_value"])]]
        if r["Group"] == "Gross domestic product per person, by region":
            regs.setdefault(t1, {})["je_person"] = regs.get(t1, {}).get("je_person", []) + [[r["Period"][:4], zahl(r["Data_value"])]]
    out["regionen"] = {k: {kk: sorted(x for x in vv if x[1] is not None) for kk, vv in d.items()} for k, d in regs.items()}
    out["regionen_quelle"] = t3
    # Produktivitaet (jaehrlich, Messbereich)
    t4, pr = csv_zeilen("Productivity statistics: ", "")
    out["produktivitaet"] = {"quelle": t4}
    for r in pr:
        if r["Group"] == "Productivity Indexes (ANZSIC06)" and r["Series_title_1"].startswith("Annual percentage change, labour product"):
            out["produktivitaet"].setdefault("arbeit_jahresrate", []).append([r["Period"][:4], zahl(r["Data_value"])])
    for k in list(out["produktivitaet"]):
        if isinstance(out["produktivitaet"][k], list):
            out["produktivitaet"][k] = sorted(x for x in out["produktivitaet"][k] if x[1] is not None)
    # NZD (FRED) und Milchexporte (Stats NZ Overseas trade indexes)
    try:
        out["nzd_usd"] = fred("EXUSNZ")
    except Exception as e:
        print("  NZD (FRED) uebersprungen:", repr(e)[:100])
        out["nzd_usd"] = (alt or {}).get("nzd_usd")
    try:
        t5, ot = csv_zeilen("Overseas trade indexes: ", "")
        out["milch_quelle"] = t5
        out["milch"] = {}
        for nm, key in (("DAIRY AND CASEIN PRODUCTS", "milchprodukte"), ("WHOLE MILK POWDER", "vollmilchpulver"), ("ALL PASTORAL AND DAIRY PRODUCTS", "weide_milch")):
            refs = {}
            for r in ot:
                if r["Series_title_2"] == nm and r["Group"] == "Export volume indexes and values - analytical" and r["Series_title_1"].startswith("Value") and zahl(r["Data_value"]) is not None:
                    refs.setdefault(r["Series_reference"], []).append([quartal(r["Period"]), zahl(r["Data_value"])])
            # Quartalsreihe = Reihe mit den meisten Punkten (die Datei enthaelt daneben Jahresreihen mit Periode Juni)
            out["milch"][key] = sorted(max(refs.values(), key=len)) if refs else []
    except Exception as e:
        print("  Milchexporte uebersprungen:", repr(e)[:100])
        out["milch"] = (alt or {}).get("milch")
    return out


# ---------------- Teil: handel ----------------
MFAT = "https://www.mfat.govt.nz"


def mfat_abkommen():
    """Liste der Freihandelsabkommen von der MFAT-Seite (in Kraft / abgeschlossen, nicht in Kraft / in Verhandlung): [[Name, Link]]"""
    res = {}
    for schluessel, seite in (("in_kraft", "free-trade-agreements-in-force"), ("abgeschlossen", "free-trade-agreements-concluded-but-not-in-force"), ("verhandlung", "free-trade-agreements-under-negotiation")):
        t = get_bytes(MFAT + "/en/trade/free-trade-agreements/" + seite).decode("utf-8", "replace")
        out, gesehen = [], set()
        for m in re.finditer(r'<a[^>]+href="(/en/trade/free-trade-agreements/' + seite + r'/[^"/]+)"[^>]*>(.*?)</a>', t, re.S):
            name = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(2)))).strip()
            if name and m.group(1) not in gesehen:
                gesehen.add(m.group(1))
                out.append([name, MFAT + m.group(1)])
        res[schluessel] = out
    return res


def handel(alt=None):
    out = {}
    t, u = csv_link("International trade: ", "")
    z = zipfile.ZipFile(io.BytesIO(get_bytes(u, timeout=600)))
    laender = {r["country_code"]: r["country_label"] for r in csv.DictReader(io.StringIO(z.read("country_classification.csv").decode("utf-8-sig")))}
    agg = {}
    tot_d = {}   # Gesamtwert der Dienste je Konto und Quartal (Zeile TOT der Datei)
    hs2 = {}   # (Konto, HS2-Kapitel, Land, Quartal) -> Wert (nur Waren)
    hs4 = {}   # (Konto, HS4-Position, Quartal) -> Wert, alle Laender zusammen
    with z.open("output_csv_full.csv") as f:
        for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            if r["time_ref"] < "201906":
                continue
            if r["product_type"] == "Goods" and r["code"] not in ("00", "XX") and not r["country_code"].startswith(("TOT", "BoP")) and zahl(r["value"]) is not None:
                if len(r["code"]) == 2:
                    kk = (r["account"], r["code"], r["country_code"], r["time_ref"])
                    hs2[kk] = hs2.get(kk, 0.0) + zahl(r["value"])
                elif len(r["code"]) == 4 and r["time_ref"] >= "202409":
                    kk = (r["account"], r["code"], r["time_ref"])
                    hs4[kk] = hs4.get(kk, 0.0) + zahl(r["value"])
            if (r["product_type"] == "Goods" and r["code"] == "00") or (r["product_type"] == "Services" and r["code"] == "A12"):
                art = "waren" if r["product_type"] == "Goods" else "dienste"
                if r["country_code"] == "TOT":
                    # Gesamtzeile der Dienste (die Datei fuehrt neben den Laendern eine Zeile "TOT"; sie darf nicht zu den Laendern addiert werden)
                    tot_d[(r["account"], r["time_ref"])] = tot_d.get((r["account"], r["time_ref"]), 0.0) + (zahl(r["value"]) or 0.0)
                    continue
                if r["country_code"].startswith("BoP"):
                    continue
                k = (r["account"], art, r["country_code"], r["time_ref"])
                agg[k] = agg.get(k, 0.0) + (zahl(r["value"]) or 0.0)
    out["quelle"] = t
    qs = sorted({k[3] for k in agg})
    out["quartale"] = [q[:4] + "-" + q[4:] for q in qs]
    # Summen je Quartal
    out["summe"] = {}
    for konto in ("Exports", "Imports"):
        for art in ("waren", "dienste"):
            out["summe"][konto.lower() + "_" + art] = [[q[:4] + "-" + q[4:], round(sum(v for k, v in agg.items() if k[0] == konto and k[1] == art and k[3] == q))] for q in qs]
    # Dienste: offizielle Gesamtzeile statt Summe der Laender (enthaelt auch nicht zugeordnete Posten)
    for konto in ("Exports", "Imports"):
        L = [[q[:4] + "-" + q[4:], round(tot_d[(konto, q)])] for q in qs if (konto, q) in tot_d]
        if L:
            out["summe"][konto.lower() + "_dienste"] = L
    # Partner: Summe der letzten vier Quartale, dazu Quartalsreihen der wichtigsten
    letzte4 = qs[-4:]
    partner = {}
    for (konto, art, land, q), v in agg.items():
        d = partner.setdefault(land, {"name": laender.get(land, land), "exporte_waren": 0, "importe_waren": 0, "exporte_dienste": 0, "importe_dienste": 0, "reihe": {}})
        if q in letzte4:
            d[{"Exports": "exporte", "Imports": "importe"}[konto] + "_" + art] += v
        if art == "waren":
            d["reihe"].setdefault(konto.lower(), {})[q[:4] + "-" + q[4:]] = v
    top = sorted(partner, key=lambda c: -(partner[c]["exporte_waren"] + partner[c]["importe_waren"]))[:15]
    out["partner"] = {c: {"name": partner[c]["name"], "exporte_waren": round(partner[c]["exporte_waren"]), "importe_waren": round(partner[c]["importe_waren"]),
                           "exporte_dienste": round(partner[c]["exporte_dienste"]), "importe_dienste": round(partner[c]["importe_dienste"]),
                           "reihe_exporte": sorted([k, round(v)] for k, v in partner[c]["reihe"].get("exports", {}).items()),
                           "reihe_importe": sorted([k, round(v)] for k, v in partner[c]["reihe"].get("imports", {}).items())} for c in top}
    out["letzte4"] = [q[:4] + "-" + q[4:] for q in letzte4]
    # Warenarten nach HS-Kapitel (2-stellig) und HS-Position (4-stellig), Exporte und Importe (Stats NZ, International trade)
    kl = list(csv.DictReader(io.StringIO(z.read("goods_classification.csv").decode("utf-8-sig"))))
    n2 = {r["NZHSC_Level_1_Code_HS2"]: r["NZHSC_Level_1"] for r in kl}
    n4 = {r["NZHSC_Level_2_Code_HS4"]: r["NZHSC_Level_2"] for r in kl}
    vj4 = qs[-8:-4]
    prod = {"quelle": t, "letzte4": out["letzte4"], "vorher4": [q[:4] + "-" + q[4:] for q in vj4]}
    for konto, key in (("Exports", "exporte"), ("Imports", "importe")):
        kap = {}
        for (k, c, land, q), v in hs2.items():
            if k == konto:
                d = kap.setdefault(c, {"v": 0.0, "vj": 0.0, "r": {}, "land": {}})
                d["r"][q] = d["r"].get(q, 0.0) + v
                if q in letzte4:
                    d["v"] += v
                    d["land"][land] = d["land"].get(land, 0.0) + v
                elif q in vj4:
                    d["vj"] += v
        top = sorted(kap, key=lambda c: -kap[c]["v"])[:25]
        gesamt = sum(d["v"] for d in kap.values())
        prod[key] = {"gesamt_kapitel": round(gesamt), "kapitel": [{"c": c, "n": n2.get(c, c), "v": round(kap[c]["v"]), "vj": round(kap[c]["vj"]),
                     "r": sorted([q[:4] + "-" + q[4:], round(v)] for q, v in kap[c]["r"].items()),
                     "land": [[lc, round(lv)] for lc, lv in sorted(kap[c]["land"].items(), key=lambda x: -x[1])[:6]]} for c in top]}
        pos = {}
        for (k, c, q), v in hs4.items():
            if k == konto and q in letzte4:
                pos[c] = pos.get(c, 0.0) + v
        prod[key]["positionen"] = [{"c": c, "n": n4.get(c, c), "k": next((x for x in n2 if c.startswith(x)), ""), "v": round(v)} for c, v in sorted(pos.items(), key=lambda x: -x[1])[:20]]
    out["produkte"] = prod
    out["laender_namen"] = {c: laender.get(c, c) for c in {l for d in prod["exporte"]["kapitel"] + prod["importe"]["kapitel"] for l, _ in d["land"]}}
    # Warengruppen (Exportwerte, Stats NZ Overseas trade indexes)
    t2, ot = csv_zeilen("Overseas trade indexes: ", "")
    out["warengruppen_quelle"] = t2
    G = {"DAIRY AND CASEIN PRODUCTS": "Milchprodukte und Kasein", "MEAT, WOOL AND BY-PRODUCTS": "Fleisch, Wolle und Nebenprodukte", "FORESTRY PRODUCTS": "Forstprodukte",
         "FRUIT AND VEGETABLES (FRESH OR PREPARED)": "Obst und Gemüse", "FISH AND FISH PREPARATIONS": "Fisch", "ALCOHOLIC BEVERAGES": "Alkoholische Getränke",
         "MACHINERY AND TRANSPORT EQUIPMENT": "Maschinen und Fahrzeuge", "ALUMINIUM": "Aluminium", "IRON AND STEEL": "Eisen und Stahl", "TOTAL EXPORTS": "Exporte insgesamt"}
    out["warengruppen"] = {}
    for nm, de in G.items():
        refs = {}
        for r in ot:
            if r["Series_title_2"] == nm and r["Group"] == "Export volume indexes and values - analytical" and r["Series_title_1"].startswith("Value") and zahl(r["Data_value"]) is not None:
                refs.setdefault(r["Series_reference"], []).append([quartal(r["Period"]), zahl(r["Data_value"])])
        if refs:
            out["warengruppen"][nm] = {"de": de, "r": sorted(max(refs.values(), key=len))}
    try:
        out["milchpreis"] = gdt()
    except Exception as e:
        print("  GDT uebersprungen:", repr(e)[:100])
        out["milchpreis"] = (alt or {}).get("milchpreis")
    try:
        out["abkommen"] = mfat_abkommen()
    except Exception as e:
        print("  MFAT uebersprungen:", repr(e)[:100])
        out["abkommen"] = (alt or {}).get("abkommen")
    return out



# ---------------- Hilfen: xlsx ohne Zusatzpakete, Figure.NZ, GDT, GeoNet ----------------
def xlsx_blatt(daten, blattname):
    """Liest ein Tabellenblatt einer xlsx-Datei (nur Standardbibliothek) -> Liste von Zeilen (Text, Zahl oder None)."""
    import xml.etree.ElementTree as ET
    z = zipfile.ZipFile(io.BytesIO(daten))
    M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rid = next(x.get(R + "id") for x in wb.find(M + "sheets") if x.get("name") == blattname)
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    ziel = next(r.get("Target") for r in rels if r.get("Id") == rid)
    pfad = ziel.lstrip("/") if ziel.startswith("/") else "xl/" + ziel
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(M + "si"):
            ss.append("".join(t.text or "" for t in si.iter(M + "t")))
    zeilen = []
    for _, e in ET.iterparse(z.open(pfad)):
        if e.tag == M + "row":
            zl = []
            for c in e.findall(M + "c"):
                col = re.match(r"[A-Z]+", c.get("r")).group(0)
                idx = 0
                for ch in col:
                    idx = idx * 26 + ord(ch) - 64
                while len(zl) < idx - 1:
                    zl.append(None)
                v = c.find(M + "v")
                if v is None:
                    zl.append(None)
                elif c.get("t") == "s":
                    zl.append(ss[int(v.text)])
                elif c.get("t") in ("str", "inlineStr"):
                    zl.append(v.text)
                else:
                    try:
                        zl.append(float(v.text))
                    except Exception:
                        zl.append(v.text)
            zeilen.append(zl)
            e.clear()
    return zeilen


def figure_tabelle(chart_id, schluessel):
    """Liest die Werte eines Figure.NZ-Diagramms (Anbieter: Tenancy Services/MBIE, Mietkautionsdaten) aus der Diagrammseite. Rueckgabe {monat:'2026-09', werte:{Name: Wert}}."""
    t = html.unescape(get_bytes("https://figure.nz/chart/" + chart_id, timeout=90).decode("utf-8", "replace"))
    if "This chart has been replaced" in t:
        raise ValueError("Figure.NZ-Diagramm " + chart_id + " wurde ersetzt")
    werte, monat = {}, None
    for m in re.finditer(r'\{"value":([0-9.]+),[^{}]*?"' + schluessel + r'":"([^"]+)"[^{}]*?"Month":"([^"]+)"', t):
        werte[m.group(2)] = float(m.group(1))
        monat = m.group(3)
    if not werte:
        raise ValueError("Figure.NZ-Diagramm " + chart_id + ": keine Werte gefunden")
    mo = {n: i + 1 for i, n in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"])}
    a, b = monat.split()
    return {"monat": "%s-%02d" % (b, mo[a]), "werte": werte}


def gdt():
    """Ergebnisse der Global Dairy Trade Auktion (oeffentliche JSON-Dateien der GDT-Webseite): letztes Ereignis, Produktgruppen, Preisindex der letzten zehn Jahre, Vollmilchpulver."""
    B = "https://s3.amazonaws.com/www-production.globaldairytrade.info/results"
    def j(u):
        return json.loads(get_bytes(u, timeout=60).decode("utf-8"))
    eid = j(B + "/latest.json")["latestEvent"]
    ev = j(B + "/%s/event_summary.json" % eid)["EventSummary"]
    pg = j(B + "/%s/product_groups_summary.json" % eid)["ProductGroups"]["ProductGroupResult"]
    if isinstance(pg, dict):
        pg = [pg]
    idx = j(B + "/%s/price_indices_ten_years.json" % eid)["PriceIndicesTenYears"]["Events"]["EventDetails"]
    wmp = j(B + "/%s/product_group_winning_prices_5_years_WMP.json" % eid)["ProductGroup"]["Events"]["Event"]
    def dat(x):
        import datetime
        for f in ("%B %d, %Y %H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
            try:
                return datetime.datetime.strptime(x, f).strftime("%Y-%m-%d")
            except Exception:
                pass
        return x[:10]
    zahl2 = lambda v: float(v) if v not in ("", None) else None
    return {"quelle": "Global Dairy Trade (globaldairytrade.info), oeffentliche Ergebnisdateien", "link": "https://www.globaldairytrade.info/en/product-results",
            "ereignis": {"nr": int(float(ev["EventNumber"])), "datum": dat(ev["EventDate"]), "indexaenderung": zahl2(ev.get("ChangeInPriceIndex")), "durchschnittspreis_usd_t": zahl2(ev.get("AveragePublishedPrice")),
                         "menge_t": zahl2(ev.get("QuantitySold")), "bieter_teilnehmend": zahl2(ev.get("ParticipatingBidders")), "bieter_gewinnend": zahl2(ev.get("WinningBidders"))},
            "produkte": [{"code": x["ProductGroupCode"], "name": x["ProductGroupName"], "aenderung": zahl2(x.get("PriceIndexPercentageChange")), "preis_usd_t": zahl2(x.get("AveragePublishedPrice")),
                          "menge_12m_t": zahl2(x.get("TwelveMonthQtySold")), "anteil_12m": zahl2(x.get("ProductGroup12MSalesSplit"))} for x in pg],
            "index": [[dat(x["EventDate"]), zahl2(x["PriceIndex"])] for x in idx if x.get("PriceIndex")],
            "wmp": [[dat(x["EventDate"]), zahl2(x["AveragePublishedPrice"])] for x in wmp if x.get("AveragePublishedPrice")]}


def erdbeben():
    """Erdbeben laut GeoNet (GNS Science): gespuerte Beben (MMI ab 3, letzte 100), staerker gespuerte (MMI ab 5), Zaehlung nach Staerke fuer 7 Tage, 28 Tage und 365 Tage."""
    import datetime
    def api(pfad, accept):
        return json.loads(urllib.request.urlopen(urllib.request.Request("https://api.geonet.org.nz/" + pfad, headers={"Accept": accept, **UA}), timeout=60).read().decode("utf-8"))
    def liste(mmi):
        out = []
        for f in api("quake?MMI=%d" % mmi, "application/vnd.geo+json;version=2")["features"]:
            p = f["properties"]
            if p.get("quality") == "deleted":
                continue
            out.append([round(f["geometry"]["coordinates"][0], 3), round(f["geometry"]["coordinates"][1], 3), round(p["magnitude"], 1), round(p["depth"]), p["mmi"], p["time"][:16], p["locality"]])
        return out
    st = api("quake/stats", "application/json")
    return {"stand": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "gespuert": liste(3), "stark": liste(5), "zaehlung": st.get("magnitudeCount"), "rate_pro_tag": (st.get("rate") or {}).get("perDay"),
            "quelle": "GeoNet (GNS Science, Earthquake Commission und LINZ), API api.geonet.org.nz", "link": "https://www.geonet.org.nz/earthquake"}


# ---------------- Teil: verbraucher ----------------
def verbraucher(alt=None):
    out = {}
    t, z = csv_zeilen("Electronic card transactions: ", "")
    out["quelle_karten"] = t
    ECT = {}
    for r in z:
        v = zahl(r["Data_value"])
        if v is None or r["UNITS"] != "Dollars":
            continue
        if r["Group"].startswith("Total values") and r["Series_title_2"] in ("RTS total industries", "RTS core industries", "Total", "Credit", "Debit"):
            ECT.setdefault(("gesamt", r["Series_title_1"], r["Series_title_2"]), []).append([quartal(r["Period"]), v])
        elif r["Group"].startswith("Values - Electronic card transactions A/S/T by industry group"):
            ECT.setdefault(("kategorie", r["Series_title_1"], r["Series_title_2"]), []).append([quartal(r["Period"]), v])
    out["karten"] = {"|".join(k): sorted(v) for k, v in ECT.items() if k[1] in ("Actual", "Seasonally adjusted")}
    t2, z2 = csv_zeilen("Retail trade survey: ", "")
    out["quelle_handel"] = t2
    ind, reg = {}, {}
    for r in z2:
        v = zahl(r["Data_value"])
        if v is None or r["UNITS"] != "Dollars" or r["Series_title_3"] != "Current" or r["Series_title_4"] != "Actual":
            continue
        if r["Group"].startswith("Sales and stocks by industry") and r["Series_title_2"].startswith("Sales"):
            ind.setdefault(r["Series_title_1"], []).append([quartal(r["Period"]), v])
        elif r["Group"].startswith("Sales by region") and r["Series_title_1"] == "All industries total":
            reg.setdefault(r["Series_title_2"], []).append([quartal(r["Period"]), v])
    out["handel_branchen"] = {k: sorted(v) for k, v in ind.items()}
    out["handel_regionen"] = {k: sorted(v) for k, v in reg.items()}
    try:
        t3, sz = csv_zeilen("National accounts (income, saving, assets, and liabilities): ", "institutional sector accounts")
        out["quelle_haushalte"] = t3
        hh = {}
        for r in sz:
            if r["Sector"] != "5" or zahl(r["value"]) is None:
                continue
            if r["seasonality"] == "S" and r["Transaction_Label"] in ("Net disposable income", "Net saving", "Final consumption expenditure"):
                hh.setdefault("fluss|" + r["Transaction_Label"], []).append([quartal(r["period"]), zahl(r["value"])])
            if r["seasonality"] == "A" and r["SNA_Account"] == "Balance sheet" and r["Transaction_Label"] == "Closing balance sheet":
                hh.setdefault("bilanz|" + r["Asset_type_label"], []).append([quartal(r["period"]), zahl(r["value"])])
        out["haushalte"] = {k: sorted({x[0]: x for x in v}.values()) for k, v in hh.items()}
        out["haushalte_status"] = sorted({r["Status"] for r in sz if r["Sector"] == "5"})
    except Exception as e:
        print("  Haushaltskonten uebersprungen:", repr(e)[:100])
        out["haushalte"] = (alt or {}).get("haushalte")
    for name, fn in (("ausgaben", hes_ausgaben), ("einkommen", hh_einkommen), ("vermoegen_umfrage", hh_vermoegen), ("bevoelkerung", bevoelkerung_regionen)):
        try:
            out[name] = fn()
        except Exception as e:
            print("  " + name + " uebersprungen:", repr(e)[:120])
            out[name] = (alt or {}).get(name)
    return out


def zip_aus_liste(titel):
    t, u = csv_link(titel, "")
    return t, zipfile.ZipFile(io.BytesIO(get_bytes(u, timeout=400)))


def hes_ausgaben():
    """Durchschnittliche woechentliche Haushaltsausgaben nach Gruppe und Untergruppe (Stats NZ, Household expenditure statistics, Jahre bis Juni 2019 und 2023)."""
    t, z = zip_aus_liste("Household expenditure statistics: ")
    f = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
    rows = list(csv.DictReader(io.StringIO(z.read(f).decode("utf-8-sig"))))
    out = {"quelle": t, "jahre": ["2019", "2023"], "gruppen": {}, "untergruppen": {}, "regionen": {}}
    for r in rows:
        if r["MsCode"] != "M001" or r["Year"] not in ("2019", "2023"):
            continue
        v = zahl(r["Estimate"].strip())
        if v is None:
            continue
        c = r["HECCode"]
        if r["Table"] == "T1" and r["CatCode"] == "C000A":
            if len(c) == 2:
                out["gruppen"].setdefault(c, {})[r["Year"]] = v
            elif len(c) == 4:
                out["untergruppen"].setdefault(c, {})[r["Year"]] = v
        elif r["Table"] == "T2" and r["Year"] == "2023" and len(c) == 2:
            out["regionen"].setdefault(r["CatCode"], {})[c] = v
    return out


def hh_einkommen():
    """Einkommensquellen der Haushalte (Stats NZ, Household income and housing-cost statistics, Tabelle 6: durchschnittliches Jahreseinkommen je Haushalt)."""
    t, z = zip_aus_liste("Household income and housing-cost statistics: ")
    rows = list(csv.DictReader(io.StringIO(z.read("Table 6.csv").decode("utf-8-sig"))))
    out = {"quelle": t, "reihen": {}}
    for r in rows:
        if r["MsCode"] == "M001" and zahl(r["Estimate"]) is not None and r["Flag"].strip() != "NA":
            out["reihen"].setdefault(r["IncCode"], []).append([r["Year"], zahl(r["Estimate"])])
    out["namen"] = {"V001": "Wages and salaries", "V002": "Self-employment", "V003": "Investments", "V004": "New Zealand Superannuation and Veteran's pension",
                    "V005": "Other government benefits", "V006": "Other regular sources", "V007": "Total gross income", "V008": "Tax payable", "V009": "Total disposable income", "V010": "Irregular income"}
    return out


def hh_vermoegen():
    """Vermoegen und Schulden der Haushalte nach Art (Stats NZ, Household net worth statistics, Tabelle 1.01: Gesamtwerte, Mio. NZD)."""
    t, u = csv_link("Household net worth statistics: ", "CSV")
    # der Link mit "dictionary" im Titel ist die Beschreibung, nicht die Daten
    for tt, ll in csv_liste().items():
        if tt.startswith("Household net worth statistics: ") and "dictionary" not in tt:
            t, u = tt, SNZ + ll
    rows = list(csv.DictReader(io.StringIO(get_bytes(u, timeout=300).decode("utf-8-sig"))))
    out = {"quelle": t, "gesamt": {}, "median": {}, "quintil": {}}
    for r in rows:
        v = zahl(r["Estimate"])
        if v is None:
            continue
        if r["Table"] == "T1.01" and (r.get("DemCode") or r.get("Demcode")) == "DEM99":
            if r["EstCode"] == "E5":
                out["gesamt"].setdefault(r["AsCode"], []).append([r["Year"], v])
            elif r["EstCode"] == "E1":
                out["median"].setdefault(r["AsCode"], []).append([r["Year"], v])
        elif r["Table"] == "T2.03" and r["Year"] == "2024" and r["AsCode"] in ("W299", "W399", "W400"):
            out["quintil"].setdefault(r["AsCode"], {})[(r.get("DemCode") or r.get("Demcode"))] = v
    out["einheit"] = "Gesamtwerte in Mio. NZD, Medianwerte in NZD je Haushalt (Jahre bis 30. Juni 2015, 2018, 2021, 2024)"
    return out


def bevoelkerung_2021():
    """Einwohner je Region und Gebietskoerperschaft sowie breite Altersgruppen (Stats NZ, Subnational population estimates, Stand 30. Juni 2021)."""
    t, z = zip_aus_liste("Subnational population estimates: ")
    tab = list(csv.DictReader(io.StringIO(z.read("snpe-at30june21-population-table.csv").decode("utf-8-sig"))))
    alt_g = list(csv.DictReader(io.StringIO(z.read("snpe-at30june21-population-by-broad-age-group.csv").decode("utf-8-sig"))))
    out = {"quelle": t, "stand": "2021-06-30", "regionen": {}, "gebiete": {}}
    for r in tab:
        n = r["name"]
        if n.endswith(" region") or n in ("New Zealand", "North Island regions", "South Island regions"):
            out["regionen"][n] = {"erp": [zahl(r["erp18"]), zahl(r["erp19"]), zahl(r["erp20"]), zahl(r["erp21"])], "chg": zahl(r["chg2021per"])}
        elif (n.endswith(" city") or n.endswith(" district")) and "local board" not in n:
            out["gebiete"][n] = {"erp21": zahl(r["erp21"]), "chg": zahl(r["chg2021per"])}
        elif n == "Auckland":
            out["gebiete"]["Auckland"] = {"erp21": zahl(r["erp21"]), "chg": zahl(r["chg2021per"])}
    out["alter"] = {}
    for r in alt_g:
        if r["year"] == "2021" and (r["name"].endswith(" region") or r["name"] == "New Zealand"):
            out["alter"][r["name"]] = {"a0014": zahl(r["a0014"]), "a1539": zahl(r["a1539"]), "a4064": zahl(r["a4064"]), "a6500": zahl(r["a6500"]), "median": zahl(r["medage"])}
    return out


# ---------------- Teil: immobilien ----------------
def immobilien(alt=None):
    out = {}
    # Hauspreise (BIS ueber FRED, Index, Quartal)
    for key, serie in (("preis_nominal", "QNZN628BIS"), ("preis_real", "QNZR628BIS")):
        try:
            out[key] = fred(serie)
        except Exception as e:
            print("  FRED", serie, "uebersprungen:", repr(e)[:80])
            out[key] = (alt or {}).get(key)
    # Mieten (CPI monatlich, Stats NZ Selected price indexes)
    t, z = csv_zeilen("Selected price indexes: ", "")
    out["quelle_mieten"] = t
    mi = {}
    for r in z:
        if r["Group"] in ("CPI Monthly Rents (National)", "CPI Monthly Rents (Broad Regions)") and r["Series_title_2"].startswith("Actual rentals"):
            v = zahl(r["Data_value"])
            if v is not None:
                mi.setdefault(r["Series_title_1"], {})[quartal(r["Period"])] = v
    out["mieten"] = {k: sorted([p, v] for p, v in d.items()) for k, d in mi.items()}
    # Baugenehmigungen je Region (Quartal) und je 1000 Einwohner (Jahr)
    t2, u2 = csv_link("Building consents issued: ", "")
    zz = zipfile.ZipFile(io.BytesIO(get_bytes(u2, timeout=600)))
    out["quelle_bau"] = t2
    bau, ref = {}, {}
    with zz.open("Building consents by region (Quarterly).csv") as f:
        for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            if r["Series_title_2"] == "Dwelling units" and r["Series_title_3"] == "New" and r["Series_title_4"] == "Number" and r["Period"] >= "2000":
                v = zahl(r["Data_value"])
                if v is not None:
                    bau.setdefault(r["Series_title_1"], []).append([quartal(r["Period"]), v])
    out["baugenehmigungen"] = {k: sorted(v) for k, v in bau.items()}
    je = {}
    with zz.open("New dwellings consented per 1000 residents by region (Annual).csv") as f:
        rd = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
        out["je1000_felder"] = rd.fieldnames
        for r in rd:
            v = zahl(r["Data_value"])
            if v is not None:
                je.setdefault(r["Series_title_1"], []).append([r["Period"][:4], v])
    out["je1000"] = {k: sorted(v) for k, v in je.items()}
    for name, cid, sk in (("miete_region", "dXWorYJ6MvuD3096", "Region"), ("miete_ta", "P3B6huKtX0Uahyb5", "Territorial authority")):
        try:
            out[name] = figure_tabelle(cid, sk)
            out[name]["quelle"] = "Tenancy Services (MBIE), Rental bond data: mittlere Wochenmiete neu abgeschlossener Mietverhaeltnisse (Median, auf der Seite von Figure.NZ ausgewiesen)"
            out[name]["link"] = "https://figure.nz/chart/" + cid
        except Exception as e:
            print("  " + name + " uebersprungen:", repr(e)[:120])
            out[name] = (alt or {}).get(name)
    return out


# ---------------- Teil: umwelt ----------------
EMI = "https://www.emi.ea.govt.nz"
BRENNSTOFF = {"Hydro": "Wasserkraft", "HYD": "Wasserkraft", "Wind": "Wind", "WIN": "Wind", "Geo": "Geothermie", "GEO": "Geothermie", "Solar": "Solar", "SOL": "Solar", "Gas": "Erdgas",
              "Coal": "Kohle", "Wood": "Holz (Biomasse)", "Diesel": "Diesel"}


def strom(monate=36):
    """Stromerzeugung je Monat und Brennstoff in GWh aus den EMI-Dateien der Electricity Authority (Generation_MD, je Erzeuger und Tag in kWh je Halbstunde)."""
    seite = get_bytes(EMI + "/Wholesale/Datasets/Generation/Generation_MD").decode("utf-8", "replace")
    dateien = sorted(set(re.findall(r'href="(/Wholesale/Datasets/Generation/Generation_MD/\d{6}_Generation_MD\.csv)"', seite)))[-monate:]
    res = {}
    for d in dateien:
        mon = d.split("/")[-1][:6]
        mk = mon[:4] + "-" + mon[4:]
        txt = get_bytes(EMI + d, timeout=300).decode("utf-8-sig", "replace")
        for r in csv.DictReader(io.StringIO(txt)):
            f = BRENNSTOFF.get(r["Fuel_Code"])
            if f is None:
                f = "Batterien" if r["Fuel_Code"] == "ELE" else "Sonstige"
            kwh = 0.0
            for i in range(1, 51):
                v = r.get("TP%d" % i)
                if v:
                    try:
                        kwh += float(v)
                    except ValueError:
                        pass
            res.setdefault(f, {})[mk] = res.get(f, {}).get(mk, 0.0) + kwh / 1e6
    return {f: [[m, round(v, 1)] for m, v in sorted(d.items())] for f, d in res.items()}


def umwelt(alt=None):
    out = {}
    t, z = csv_zeilen("Greenhouse gas emissions (industry and household): ", "June 2026 quarter")
    if "intensity" in t:
        t, z = csv_zeilen("Greenhouse gas emissions (industry and household): ", "quarter – CSV")
    out["quelle_thg"] = t
    sek = {}
    gas = {}
    for r in z:
        if r["Variable"] != "Actual" or zahl(r["Data_value"]) is None:
            continue
        if r["Gas"] == "Carbon dioxide equivalents":
            sek.setdefault(r["Anzsic"], {"name": r["Anzsic_descriptor"], "r": []})["r"].append([quartal(r["Period"]), zahl(r["Data_value"])])
        if r["Anzsic"] == "ZZZ":
            gas.setdefault(r["Gas"], []).append([quartal(r["Period"]), zahl(r["Data_value"])])
    out["thg_sektoren"] = {k: {"name": v["name"], "r": sorted(v["r"])} for k, v in sek.items()}
    out["thg_gase"] = {k: sorted(v) for k, v in gas.items()}
    try:
        out["strom"] = strom()
        out["strom_quelle"] = "Electricity Authority (EMI), Generation_MD, kWh je Halbstunde, Summe je Monat"
    except Exception as e:
        print("  Strom (EMI) uebersprungen:", repr(e)[:100])
        out["strom"] = (alt or {}).get("strom")
    try:
        out["erdbeben"] = erdbeben()
    except Exception as e:
        print("  Erdbeben (GeoNet) uebersprungen:", repr(e)[:100])
        out["erdbeben"] = (alt or {}).get("erdbeben")
    try:
        out["energie"] = um_energie()
    except Exception as e:
        print("  Energie (OWID/Weltbank) uebersprungen:", repr(e)[:120])
        out["energie"] = (alt or {}).get("energie")
    return out


def um_energie():
    """Primaerenergie nach Energietraeger (Our World in Data auf Basis Energy Institute, TWh) und Netto-Energieimporte in % des Energieverbrauchs (Weltbank EG.IMP.CONS.ZS)."""
    txt = get_bytes("https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv", timeout=400).decode("utf-8")
    rows = [r for r in csv.DictReader(io.StringIO(txt)) if r["iso_code"] == "NZL"]
    spalten = {"Öl": "oil_consumption", "Erdgas": "gas_consumption", "Kohle": "coal_consumption", "Wasserkraft": "hydro_consumption", "Wind": "wind_consumption", "Solar": "solar_consumption",
               "Biokraftstoffe": "biofuel_consumption", "Geothermie und andere Erneuerbare": "other_renewable_consumption"}
    reihen = {}
    for n, c in spalten.items():
        reihen[n] = sorted([int(r["year"]), round(float(r[c]), 2)] for r in rows if int(r["year"]) >= 1990 and r.get(c) not in (None, ""))
    gesamt = sorted([int(r["year"]), round(float(r["primary_energy_consumption"]), 2)] for r in rows if int(r["year"]) >= 1990 and r.get("primary_energy_consumption") not in (None, ""))
    if not gesamt:
        raise ValueError("Primaerenergie leer")
    jahr = gesamt[-1][0]
    url = "https://api.worldbank.org/v2/country/NZL/indicator/EG.IMP.CONS.ZS?format=json&per_page=100&date=1990:2030"
    wb = json.loads(get_bytes(url, timeout=60).decode("utf-8"))
    abh = sorted([int(x["date"]), round(x["value"], 1)] for x in (wb[1] or []) if x["value"] is not None)
    return {"jahr": jahr, "einheit": "TWh", "reihen": {k: [[str(a), b] for a, b in v] for k, v in reihen.items()}, "gesamt": [[str(a), b] for a, b in gesamt],
            "abh": [[str(a), b] for a, b in abh],
            "quelle": "Our World in Data (Datensatz energy-data) auf Basis des Energy Institute, Statistical Review of World Energy: Primärenergieverbrauch je Energieträger",
            "quelle_abh": "Weltbank, World Development Indicators, EG.IMP.CONS.ZS: Energy imports, net (% of energy use)"}


# ---------------- Teil: finanz ----------------
def finanz(alt=None):
    out = {}
    # Kredit im Verhaeltnis zum BIP (BIS ueber FRED) und Zinsen (OECD ueber FRED)
    for key, serie in (("kredit_haushalte", "QNZHAM770A"), ("kredit_unternehmen", "QNZNAM770A"), ("kredit_privat", "QNZPAM770A"), ("zins_3m", "IR3TIB01NZM156N"), ("rendite_10j", "IRLTLT01NZM156N")):
        try:
            out[key] = fred(serie)
        except Exception as e:
            print("  FRED", serie, "uebersprungen:", repr(e)[:80])
            out[key] = (alt or {}).get(key)
    # Staatsfinanzen (Stats NZ, Government finance statistics: general government, Jahr bis Juni)
    t, z = csv_zeilen("Government finance statistics (general government): ", "")
    out["quelle_staat"] = t
    def g(gruppe_beginn, t1, t2=""):
        return sorted([r["Period"][:4], zahl(r["Data_value"])] for r in z if r["Group"].startswith(gruppe_beginn) and r["Series_title_1"] == t1 and r["Series_title_2"] == t2 and zahl(r["Data_value"]) is not None)
    OP = "General Government, Operating Statement"
    out["staat"] = {"nettosaldo": g(OP, "Net operating balance"), "kreditaufnahme": g(OP, "Net lending/borrowing"), "steuern": g(OP, "Taxation revenue"),
                    "sozialbeitraege": g(OP, "Social security contributions"), "verkaeufe": g(OP, "Sales of goods and services"), "dividenden": g(OP, "Dividend income"),
                    "zinsertraege": g(OP, "Interest income"), "sonst_einnahmen": g(OP, "Other income"),
                    "personal": g(OP, "Employee expenses"), "einkauf": g(OP, "Purchases of goods and services"), "zinsen": g(OP, "Interest expense"),
                    "sozialleistungen": g(OP, "Social benefits"), "subventionen": g(OP, "Subsidies"), "sonst_ausgaben": g(OP, "Other expenses"),
                    "bruttoschulden": g("General Government, Balance Sheet, Net B", "Gross debt"), "nettoschulden": g("General Government, Balance Sheet, Net B", "Net debt"),
                    "nettovermoegen": g("General Government, Balance Sheet, Net B", "Net worth"), "acc_schuld": g("General Government, Balance Sheet, Net B", "ACC outstanding claims liability")}
    FN = {}
    for r in z:
        if r["Group"].startswith("General Government, Expenses by Function") and r["Series_title_1"] == "Total" and r["Series_title_2"] not in ("", "Total") and zahl(r["Data_value"]) is not None:
            FN.setdefault(r["Series_title_2"], []).append([r["Period"][:4], zahl(r["Data_value"])])
    out["staat_funktion"] = {k: sorted(v) for k, v in FN.items()}
    # Verbindlichkeiten nach Sektor (Sektorkonten, Bilanz, Quartal, Status experimentell)
    try:
        t2, sz = csv_zeilen("National accounts (income, saving, assets, and liabilities): ", "institutional sector accounts")
        out["quelle_sektoren"] = t2
        sek = {}
        for r in sz:
            if r["seasonality"] == "A" and r["SNA_Account"] == "Balance sheet" and r["Transaction_Label"] == "Closing balance sheet" and r["Asset_type_label"] == "Total financial liabilities" and zahl(r["value"]) is not None:
                sek.setdefault(r["Sector_name"], {})[quartal(r["period"])] = zahl(r["value"])
        out["sektoren"] = {k: sorted([p, v] for p, v in d.items()) for k, d in sek.items()}
    except Exception as e:
        print("  Sektorkonten uebersprungen:", repr(e)[:100])
        out["sektoren"] = (alt or {}).get("sektoren")
    return out


# ---------------- Teil: politik ----------------
WP = "https://en.wikipedia.org"


def wp_json(url):
    return json.loads(get_bytes(url).decode("utf-8"))


def wp_zusammenfassung(titel):
    d = wp_json(WP + "/api/rest_v1/page/summary/" + titel)
    return {"titel": d.get("title"), "text": d.get("extract"), "url": d.get("content_urls", {}).get("desktop", {}).get("page", WP + "/wiki/" + titel)}


def politik(alt=None):
    out = {}
    seite = "2026_New_Zealand_general_election"
    html_ = wp_json(WP + "/w/api.php?action=parse&page=%s&prop=text&format=json&formatversion=2" % seite)["parse"]["text"]
    tabelle = None
    for tb in re.findall(r"<table.*?</table>", html_, re.S):
        kopf = re.sub(r"<[^>]+>", " ", tb)
        if "Results of the" in kopf[:400] and "Party vote" in kopf:
            tabelle = tb
            break
    erg = []
    if tabelle:
        for tr in re.findall(r"<tr.*?</tr>", tabelle, re.S):
            zellen = [html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<t[hd].*?</t[hd]>", tr, re.S)]
            zellen = [z_ for z_ in zellen if z_ != ""]
            if len(zellen) >= 9 and re.fullmatch(r"[\d,]+", zellen[1] or "x"):
                try:
                    erg.append({"partei": zellen[0], "stimmen": int(zellen[1].replace(",", "")), "prozent": float(zellen[2]), "sitze": int(zellen[-2]) if len(zellen) >= 10 else int(zellen[-1])})
                except ValueError:
                    pass
    out["wahl"] = {"datum": "2026-11-07", "ergebnis": [e for e in erg if e["sitze"] > 0 and e["partei"] != "Total"], "quelle": "Wikipedia, 2026 New Zealand general election (Tabelle der amtlichen Ergebnisse)", "url": WP + "/wiki/" + seite}
    ex = wp_json(WP + "/w/api.php?action=query&prop=extracts&explaintext=1&titles=%s&format=json&exsectionformat=plain" % seite)
    txt = list(ex["query"]["pages"].values())[0]["extract"]
    out["wahl"]["einleitung"] = [a.strip() for a in txt.split("\n\n\n")[0].split("\n") if a.strip()]
    i = txt.find("\nPost-election negotiations\n")
    out["wahl"]["verhandlungen"] = [a.strip() for a in txt[i + 28:].split("\n") if a.strip() and not a.startswith("Notes")][:6] if i > 0 else []
    out["seiten"] = {}
    for key, titel in (("parlament", "Parliament_of_New_Zealand"), ("premier", "Prime_Minister_of_New_Zealand"), ("generalgouverneur", "Governor-General_of_New_Zealand"), ("waitangi", "Treaty_of_Waitangi"), ("maori", "M%C4%81ori_electorates")):
        try:
            out["seiten"][key] = wp_zusammenfassung(titel)
        except Exception as e:
            print("  Wikipedia", titel, "uebersprungen:", repr(e)[:80])
            out["seiten"][key] = ((alt or {}).get("seiten") or {}).get(key)
    return out


# ---------------- Teil: zentralbank ----------------
def zentralbank(alt=None):
    """RBNZ-Webseiten sind fuer Skripte gesperrt (403). Ersatz: Marktzinsen (OECD ueber FRED), NZD (FRED) und Textabschnitte aus dem Wikipedia-Artikel (Sekundaerquelle)."""
    out = {}
    for key, serie in (("zins_3m", "IR3TIB01NZM156N"), ("rendite_10j", "IRLTLT01NZM156N"), ("nzd_usd", "EXUSNZ")):
        try:
            out[key] = fred(serie)
        except Exception as e:
            print("  FRED", serie, "uebersprungen:", repr(e)[:80])
            out[key] = (alt or {}).get(key)
    ex = wp_json(WP + "/w/api.php?action=query&prop=extracts&explaintext=1&titles=Reserve_Bank_of_New_Zealand&format=json&exsectionformat=plain")
    txt = list(ex["query"]["pages"].values())[0]["extract"]
    absaetze = [a.strip() for a in txt.split("\n\n\n")[0].split("\n") if a.strip()]
    i = txt.find("\nMonetary policy committee\n")
    j = txt.find("\nOfficial Cash Rate\n", i)
    mpc = [a.strip() for a in txt[i + 27:j].split("\n") if a.strip()] if i > 0 and j > i else []
    msi = txt.find("\nMaximum sustainable employment\n")
    mse = [a.strip() for a in txt[msi + 32:].split("\n") if a.strip()][:1] if msi > 0 else []
    out["wiki"] = {"einleitung": absaetze, "mpc": mpc, "mse": mse, "url": WP + "/wiki/Reserve_Bank_of_New_Zealand", "quelle": "Wikipedia, Reserve Bank of New Zealand"}
    return out


# ---------------- Teil: arbeitsmarkt ----------------
_LMS = {}


def lms_zeilen():
    """Alle Zeilen der Stats-NZ-Datei 'lms-...-tables.csv' (Labour market statistics, ZIP ca. 19 MB) und der QES/LCI-Dateien."""
    if not _LMS:
        t, u = csv_link("Labour market statistics: ", "")
        z = zipfile.ZipFile(io.BytesIO(get_bytes(u, timeout=600)))
        f = [i.filename for i in z.infolist() if i.filename.endswith("-tables.csv")][0]
        _LMS["quelle"] = t
        _LMS["zeilen"] = list(csv.DictReader(io.TextIOWrapper(z.open(f), encoding="utf-8-sig")))
    return _LMS["zeilen"]


def lms_reihe(gruppe, t1, t2=None, t3=None, ab="1990"):
    """Reihe [[Periode, Wert]] aus der LMS-Datei; Werte mit MAGNTUDE (Zehnerpotenz) auf Grundeinheit umgerechnet NICHT, Rohwert wie in der Datei."""
    out = []
    for r in lms_zeilen():
        if r["Group"] == gruppe and r["Series_title_1"] == t1 and (t2 is None or r["Series_title_2"] == t2) and (t3 is None or r["Series_title_3"] == t3):
            v = zahl(r["Data_value"])
            if v is not None and r["Period"] >= ab:
                out.append([quartal(r["Period"]), v])
    return sorted(out)


def arbeitsmarkt(alt=None):
    G = "Labour Force Status by Sex: Seasonally Adjusted"
    out = {"quelle": "Stats NZ, Labour market statistics (CSV, Haushaltsbefragung HLFS, QES, LCI)"}
    ges = "Total Both Sexes"
    out["haupt"] = {k: lms_reihe(G, t, ges) for k, t in (("arbeitslos", "Unemployment Rate"), ("erwerbsq", "Employment Rate"), ("teilnahme", "Labour Force Participation Rate"),
                    ("erwerbstaetige", "Persons Employed in Labour Force"), ("arbeitslose", "Persons Unemployed in Labour Force"), ("bevoelkerung", "Working Age Population"))}
    out["haupt_einheit"] = "Erwerbstaetige/Arbeitslose/Bevoelkerung in Tausend (Stats NZ MAGNTUDE 3), Raten in Prozent"
    # Regionen (Regional Council), Gesamt beide Geschlechter, nicht saisonbereinigt
    RG = "Labour Force Status by Sex by Regional Council"
    regs = sorted({r["Series_title_3"] for r in lms_zeilen() if r["Group"] == RG and r["Series_title_2"] == ges})
    out["regionen"] = {}
    for rg in regs:
        arb = lms_reihe(RG, "Unemployment Rate", ges, rg)
        if arb and arb[-1][0] == max(x[0] for x in out["haupt"]["arbeitslos"]):
            out["regionen"][rg] = {"arbeitslos": arb, "erwerbstaetige": lms_reihe(RG, "Persons Employed in Labour Force", ges, rg),
                                   "erwerbsq": lms_reihe(RG, "Employment Rate", ges, rg)}
    # Branchen (Beschaeftigte nach Geschlecht)
    IG = "Persons Employed by Sex by Industry, ANZSIC06"
    br = sorted({r["Series_title_2"] for r in lms_zeilen() if r["Group"] == IG})
    out["branchen"] = {b: {sx: lms_reihe(IG, sx, b, ab="2003") for sx in ("Male", "Female", ges)} for b in br if b}
    # Alter (Arbeitslosenquote und Erwerbstaetige, Gesamt)
    AG = "Labour Force Status by Sex by Age Group"
    alt_g = sorted({r["Series_title_3"] for r in lms_zeilen() if r["Group"] == AG and r["Series_title_2"] == ges})
    out["alter"] = {a: {"arbeitslos": lms_reihe(AG, "Unemployment Rate", ges, a), "erwerbstaetige": lms_reihe(AG, "Persons Employed in Labour Force", ges, a)} for a in alt_g}
    # Erwerbstaetige nach Alter und Geschlecht (letzte 8 Quartale, nicht saisonbereinigt)
    out["alter_geschlecht"] = {sx: {a: lms_reihe(AG, "Persons Employed in Labour Force", sx, a, ab=str(int(max(x[0] for x in out["haupt"]["arbeitslos"])[:4]) - 2)) for a in alt_g} for sx in ("Male", "Female")}
    # Unterbeschaeftigung / Unterauslastung (saisonbereinigt)
    UG = "Underutilisation by Sex: Seasonally Adjusted"
    out["unterauslastung"] = lms_reihe(UG, ges, "Underutilisation rate")
    # Loehne
    out["loehne"] = {"wochenverdienst": lms_reihe("Average Weekly Earnings (Employees) Total All Ind. & Both Sexes - Seasonally Adj", "Total All Industries", ges, "Total - Seasonally Adjusted"),
                     "lohnindex_jahr": lms_reihe("All Sectors Combined and Industry Group (ANZSIC06) Percentage Change", "All Salary and Wage Rates", "All Industries Combined", "Percentage change from same period previous year"),
                     "lohnindex_ordentlich_jahr": lms_reihe("All Sectors Combined and Industry Group (ANZSIC06) Percentage Change", "Salary and Ordinary Time Wage Rates", "All Industries Combined", "Percentage change from same period previous year")}
    out["quelle_lms"] = _LMS.get("quelle")
    try:
        out["migration"] = migration()
    except Exception as e:
        print("  Migration uebersprungen:", repr(e)[:120])
        out["migration"] = (alt or {}).get("migration")
    return out


def migration():
    """Langzeit-Migration (Stats NZ, 'International migration', monatlich, geschaetzt, letzte Monate vorlaeufig): Zuzug, Wegzug, Saldo (alle) + Saldo letzte 12 Monate je Altersgruppe."""
    t, z = csv_zeilen("International migration: ", "estimated migration by age")
    res = {"quelle": t, "monat": {}, "alter_12m": {}}
    for r in z:
        if r["sex"] == "TOTAL" and r["age"] == "TOTAL":
            res["monat"].setdefault({"Arrivals": "zuzug", "Departures": "wegzug", "Net": "saldo"}[r["direction"]], []).append([r["year_month"], zahl(r["estimate"])])
    for k in res["monat"]:
        res["monat"][k].sort()
    letzte = sorted({r["year_month"] for r in z})[-12:]
    for r in z:
        if r["sex"] == "TOTAL" and r["age"] != "TOTAL" and r["direction"] == "Net" and r["year_month"] in letzte:
            res["alter_12m"][r["age"]] = round(res["alter_12m"].get(r["age"], 0) + (zahl(r["estimate"]) or 0))
    res["zeitraum_12m"] = [letzte[0], letzte[-1]]
    return res


TEILE = {"inflation": inflation, "arbeitsmarkt": arbeitsmarkt, "wirtschaft": wirtschaft, "handel": handel, "verbraucher": verbraucher, "immobilien": immobilien, "umwelt": umwelt, "finanz": finanz, "politik": politik, "zentralbank": zentralbank}


def lade_alt():
    try:
        s = open(DATEI, encoding="utf-8").read()
        return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))
    except Exception:
        return {}


def main():
    teile = sys.argv[1:] or list(TEILE)
    d = lade_alt()
    for n in teile:
        try:
            d[n] = TEILE[n](d.get(n))
            print("OK ", n)
        except Exception as e:
            print("FEHLER", n, repr(e)[:200])
    os.makedirs(ZIEL, exist_ok=True)
    open(DATEI, "w", encoding="utf-8").write("window.NZ_DATEN = " + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + ";\n")


def bevoelkerung_neu():
    """Neueste Schaetzung (Stats NZ, Subnational population estimates, Excel-Datei der jeweils jungsten Veroeffentlichung)."""
    import datetime
    url, jahr = None, None
    for jr in range(datetime.date.today().year, 2021, -1):
        try:
            t = html.unescape(get_bytes(SNZ + "/information-releases/subnational-population-estimates-at-30-june-%d/" % jr, timeout=60).decode("utf-8", "replace")).replace(chr(92) + "/", "/")
        except Exception:
            continue
        m = re.search(r'"DocumentLink":"(/assets/Uploads/Subnational-population-estimates/[^"]+\.xlsx)"', t)
        if m:
            url, jahr = SNZ + m.group(1), jr
            break
    if not url:
        raise ValueError("keine neue Subnational-Datei gefunden")
    b = get_bytes(url, timeout=120)
    jj = lambda x: int(str(x)[:4])
    t1 = xlsx_blatt(b, "Table 1")
    t2 = xlsx_blatt(b, "Table 2")
    t3 = xlsx_blatt(b, "Table 3")
    t5 = xlsx_blatt(b, "Table 5")
    kopf = next(r for r in t1 if r and r[0] is None and isinstance(r[1], float) and r[1] > 2015)
    jahre = [jj(kopf[1]), jj(kopf[2]), jj(kopf[3])]
    out = {"quelle": "Stats NZ, Subnational population estimates: At 30 June %d (Excel-Datei der Veroeffentlichung, vorlaeufig)" % jahr, "stand": "%d-06-30" % jahr, "jahre": jahre,
           "datei": url, "regionen": {}, "gebiete": {}, "alter": {}}
    for r in t1:
        if r and len(r) > 7 and isinstance(r[0], str) and isinstance(r[1], float) and (r[0].endswith(" region") or r[0] in ("New Zealand", "North Island regions", "South Island regions") or r[0].startswith("Total")):
            out["regionen"][re.sub(r"\(\d\)", "", r[0]).strip()] = {"erp": [[jahre[0], r[1]], [jahre[1], r[2]], [jahre[2], r[3]]], "chg": r[7]}
    for r in t5:
        if r and len(r) > 10 and isinstance(r[0], str) and re.sub(r"\(\d\)", "", r[0]).strip() in out["regionen"]:
            n = re.sub(r"\(\d\)", "", r[0]).strip()
            if isinstance(r[6], float):
                out["regionen"][n].update({"natuerlich": r[6], "binnen": r[7], "ausland": r[8], "netto": r[9]})
    for r in t2:
        if r and len(r) > 8 and isinstance(r[0], str) and isinstance(r[2], float) and "local board" not in r[0] and (r[0].endswith((" city", " district", " territory")) or r[0].strip().startswith("Auckland")) and not r[0].startswith("Total"):
            n = re.sub(r"\(\d\)", "", r[0]).strip()
            if n in ("Auckland local board areas",):
                continue
            out["gebiete"][n] = {"erp": [[jahre[0], r[2]], [jahre[1], r[3]], [jahre[2], r[4]]], "chg": r[8]}
    name = None
    for r in t3:
        if r and isinstance(r[0], str):
            name = re.sub(r"\(\d\)", "", r[0]).strip()
        if r and len(r) > 8 and r[2] is not None and isinstance(r[3], float) and name and jj(r[2]) == jahre[2] and (name.endswith(" region") or name == "New Zealand"):
            out["alter"][name] = {"a0014": r[3], "a1539": r[4], "a4064": r[5], "a6500": r[6], "gesamt": r[7], "jahr": jahre[2]}
    if len(out["regionen"]) < 16 or not out["alter"]:
        raise ValueError("Excel-Struktur unerwartet")
    return out


def bevoelkerung_regionen():
    try:
        return bevoelkerung_neu()
    except Exception as e:
        print("  neue Bevoelkerungsschaetzung nicht lesbar, Rueckfall auf Stand 2021:", repr(e)[:120])
        o = bevoelkerung_2021()
        o["jahre"] = [2018, 2019, 2020, 2021]
        for k, v in o["regionen"].items():
            v["erp"] = [[2018 + i, x] for i, x in enumerate(v["erp"])]
        for k, v in o["gebiete"].items():
            v["erp"] = [[2021, v.pop("erp21")]]
        return o


if __name__ == "__main__":
    main()
