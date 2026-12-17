# -*- coding: utf-8 -*-
"""
Laender_Abrufen_CAN.py - Datenabruf fuer die Laenderanalyse Kanada (Stand 2026-12-16, Grundgeruest).

Alles ohne Zugangsschluessel (Quellen am 2026-12-16 vom PC und vom GitHub-Server geprueft):
  - Bank of Canada Valet-API: Leitzins, Wechselkurs, CPI-Trim/-Median/-Common, Renditen, Rohstoffindex BCPI
  - Statistics Canada (Tabellen-CSV, ZIP je Tabelle): CPI (18-10-0004), Arbeitsmarkt (14-10-0287),
    BIP nach Ausgaben je Provinz (36-10-0222), Bevoelkerung (17-10-0009), Neubaupreise (18-10-0205),
    CMHC-Baubeginne/Mieten/Leerstand (34-10-0158, 34-10-0133, 34-10-0127)
  - Alberta Economic Dashboard API: WCS- und WTI-Preis (monatlich, US$/bbl)
  - Wikidata/Wikipedia/Parlament: Politik (Teil 'politik')
NICHT erreichbar (auch vom Server): alle canada.ca-Seiten, Bank-of-Canada-Webseiten (nur Valet nutzen).
Jeder Teil ist einzeln abgesichert: faellt eine Quelle aus, bleibt der letzte gute Stand stehen.
Schreibt laender/daten/can.js (window.CAN_DATEN = {...}).
Aufruf: python -X utf8 Laender_Abrufen_CAN.py [teil ...]   (ohne Teil: alles; LAENDER_DATEN setzt den Zielordner)
"""
import json, os, sys, csv, io, re, time, zipfile, datetime, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
ZIEL = os.environ.get("LAENDER_DATEN") or os.path.normpath(os.path.join(HIER, "..", "laender", "daten"))
DATEI = os.path.join(ZIEL, "can.js")
UA = {"User-Agent": "Mozilla/5.0 (JPM-Prozess Laenderanalyse)"}
VALET = "https://www.bankofcanada.ca/valet"
SC = "https://www150.statcan.gc.ca/n1/tbl/csv/%d-eng.zip"
PROV = ["Newfoundland and Labrador", "Prince Edward Island", "Nova Scotia", "New Brunswick", "Quebec", "Ontario",
        "Manitoba", "Saskatchewan", "Alberta", "British Columbia", "Yukon", "Northwest Territories", "Nunavut"]
KURZ = {"Newfoundland and Labrador": "NL", "Prince Edward Island": "PE", "Nova Scotia": "NS", "New Brunswick": "NB",
        "Quebec": "QC", "Ontario": "ON", "Manitoba": "MB", "Saskatchewan": "SK", "Alberta": "AB",
        "British Columbia": "BC", "Yukon": "YT", "Northwest Territories": "NT", "Nunavut": "NU"}


def get_bytes(url, wiederholen=3, timeout=120):
    letzte = None
    for i in range(wiederholen):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except Exception as e:
            letzte = e
            time.sleep(2 + i * 4)
    raise letzte


def get_json(url):
    return json.loads(get_bytes(url).decode("utf-8-sig"))


# ---------------- Bank of Canada Valet ----------------
def valet(serien, ab="2000-01-01"):
    """Rueckgabe: {Serie: [[Datum, Wert], ...]} (Leerwerte entfallen)"""
    d = get_json("%s/observations/%s/json?start_date=%s" % (VALET, ",".join(serien), ab))
    out = {s: [] for s in serien}
    for o in d["observations"]:
        for s in serien:
            v = o.get(s, {}).get("v")
            if v not in (None, ""):
                out[s].append([o["d"], round(float(v), 4)])
    return out


def monatsende(r):
    """Tagesreihe -> letzter Wert je Monat ['JJJJ-MM', Wert]"""
    m = {}
    for d, v in r:
        m[d[:7]] = v
    return [[k, m[k]] for k in sorted(m)]


# ---------------- Statistics Canada ----------------
def sc_tabelle(pid, filter_=None, ab=None, felder=()):
    """Liest eine StatCan-Tabelle (ZIP mit CSV). filter_: {Spalte: [erlaubte Werte]}; ab: kleinster REF_DATE-Text.
    Rueckgabe: Liste von Dicts mit REF_DATE, GEO, VALUE (float) und den gewuenschten felder."""
    z = zipfile.ZipFile(io.BytesIO(get_bytes(SC % pid, timeout=300)))
    name = [n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    out = []
    for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")):
        if ab and r["REF_DATE"] < ab:
            continue
        if filter_ and any(r.get(k) not in v for k, v in filter_.items()):
            continue
        if r["VALUE"] in ("", None):
            continue
        try:
            w = float(r["VALUE"])
        except ValueError:
            continue
        o = {"d": r["REF_DATE"], "geo": r["GEO"], "v": w}
        for f in felder:
            o[f] = r[f]
        out.append(o)
    return out


def reihe_je(rows, schluessel):
    """Gruppiert nach schluessel(row) -> {Schluessel: [[Datum, Wert], ...]} sortiert"""
    g = {}
    for r in rows:
        g.setdefault(schluessel(r), []).append([r["d"], r["v"]])
    for k in g:
        g[k].sort()
    return g


def yoy(r, schritt=12):
    """Jahresveraenderung in % aus Indexreihe"""
    return [[r[i][0], round((r[i][1] / r[i - schritt][1] - 1) * 100, 2)] for i in range(schritt, len(r))]


# ---------------- Teile ----------------
def sc_alq():
    rows = sc_tabelle(14100287, ab="1990-01", filter_={"Labour force characteristics": ["Unemployment rate"], "Gender": ["Total - Gender"],
                      "Age group": ["15 years and over"], "Statistics": ["Estimate"], "Data type": ["Seasonally adjusted"]}, felder=())
    return sorted([[r["d"], r["v"]] for r in rows if r["geo"] == "Canada"])


def sc_cpi_yoy():
    rows = sc_tabelle(18100004, ab="1995-01", filter_={"Products and product groups": ["All-items"]}, felder=())
    r = sorted([[x["d"], x["v"]] for x in rows if x["geo"] == "Canada"])
    return yoy(r)


def zentralbank():
    s = valet(["V39079", "FXUSDCAD", "CPI_TRIM", "CPI_MEDIAN", "CPI_COMMON", "BD.CDN.10YR.DQ.YLD", "V80691335"], ab="1995-01-01")
    leit = s["V39079"]
    # Beschluesse: Tage, an denen sich das Ziel fuer den Tagesgeldsatz aendert
    besch = []
    for i in range(1, len(leit)):
        if leit[i][1] != leit[i - 1][1]:
            besch.append([leit[i][0], leit[i][1], round(leit[i][1] - leit[i - 1][1], 2)])
    w = valet(["V36610", "V36613", "V36625", "V36628", "V36636"], ab="2019-01-01")
    return {
        "leitzins": monatsende(leit), "beschluesse": besch, "leitzins_tag": leit[-1],
        "usdcad": monatsende(s["FXUSDCAD"]), "usdcad_tag": s["FXUSDCAD"][-1],
        "trim": s["CPI_TRIM"], "median": s["CPI_MEDIAN"], "common": s["CPI_COMMON"],
        "rendite10": monatsende(s["BD.CDN.10YR.DQ.YLD"]), "hyp5": monatsende(s["V80691335"]),
        "cpi": sc_cpi_yoy(), "alq": sc_alq(),
        "bilanz": {"aktiva": w["V36610"], "anleihen": w["V36613"], "noten": w["V36625"], "regierung": w["V36628"], "zahlungsmitglieder": w["V36636"]},
        "quelle": "Bank of Canada Valet-API (V39079, FXUSDCAD, CPI_TRIM, CPI_MEDIAN, CPI_COMMON, BD.CDN.10YR.DQ.YLD, V80691335, V36610 ff.), Statistics Canada 18-10-0004 und 14-10-0287",
    }


def sc_meta(pid):
    req = urllib.request.Request("https://www150.statcan.gc.ca/t1/wds/rest/getCubeMetadata", data=json.dumps([{"productId": pid}]).encode(),
                                 headers={"User-Agent": UA["User-Agent"], "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read().decode("utf-8"))[0]["object"]


def sauber(n):
    return re.sub(r"\s*\(\d{6}=100\)\s*$", "", n).strip()


HAUPT = ["Food", "Shelter", "Household operations, furnishings and equipment", "Clothing and footwear", "Transportation",
         "Health and personal care", "Recreation, education and reading", "Alcoholic beverages, tobacco products and recreational cannabis"]
HAUPT_DE = {"Food": "Nahrung", "Shelter": "Wohnen", "Household operations, furnishings and equipment": "Haushaltsführung, Möbel, Geräte",
            "Clothing and footwear": "Bekleidung und Schuhe", "Transportation": "Verkehr", "Health and personal care": "Gesundheit und Körperpflege",
            "Recreation, education and reading": "Freizeit, Bildung, Lesen",
            "Alcoholic beverages, tobacco products and recreational cannabis": "Alkohol, Tabak, Cannabis"}


def inflation():
    """CPI-Warenkorb (Gewichte 18-10-0007, Hierarchie aus Metadaten 18-10-0004), Jahresraten je Gruppe/Position, Kern- und Einzelreihen."""
    meta = sc_meta(18100004)
    dim = [d for d in meta["dimension"] if d["dimensionNameEn"].startswith("Products")][0]["member"]
    name = {m["memberId"]: m["memberNameEn"] for m in dim}
    parent = {m["memberId"]: m.get("parentMemberId") for m in dim}
    kinder = {}
    for m in dim:
        kinder.setdefault(m.get("parentMemberId"), []).append(m["memberNameEn"])
    # Indexreihen Kanada
    idx = {}
    z = zipfile.ZipFile(io.BytesIO(get_bytes(SC % 18100004, timeout=300)))
    cn = [n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    for r in csv.DictReader(io.TextIOWrapper(z.open(cn), encoding="utf-8-sig")):
        if r["GEO"] != "Canada" or r["REF_DATE"] < "1994-01" or r["VALUE"] in ("", None):
            continue
        try:
            idx.setdefault(r["Products and product groups"], {})[r["REF_DATE"]] = float(r["VALUE"])
        except ValueError:
            pass

    def yo(n, ab="1996-01"):
        s = idx.get(n)
        if not s:
            return []
        o = []
        for d in sorted(s):
            y, m = d.split("-")
            v0 = s.get("%d-%s" % (int(y) - 1, m))
            if v0 and d >= ab:
                o.append([d, round((s[d] / v0 - 1) * 100, 2)])
        return o
    # Gewichte (aktuellstes Korb-Jahr, Preise des Verknuepfungsmonats)
    zw = zipfile.ZipFile(io.BytesIO(get_bytes(SC % 18100007, timeout=300)))
    wn = [n for n in zw.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    W = {}
    jahr = ""
    for r in csv.DictReader(io.TextIOWrapper(zw.open(wn), encoding="utf-8-sig")):
        if r["GEO"] == "Canada" and r["Price period of weight"] == "Weight at basket link month prices" and            r["Geographic distribution of weight"] == "Distribution to selected geographies" and r["VALUE"]:
            W.setdefault(r["REF_DATE"], {})[sauber(r["Products and product groups"])] = float(r["VALUE"])
    jahr = max(W)
    w = W[jahr]
    gruppen = []
    FARBE = ["hsl(95,48%,34%)", "hsl(210,55%,42%)", "hsl(270,40%,50%)", "hsl(330,50%,48%)", "hsl(30,70%,45%)", "hsl(170,45%,38%)", "hsl(55,60%,40%)", "hsl(0,50%,45%)"]
    for i, g in enumerate(HAUPT):
        teile = []
        for k in kinder.get(next(m for m, n in name.items() if n == g), []):
            kn = sauber(k)
            if kn in w:
                teile.append({"n": kn, "w": w[kn], "r": yo(k, ab="2023-01")})
        gruppen.append({"k": g, "n": g, "de": HAUPT_DE[g], "w": w.get(g), "f": FARBE[i], "r": yo(g, "2023-01"), "lang": yo(g), "teile": teile})
    einzel = {"cpi": "All-items", "ohne_nahrung_energie": "All-items excluding food and energy", "waren": "Goods", "dienste": "Services",
              "energie": "Energy", "benzin": "Gasoline", "miete": "Rent", "strom": "Electricity", "erdgas": "Natural gas",
              "nahrung_laden": "Food purchased from stores", "restaurant": "Food purchased from restaurants",
              "hypothekenzins": "Mortgage interest cost", "wohneigentum": "Owned accommodation", "mieten_gruppe": "Rented accommodation"}
    reihen = {k: {"n": v, "w": w.get(v), "r": yo(v, "2000-01")} for k, v in einzel.items() if idx.get(v)}
    fehlend = [v for v in einzel.values() if not idx.get(v)]
    v = valet(["CPI_TRIM", "CPI_MEDIAN", "CPI_COMMON"], ab="2000-01-01")
    for k, s in (("trim", "CPI_TRIM"), ("median", "CPI_MEDIAN"), ("common", "CPI_COMMON")):
        reihen[k] = {"n": s, "r": [[d[:7], x] for d, x in v[s]]}
    try:
        ip = sc_tabelle(18100265, ab="1999-01", filter_={"North American Product Classification System (NAPCS)": ["Total, Industrial product price index (IPPI)"]})
        s = sorted([[r["d"], r["v"]] for r in ip if r["geo"] == "Canada"])
        reihen["ppi"] = {"n": "Industrial product price index (IPPI), Gesamt", "r": yoy(s)}
    except Exception as e:
        fehlend.append("IPPI: " + repr(e)[:80])
    try:
        b = valet(["M.BCPI"], ab="1999-01-01")["M.BCPI"]
        reihen["rohstoff"] = {"n": "Bank of Canada Commodity Price Index (BCPI), Gesamt", "r": [[d[:7], x] for d, x in yoy([[d[:7], x] for d, x in b])]}
    except Exception as e:
        fehlend.append("BCPI: " + repr(e)[:80])
    return {"gewichtsperiode": jahr, "gruppen": gruppen, "reihen": reihen, "fehlende_namen": fehlend,
            "quelle": "Statistics Canada, Tabellen 18-10-0004 (CPI) und 18-10-0007 (Gewichte, Korb %s, Preise des Verknuepfungsmonats)" % jahr}


def oel():
    d = get_json("https://api.economicdata.alberta.ca/data?table=OilPrices&Type=WCS;WTI")
    wcs, wti = {}, {}
    for x in d:
        if x["Value"] is None:
            continue
        (wcs if x["Type "] == "WCS" else wti)[x["Date"][:7]] = x["Value"]
    monate = sorted(set(wcs) & set(wti))
    return {"einheit": "US$/bbl, monatlich", "wcs": [[m, wcs[m]] for m in monate], "wti": [[m, wti[m]] for m in monate],
            "diff": [[m, round(wti[m] - wcs[m], 2)] for m in monate],
            "quelle": "Alberta Economic Dashboard API (api.economicdata.alberta.ca, table=OilPrices)"}


TEILE = {"zentralbank": zentralbank, "inflation": inflation, "oel": oel}


def laden():
    if os.path.exists(DATEI):
        t = open(DATEI, encoding="utf-8").read()
        try:
            return json.loads(t[t.index("{"):t.rindex("}") + 1])
        except Exception:
            pass
    return {}


def main():
    wahl = sys.argv[1:] or list(TEILE)
    daten = laden()
    fehler = []
    for n in wahl:
        try:
            daten[n] = TEILE[n]()
            print("OK", n, flush=True)
        except Exception as e:
            fehler.append(n)
            print("FEHLER", n, repr(e)[:200], flush=True)
    daten["stand"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    os.makedirs(ZIEL, exist_ok=True)
    open(DATEI, "w", encoding="utf-8").write("window.CAN_DATEN = " + json.dumps(daten, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print("geschrieben:", DATEI, "Fehler:", fehler)


if __name__ == "__main__":
    main()
