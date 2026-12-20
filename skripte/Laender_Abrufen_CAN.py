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


def sc_zeilen(pid, pruef, felder=()):
    """Liest eine StatCan-Tabelle in einem Durchgang; pruef(r) entscheidet (r = CSV-Zeile). Rueckgabe Liste von Dicts."""
    z = zipfile.ZipFile(io.BytesIO(get_bytes(SC % pid, timeout=600)))
    name = [n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    out = []
    for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")):
        if r["VALUE"] in ("", None) or not pruef(r):
            continue
        try:
            o = {"d": r["REF_DATE"], "geo": r["GEO"], "v": float(r["VALUE"])}
        except ValueError:
            continue
        for f in felder:
            o[f] = r[f]
        out.append(o)
    return out


def reihe_aus(rows, **bed):
    s = sorted([[r["d"], r["v"]] for r in rows if all(r.get(k) == v for k, v in bed.items())])
    return s


SEKTOREN = [  # (NAICS-Name in Tabelle 14-10-0023, deutscher Name, Block)
    ("Agriculture [111-112, 1100, 1151-1152]", "Landwirtschaft", "w"),
    ("Forestry, fishing, mining, quarrying, oil and gas [21, 113-114, 1153, 2100]", "Forst, Fischerei, Bergbau, Öl und Gas", "w"),
    ("Utilities [22]", "Versorger (Strom, Gas, Wasser)", "w"),
    ("Construction [23]", "Bau", "w"),
    ("Manufacturing [31-33]", "Verarbeitendes Gewerbe", "w"),
    ("Wholesale trade [41]", "Großhandel", "d"),
    ("Retail trade [44-45]", "Einzelhandel", "d"),
    ("Transportation and warehousing [48-49]", "Verkehr und Lagerei", "d"),
    ("Finance and insurance [52]", "Finanzen und Versicherung", "d"),
    ("Real estate and rental and leasing [53]", "Immobilien und Vermietung", "d"),
    ("Professional, scientific and technical services [54]", "Freiberufliche, wissenschaftliche, technische Dienste", "d"),
    ("Business, building and other support services [55, 56]", "Unternehmens- und Gebäudedienste", "d"),
    ("Information, culture and recreation [51, 71]", "Information, Kultur, Freizeit", "d"),
    ("Accommodation and food services [72]", "Gastgewerbe", "d"),
    ("Other services (except public administration) [81]", "Sonstige Dienste", "d"),
    ("Educational services [61]", "Bildung", "o"),
    ("Health care and social assistance [62]", "Gesundheit und Soziales", "o"),
    ("Public administration [91]", "Öffentliche Verwaltung", "o"),
]


def arbeitsmarkt():
    out = {}
    PROVN = set(PROV)
    # 1) Labour Force Survey (14-10-0287): Kanada und Provinzen, saisonbereinigt und unbereinigt
    rows = sc_zeilen(14100287, lambda r: r["REF_DATE"] >= "1995-01" and r["Statistics"] == "Estimate" and r["Gender"] == "Total - Gender"
                     and r["Data type"] in ("Seasonally adjusted", "Unadjusted") and (r["GEO"] == "Canada" or r["GEO"] in PROVN),
                     felder=("Labour force characteristics", "Age group", "Data type"))
    def lf(merkmal, alter="15 years and over", geo="Canada", typ="Seasonally adjusted"):
        return sorted([[r["d"], r["v"]] for r in rows if r["Labour force characteristics"] == merkmal and r["Age group"] == alter and r["geo"] == geo and r["Data type"] == typ])
    reihen = {
        "besch": ("Beschäftigung (Personen)", "Tsd.", lf("Employment")),
        "alq": ("Arbeitslosenquote", "%", lf("Unemployment rate")),
        "alq_jung": ("Arbeitslosenquote, 15 bis 24 Jahre", "%", lf("Unemployment rate", "15 to 24 years")),
        "alq_kern": ("Arbeitslosenquote, 25 bis 54 Jahre", "%", lf("Unemployment rate", "25 to 54 years")),
        "alq_unbereinigt": ("Arbeitslosenquote, unbereinigt", "%", lf("Unemployment rate", typ="Unadjusted")),
        "erwq": ("Erwerbsquote", "%", lf("Participation rate")),
        "bq": ("Beschäftigungsquote", "%", lf("Employment rate")),
        "bq_kern": ("Beschäftigungsquote, 25 bis 54 Jahre", "%", lf("Employment rate", "25 to 54 years")),
        "vollzeit": ("Vollzeitbeschäftigung", "Tsd.", lf("Full-time employment")),
        "teilzeit": ("Teilzeitbeschäftigung", "Tsd.", lf("Part-time employment")),
        "arbeitslose": ("Arbeitslose (Personen)", "Tsd.", lf("Unemployment")),
        "besch_unbereinigt": ("Beschäftigung, unbereinigt", "Tsd.", lf("Employment", typ="Unadjusted")),
    }
    out["reihen"] = {k: {"n": v[0], "einh": v[1], "r": v[2]} for k, v in reihen.items()}
    prov = []
    for g in PROV:
        a = lf("Unemployment rate", geo=g); b = lf("Employment rate", geo=g); c = lf("Participation rate", geo=g); e = lf("Employment", geo=g)
        if not a:
            continue
        prov.append({"geo": g, "kurz": KURZ[g], "alq": a[-24:], "bq": b[-24:], "erwq": c[-24:], "besch": e[-24:]})
    out["provinzen"] = prov
    del rows
    # 2) Branchen (14-10-0023, jaehrlich): Beschaeftigung nach Geschlecht und Alter, Arbeitslosenquote
    namen = {s[0] for s in SEKTOREN} | {"Total, all industries"}
    rows = sc_zeilen(14100023, lambda r: r["GEO"] == "Canada" and r["REF_DATE"] >= "2019" and r["North American Industry Classification System (NAICS)"] in namen,
                     felder=("Labour force characteristics", "North American Industry Classification System (NAICS)", "Gender", "Age group"))
    jahre = sorted({r["d"] for r in rows})
    jahr = jahre[-1]
    def bv(naics, merk, geschl="Total - Gender", alter="15 years and over", j=None):
        for r in rows:
            if r["d"] == (j or jahr) and r["North American Industry Classification System (NAICS)"] == naics and r["Labour force characteristics"] == merk and r["Gender"] == geschl and r["Age group"] == alter:
                return r["v"]
        return None
    br = []
    for n, de, blk in SEKTOREN:
        b = bv(n, "Employment")
        if b is None:
            continue
        br.append({"naics": n, "n": de, "block": blk, "w": b, "vorjahr": bv(n, "Employment", j=jahre[-2]),
                   "m": bv(n, "Employment", "Men+"), "f": bv(n, "Employment", "Women+"),
                   "a15": bv(n, "Employment", alter="15 to 24 years"), "a25": bv(n, "Employment", alter="25 to 54 years"), "a55": bv(n, "Employment", alter="55 years and over"),
                   "alq": bv(n, "Unemployment rate"), "vollzeit": bv(n, "Full-time employment"), "teilzeit": bv(n, "Part-time employment"),
                   "verlauf": sorted([[r["d"], r["v"]] for r in rows if r["North American Industry Classification System (NAICS)"] == n and r["Labour force characteristics"] == "Employment" and r["Gender"] == "Total - Gender" and r["Age group"] == "15 years and over"])})
    out["branchen"] = {"jahr": jahr, "gesamt": bv("Total, all industries", "Employment"), "liste": br}
    del rows
    # 3) Loehne (SEPH 14-10-0223): durchschnittlicher Wochenverdienst, Kanada gesamt und je Branche
    rows = sc_zeilen(14100223, lambda r: r["GEO"] == "Canada" and r["REF_DATE"] >= "2019-01" and r["Estimate"].startswith("Average weekly earnings"),
                     felder=("North American Industry Classification System (NAICS)",))
    ind = sorted({r["North American Industry Classification System (NAICS)"] for r in rows})
    gesamt = [n for n in ind if n.startswith("Industrial aggregate")]
    out["lohn_namen"] = ind
    if gesamt:
        s = sorted([[r["d"], r["v"]] for r in rows if r["North American Industry Classification System (NAICS)"] == gesamt[0]])
        out["reihen"]["lohn_woche"] = {"n": "Durchschnittlicher Wochenverdienst, alle Branchen (CAD)", "einh": "CAD", "r": s}
        out["reihen"]["lohn_woche_yoy"] = {"n": "Wochenverdienst zum Vorjahr", "einh": "%", "r": yoy(s)}
    del rows
    # 4) Offene Stellen (14-10-0432, saisonbereinigt)
    rows = sc_zeilen(14100432, lambda r: r["GEO"] == "Canada")
    rows2 = sc_zeilen(14100432, lambda r: r["GEO"] == "Canada", felder=("Statistics",))
    out["reihen"]["stellen_quote"] = {"n": "Quote offener Stellen", "einh": "%", "r": reihe_aus(rows2, Statistics="Job vacancy rate")}
    out["reihen"]["stellen"] = {"n": "Offene Stellen (Anzahl)", "einh": "Anz.", "r": reihe_aus(rows2, Statistics="Job vacancies")}
    # 5) Produktivitaet (36-10-0206)
    rows = sc_zeilen(36100206, lambda r: r["GEO"] == "Canada", felder=("Labour productivity measures and related measures",))
    pm = "Labour productivity measures and related measures"
    lp = reihe_aus(rows, **{pm: "Labour productivity"})
    ulc = reihe_aus(rows, **{pm: "Unit labour cost"})
    out["reihen"]["produktivitaet"] = {"n": "Arbeitsproduktivität zum Vorjahresquartal", "einh": "%", "r": yoy(lp, 4)}
    out["reihen"]["lohnstueckkosten"] = {"n": "Lohnstückkosten zum Vorjahresquartal", "einh": "%", "r": yoy(ulc, 4)}
    # 6) Nicht-permanente Einwohner (17-10-0121)
    rows = sc_zeilen(17100121, lambda r: r["GEO"] == "Canada" and r["REF_DATE"] >= "2015", felder=("Non-permanent resident types",))
    npr = "Non-permanent resident types"
    for k, nm, key in (("npr", "Nicht-permanente Einwohner insgesamt", "Total, non-permanent residents"), ("npr_arbeit", "Inhaber von Arbeitserlaubnis", "Work permit holders only"),
                       ("npr_studium", "Inhaber von Studienerlaubnis", "Study permit holders only")):
        out["reihen"][k] = {"n": nm, "einh": "Pers.", "r": reihe_aus(rows, **{npr: key})}
    # 7) Art der Beschaeftigung (14-10-0288, saisonbereinigt)
    rows = sc_zeilen(14100288, lambda r: r["GEO"] == "Canada" and r["REF_DATE"] >= "2000-01" and r["Gender"] == "Total - Gender" and r["Statistics"] == "Estimate" and r["Data type"] == "Seasonally adjusted",
                     felder=("Class of worker",))
    for k, nm, key in (("oeffentlich", "Beschäftigte im öffentlichen Sektor", "Public sector employees"), ("privat", "Beschäftigte im privaten Sektor", "Private sector employees"),
                       ("selbst", "Selbstständige", "Self-employed")):
        out["reihen"][k] = {"n": nm, "einh": "Tsd.", "r": reihe_aus(rows, **{"Class of worker": key})}
    # 8) Gewerkschaften (14-10-0132, jaehrlich)
    rows = sc_zeilen(14100132, lambda r: r["GEO"] == "Canada" and r["Gender"] == "Total - Gender" and r["Union status"] in ("Unionization rate", "Union coverage rate (by a collective agreement)"),
                     felder=("Union status", "North American Industry Classification System (NAICS)"))
    nn = "North American Industry Classification System (NAICS)"
    out["gewerkschaft"] = {"gesamt": reihe_aus(rows, **{"Union status": "Unionization rate", nn: "Total employees, all industries"}),
                           "oeffentlich": reihe_aus(rows, **{"Union status": "Unionization rate", nn: "Public sector"}),
                           "privat": reihe_aus(rows, **{"Union status": "Unionization rate", nn: "Private sector"})}
    for k, nm in (("gesamt", "Gewerkschaftsmitglieder, Anteil aller Arbeitnehmer"), ("oeffentlich", "Gewerkschaftsmitglieder, öffentlicher Sektor"), ("privat", "Gewerkschaftsmitglieder, privater Sektor")):
        out["reihen"]["union_" + k] = {"n": nm, "einh": "%", "r": out["gewerkschaft"][k]}
    out["quelle"] = "Statistics Canada, Tabellen 14-10-0287, 14-10-0023, 14-10-0223, 14-10-0432, 36-10-0206, 17-10-0121, 14-10-0288, 14-10-0132"
    return out


WSEKT = [  # (englischer Name in 36-10-0434, deutscher Name)
    ("Agriculture, forestry, fishing and hunting", "Land- und Forstwirtschaft, Fischerei"),
    ("Mining, quarrying, and oil and gas extraction", "Bergbau, Öl und Gas"),
    ("Utilities", "Versorger"), ("Construction", "Bau"), ("Manufacturing", "Verarbeitendes Gewerbe"),
    ("Wholesale trade", "Großhandel"), ("Retail trade", "Einzelhandel"), ("Transportation and warehousing", "Verkehr und Lagerei"),
    ("Information and cultural industries", "Information und Kultur"), ("Finance and insurance", "Finanzen und Versicherung"),
    ("Real estate and rental and leasing", "Immobilien und Vermietung"), ("Professional, scientific and technical services", "Freiberufliche, wissenschaftliche, technische Dienste"),
    ("Management of companies and enterprises", "Unternehmensführung"), ("Administrative and support, waste management and remediation services", "Verwaltungs-, Unterstützungs- und Entsorgungsdienste"),
    ("Educational services", "Bildung"), ("Health care and social assistance", "Gesundheit und Soziales"), ("Arts, entertainment and recreation", "Kunst, Unterhaltung, Erholung"),
    ("Accommodation and food services", "Gastgewerbe"), ("Other services (except public administration)", "Sonstige Dienste"), ("Public administration", "Öffentliche Verwaltung")]


def ohne_code(n):
    return re.sub(r"\s*\[[^\]]*\]\s*$", "", n).strip()


def wirtschaft():
    out = {}
    # 1) BIP nach Branchen (36-10-0434, monatlich, saisonbereinigt): Anteile aus Preisen von 2017 (additiv), Wachstum aus verketteten Dollar
    meta = sc_meta(36100434)
    dim = [d for d in meta["dimension"] if d["dimensionNameEn"].startswith("North")][0]["member"]
    kinder = {}
    idn = {m["memberId"]: m["memberNameEn"] for m in dim}
    for m in dim:
        kinder.setdefault(m.get("parentMemberId"), []).append(m["memberNameEn"])
    sek = {n for n, _ in WSEKT}
    alle = set(sek)
    for n in sek:
        mid = next(i for i, x in idn.items() if x == n)
        alle |= set(kinder.get(mid, []))
    alle |= {"All industries", "Goods-producing industries", "Services-producing industries", "Energy sector", "Public sector"}
    NA = "North American Industry Classification System (NAICS)"
    rows = sc_zeilen(36100434, lambda r: r["GEO"] == "Canada" and r["REF_DATE"] >= "2015-01" and ((r["Prices"] == "Chained (2017) dollars" and r["Seasonal adjustment"] == "Seasonally adjusted at annual rates")
                     or r["Prices"] == "2017 constant prices") and ohne_code(r[NA]) in alle, felder=(NA, "Prices"))
    ser = {}
    for r in rows:
        ser.setdefault((ohne_code(r[NA]), r["Prices"]), {})[r["d"]] = r["v"]
    letzt = max(ser[("All industries", "2017 constant prices")])
    tot = ser[("All industries", "2017 constant prices")][letzt]
    def jahresrate(n):
        s = ser.get((n, "Chained (2017) dollars"), {})
        o = []
        for d in sorted(s):
            y, m = d.split("-")
            v0 = s.get("%d-%s" % (int(y) - 1, m))
            if v0 and d >= "2018-01":
                o.append([d, round((s[d] / v0 - 1) * 100, 2)])
        return o
    def eintrag(n, de=None):
        k = ser.get((n, "2017 constant prices"), {})
        return {"n": de or n, "en": n, "w": round(k.get(letzt, 0) / tot * 100, 3), "r": jahresrate(n),
                "niveau": sorted([[d, v] for d, v in ser.get((n, "Chained (2017) dollars"), {}).items()])[-60:]}
    bran = []
    for n, de in WSEKT:
        e = eintrag(n, de)
        mid = next(i for i, x in idn.items() if x == n)
        e["teile"] = [eintrag(c) for c in kinder.get(mid, []) if ser.get((c, "2017 constant prices"))]
        bran.append(e)
    out["branchen"] = {"stand": letzt, "liste": bran,
                       "block": {k: eintrag(k) for k in ("All industries", "Goods-producing industries", "Services-producing industries", "Energy sector", "Public sector")},
                       "hinweis": "Anteile aus Preisen von 2017 (additiv, Monat %s), Wachstum aus verketteten Dollar" % letzt}
    del rows, ser
    # 2) BIP nach Verwendung (36-10-0104, quartalsweise)
    E = "Estimates"
    rows = sc_zeilen(36100104, lambda r: r["GEO"] == "Canada" and r["REF_DATE"] >= "2000-01" and r["Seasonal adjustment"] == "Seasonally adjusted at annual rates"
                     and r["Prices"] in ("Chained (2017) dollars", "Current prices", "Contributions to percent change", "Chained (2017) dollars percentage change"), felder=(E, "Prices"))
    def q(est, preis):
        return sorted([[r["d"], r["v"]] for r in rows if r[E] == est and r["Prices"] == preis])
    bip = q("Gross domestic product at market prices", "Chained (2017) dollars")
    out["bip"] = {"niveau": bip, "yoy": yoy(bip, 4), "qoq": q("Gross domestic product at market prices", "Chained (2017) dollars percentage change"),
                  "nominal": q("Gross domestic product at market prices", "Current prices")}
    komp = [("Household final consumption expenditure", "Konsum der Haushalte"), ("General governments final consumption expenditure", "Konsum des Staates"),
            ("Business gross fixed capital formation", "Investitionen der Unternehmen"), ("General governments gross fixed capital formation", "Investitionen des Staates"),
            ("Investment in inventories", "Lagerveränderung"), ("Exports of goods and services", "Exporte"), ("Less: imports of goods and services", "Importe (abgezogen)")]
    out["verwendung"] = [{"n": de, "en": en, "nominal": q(en, "Current prices")[-24:], "beitrag": q(en, "Contributions to percent change")[-24:]} for en, de in komp]
    del rows
    # 3) Provinzen (36-10-0222 jaehrlich, 17-10-0009 Bevoelkerung)
    rows = sc_zeilen(36100222, lambda r: r["REF_DATE"] >= "2015" and r["Estimates"] == "Gross domestic product at market prices" and r["Prices"] in ("Current prices", "Chained (2017) dollars"),
                     felder=("Prices",))
    pop = sc_zeilen(17100009, lambda r: r["REF_DATE"] >= "2024-01")
    pj = {}
    for r in pop:
        pj.setdefault(r["geo"], {})[r["d"]] = r["v"]
    pv = []
    for g in ["Canada"] + PROV + ["Yukon", "Northwest Territories", "Nunavut"]:
        if g in [x["geo"] for x in pv]:
            continue
        nom = sorted([[r["d"], r["v"]] for r in rows if r["geo"] == g and r["Prices"] == "Current prices"])
        ver = sorted([[r["d"], r["v"]] for r in rows if r["geo"] == g and r["Prices"] == "Chained (2017) dollars"])
        if not nom:
            continue
        pp = pj.get(g, {})
        pd = sorted(pp)
        pv.append({"geo": g, "kurz": KURZ.get(g, "CA"), "nominal": nom, "real_yoy": yoy(ver, 1), "pop": [pd[-1], pp[pd[-1]]] if pd else None,
                   "pop_vj": [pd[-5], pp[pd[-5]]] if len(pd) >= 5 else None})
    out["provinzen"] = pv
    del rows, pop
    # 4) Staat (36-10-0477, quartalsweise, saisonbereinigt, Jahresraten)
    LV = "Levels of government"
    rows = sc_zeilen(36100477, lambda r: r["GEO"] == "Canada" and r["REF_DATE"] >= "2010-01" and r["Seasonal adjustment"] == "Seasonally adjusted at annual rates"
                     and r["Estimates"] in ("General governments revenue", "General governments expenditure", "Interest on debt", "Equals: net lending or net borrowing"),
                     felder=(LV, "Estimates"))
    st = {}
    for lv in ("General governments", "Federal general government", "Provincial and territorial general governments"):
        st[lv] = {e: sorted([[r["d"], r["v"]] for r in rows if r[LV] == lv and r["Estimates"] == e]) for e in
                  ("General governments revenue", "General governments expenditure", "Interest on debt", "Equals: net lending or net borrowing")}
    out["staat"] = st
    del rows
    # 5) Energie: Rohoel (25-10-0063, monatlich)
    SD = "Supply and disposition"
    rows = sc_zeilen(25100063, lambda r: r["GEO"] == "Canada" and r["REF_DATE"] >= "2010-01" and r["Units of measure"] == "Cubic metres"
                     and r[SD] in ("Crude oil production", "Exports", "Export to the United States", "Imports", "Input to Canadian refineries"), felder=(SD, "SCALAR_FACTOR", "UOM"))
    out["rohoel"] = {k: sorted([[r["d"], r["v"]] for r in rows if r[SD] == k]) for k in ("Crude oil production", "Exports", "Export to the United States", "Imports", "Input to Canadian refineries")}
    out["rohoel_einheit"] = (rows[0]["UOM"] + ", Faktor " + rows[0]["SCALAR_FACTOR"]) if rows else ""
    out["quelle"] = "Statistics Canada, Tabellen 36-10-0434, 36-10-0104, 36-10-0222, 17-10-0009, 36-10-0477, 25-10-0063"
    return out


def sc_post(pfad, body, wiederholen=4):
    letzte = None
    for i in range(wiederholen):
        try:
            req = urllib.request.Request("https://www150.statcan.gc.ca/t1/wds/rest/" + pfad, data=json.dumps(body).encode(),
                                         headers={"User-Agent": UA["User-Agent"], "Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8"))
        except Exception as e:
            letzte = e
            time.sleep(3 + i * 3)
    raise letzte


NAP = "North American Product Classification System (NAPCS)"


def sa(r):
    return next((v for k, v in r.items() if k.startswith("Seasonal adjustment")), "")


def handel():
    out = {}
    # 1) Handelspartner monatlich (12-10-0011), Zollbasis, saisonbereinigt, in Tausend CAD
    PT = "Principal trading partners"
    rows = sc_zeilen(12100011, lambda r: r["REF_DATE"] >= "2015-01" and r["Basis"] == "Customs" and sa(r) == "Seasonally adjusted",
                     felder=("Trade", PT))
    partner = {}
    for r in rows:
        partner.setdefault(r[PT], {}).setdefault(r["Trade"], {})[r["d"]] = r["v"]
    out["partner"] = {p: {k: sorted([[d, v] for d, v in s.items()]) for k, s in d.items()} for p, d in partner.items()}
    out["partner_einheit"] = "Tausend CAD je Monat, Zollbasis, saisonbereinigt"
    del rows
    # 2) Partner mal Produktabschnitt (12-10-0172, jaehrlich)
    rows = sc_zeilen(12100172, lambda r: r["REF_DATE"] >= "2020", felder=("Principal trading partner", NAP, "Trade", "SCALAR_FACTOR"))
    pa = {}
    for r in rows:
        pa.setdefault(r["Principal trading partner"], {}).setdefault(r["Trade"], {}).setdefault(r[NAP], []).append([r["d"], r["v"]])
    out["partner_jahr"] = {p: {tr: {n: sorted(v) for n, v in x.items()} for tr, x in d.items()} for p, d in pa.items()}
    out["partner_jahr_einheit"] = rows[0]["SCALAR_FACTOR"] if rows else ""
    del rows
    # 3) Waren nach Produktabschnitt (12-10-0163, monatlich), Zollbasis, saisonbereinigt
    rows = sc_zeilen(12100163, lambda r: r["REF_DATE"] >= "2015-01" and r["Basis"] == "Customs" and sa(r) == "Seasonally adjusted",
                     felder=("Trade", NAP))
    pr = {}
    for r in rows:
        pr.setdefault(r[NAP], {}).setdefault(r["Trade"], {})[r["d"]] = r["v"]
    out["produkte"] = {n: {k: sorted([[d, v] for d, v in s.items()]) for k, s in d.items()} for n, d in pr.items()}
    del rows
    # 4) Provinzen (12-10-0173, jaehrlich): Exporte und Importe je Provinz, alle Laender und USA, nach Abschnitt
    rows = sc_zeilen(12100173, lambda r: r["REF_DATE"] >= "2022" and r["Trading partner"] in ("All countries", "United States"), felder=("Trading partner", NAP, "Trade"))
    pv = {}
    for r in rows:
        pv.setdefault(r["geo"], {}).setdefault(r["Trading partner"], {}).setdefault(r["Trade"], {}).setdefault(r[NAP], []).append([r["d"], r["v"]])
    out["provinzen"] = {g: {pt: {tr: {n: sorted(v) for n, v in x.items()} for tr, x in d.items()} for pt, d in dd.items()} for g, dd in pv.items()}
    del rows
    # 5) Dienstleistungen monatlich (12-10-0144) und Partner (12-10-0157)
    rows = sc_zeilen(12100144, lambda r: r["REF_DATE"] >= "2015-01" and sa(r).startswith("Seasonally"), felder=("Trade", "Service categories"))
    ds = {}
    for r in rows:
        ds.setdefault(r["Service categories"], {}).setdefault(r["Trade"], {})[r["d"]] = r["v"]
    out["dienste"] = {n: {k: sorted([[d, v] for d, v in s.items()]) for k, s in d.items()} for n, d in ds.items()}
    rows = sc_zeilen(12100157, lambda r: r["REF_DATE"] >= "2019-01" and sa(r).startswith("Not"), felder=("Trade", "Principal trading partners"))
    dp = {}
    for r in rows:
        dp.setdefault(r["Principal trading partners"], {}).setdefault(r["Trade"], {})[r["d"]] = r["v"]
    out["dienste_partner"] = {n: {k: sorted([[d, v] for d, v in s.items()]) for k, s in d.items()} for n, d in dp.items()}
    del rows
    # 6) Leistungsbilanz (36-10-0018, quartalsweise, saisonbereinigt)
    rows = sc_zeilen(36100018, lambda r: r["REF_DATE"] >= "2005-01", felder=("Receipts, payments and balances", "Current account"))
    lb = {}
    for r in rows:
        lb.setdefault(r["Current account"], {}).setdefault(r["Receipts, payments and balances"], {})[r["d"]] = r["v"]
    out["leistungsbilanz"] = {n: {k: sorted([[d, v] for d, v in s.items()]) for k, s in d.items()} for n, d in lb.items()
                              if n in ("Total current account", "Goods and services", "Goods", "Services", "Primary income", "Secondary income", "Investment income")}
    del rows
    # 7) Freihandelsabkommen (12-10-0174) ueber Koordinaten-Abruf: Gesamtwaren je Abkommen, Export und Import, letzte 26 Monate
    meta = sc_meta(12100174)
    dims = {d["dimensionNameEn"]: d for d in meta["dimension"]}
    fta = [(m["memberId"], m["memberNameEn"]) for m in dims["Free Trade Agreement"]["member"]]
    tr = {m["memberNameEn"]: m["memberId"] for m in dims["Trade"]["member"]}
    body = []
    for mid, n in fta:
        for k in ("Export", "Import"):
            body.append({"productId": 12100174, "coordinate": "1.%d.%d.1.0.0.0.0.0.0" % (tr[k], mid), "latestN": 26})
    res = sc_post("getDataFromCubePidCoordAndLatestNPeriods", body)
    ft = {}
    nach = {}
    for r in res:
        if r.get("status") == "SUCCESS":
            nach[r["object"]["coordinate"]] = [[x["refPer"][:7], x["value"]] for x in r["object"]["vectorDataPoint"] if x.get("value") is not None]
    for mid, n in fta:
        e = {}
        for k in ("Export", "Import"):
            c = "1.%d.%d.1.0.0.0.0.0.0" % (tr[k], mid)
            if c in nach:
                e[k] = nach[c]
        ft[n] = e
    out["abkommen"] = ft
    out["abkommen_einheit"] = "Tausend CAD je Monat, Zollbasis, Gesamtwaren, nicht saisonbereinigt"
    out["quelle"] = "Statistics Canada, Tabellen 12-10-0011, 12-10-0172, 12-10-0163, 12-10-0173, 12-10-0144, 12-10-0157, 36-10-0018, 12-10-0174"
    return out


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


# ---------------- Oberthema 2: Finanz und Kredit ----------------
FIN_HH = {"Debt to disposable income": "schuld_ek", "Credit market debt to disposable income": "kredit_ek", "Debt to gross domestic product (GDP)": "schuld_bip",
          "Debt to total assets": "schuld_verm", "Net worth per capita": "vermoegen_kopf", "Net worth as a percentage of disposable income": "vermoegen_ek",
          "Real estate as a percentage of disposable income": "immo_ek", "Owner's equity as a percentage of real estate": "eigenkapital_immo",
          "Effective interest cost, mortgage loans (unadjusted at quarterly rates)": "zins_hyp", "Effective interest cost, non-mortgage loans (unadjusted at quarterly rates)": "zins_konsum",
          "Effective interest cost, total loans (unadjusted at quarterly rates)": "zins_gesamt"}
FIN_SEK = {"Households": "haushalte", "Non-financial private corporations": "unternehmen", "Federal general government": "bund", "Other levels of general government": "provinzen_gemeinden",
           "Non-financial government enterprises": "staatsunternehmen", "Total debt outstanding of domestic non-financial sectors": "gesamt"}


def finanz():
    out = {}
    rows = sc_tabelle(38100235, ab="1990-01", filter_={"Sectors": ["Households"], "Categories": list(FIN_HH)}, felder=("Categories",))
    out["haushalt"] = {FIN_HH[k]: sorted([[x["d"], x["v"]] for x in rows if x["Categories"] == k]) for k in FIN_HH}
    rows = sc_tabelle(38100234, ab="1990-01", filter_={"Categories": list(FIN_SEK)}, felder=("Categories",))
    out["sektoren"] = {FIN_SEK[k]: sorted([[x["d"], x["v"]] for x in rows if x["Categories"] == k]) for k in FIN_SEK}
    rows = sc_tabelle(38100238, ab="1990-01", felder=("Categories",))
    out["haushalt_kredit"] = {}
    for k in sorted({x["Categories"] for x in rows}):
        out["haushalt_kredit"][k] = sorted([[x["d"], x["v"]] for x in rows if x["Categories"] == k])
    if not out["haushalt"].get("schuld_ek"): raise ValueError("Finanz: Haushaltsschulden leer")
    return out


# ---------------- Oberthema 8: Verbraucher ----------------
VB_HH = {"Household saving rate": "sparquote", "Household disposable income": "verfuegbar", "Household final consumption expenditure": "konsum",
         "Household net saving": "ersparnis", "Compensation of employees": "arbeitnehmerentgelt", "Personal income tax": "einkommensteuer"}


def vb_konto():
    rows = sc_zeilen(36100112, lambda r: r["Seasonal adjustment"].startswith("Seasonally") and r["Estimates"] in VB_HH and r["REF_DATE"] >= "1990",
                     felder=("Estimates",))
    return {VB_HH[k]: sorted([[x["d"], x["v"]] for x in rows if x["Estimates"] == k]) for k in VB_HH}


def vb_kategorien():
    z = zipfile.ZipFile(io.BytesIO(get_bytes(SC % 36100124, timeout=600)))
    name = [n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    rows, namen = [], set()
    for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")):
        namen.add(r["Estimates"])
        if r["Prices"] == "Current prices" and r["Seasonal adjustment"].startswith("Seasonally") and r["REF_DATE"] >= "1990" and r["VALUE"] not in ("", None):
            try: rows.append((r["Estimates"], r["REF_DATE"], float(r["VALUE"])))
            except ValueError: pass
    oben = sorted(n for n in namen if n + ", adjusting entry" in namen)
    out = {"summe": sorted([[d, v] for e, d, v in rows if e == "Household final consumption expenditure"]), "kategorien": {}}
    for n in oben:
        out["kategorien"][n] = sorted([[d, v] for e, d, v in rows if e == n])
    if not out["kategorien"]: raise ValueError("Konsumkategorien leer")
    return out


def vb_einzelhandel():
    rows = sc_zeilen(20100056, lambda r: r["Sales"] == "Total retail sales" and r["Adjustments"] == "Seasonally adjusted" and r["REF_DATE"] >= "2010-01",
                     felder=("North American Industry Classification System (NAICS)",))
    k = "North American Industry Classification System (NAICS)"
    out = {"prov": {}, "branchen": {}}
    for x in rows:
        x[k] = re.sub(r"\s*\[[^\]]*\]\s*$", "", x[k])
        if x[k] == "Retail trade" and (x["geo"] == "Canada" or x["geo"] in KURZ):
            out["prov"].setdefault("CA" if x["geo"] == "Canada" else KURZ[x["geo"]], []).append([x["d"], x["v"]])
        elif x["geo"] == "Canada":
            out["branchen"].setdefault(x[k], []).append([x["d"], x["v"]])
    for g in (out["prov"], out["branchen"]):
        for key in g: g[key].sort()
    if not out["prov"].get("CA"): raise ValueError("Einzelhandel leer")
    ec = sc_zeilen(20100056, lambda r: r["Sales"] == "Retail e-commerce sales" and r["GEO"] == "Canada" and r["Adjustments"] == "Seasonally adjusted"
                   and r["REF_DATE"] >= "2015-01", felder=("North American Industry Classification System (NAICS)",))
    out["ecommerce"] = sorted([[x["d"], x["v"]] for x in ec if re.sub(r"\s*\[[^\]]*\]\s*$", "", x[k]) == "Retail trade"])
    return out


def vb_stimmung():
    gl = get_json(VALET + "/lists/groups/json")["groups"]
    cand = sorted([(int(m.group(1)), int(m.group(2)), n) for n in gl for m in [re.fullmatch(r"CSCE_(\d{4})Q(\d)_C(\d+)", n)] if m and "indicator" in gl[n]["label"].lower()], reverse=True)
    out = {}
    if cand:
        gname = cand[0][2]
        d = get_json(VALET + "/groups/%s/json" % gname)["groupDetail"]["groupSeries"]
        ids = {v["label"]: k for k, v in d.items()}
        o = get_json(VALET + "/observations/group/%s/json?recent=200" % gname)["observations"]
        for lab, key in (("CSCE indicator", "csce"), ("Labour market index", "arbeit"), ("Financial health index", "finanzen"), ("Consumer spending index", "ausgaben")):
            if lab in ids:
                out[key] = sorted([[x["d"], float(x[ids[lab]]["v"])] for x in o if ids[lab] in x and x[ids[lab]].get("v") not in (None, "")])
        out["csce_gruppe"] = gname
    ob = get_json(VALET + "/observations/group/CES_C1/json?recent=200")["observations"]
    for key, sid in (("erw1", "CES_C1_SHORT_TERM"), ("erw2", "CES_C1_MID_TERM"), ("erw5", "CES_C1_LONG_TERM"), ("wahrn", "CES_C1_PERCEPTIONS")):
        out[key] = sorted([[x["d"], float(x[sid]["v"])] for x in ob if sid in x and x[sid].get("v") not in (None, "")])
    if not out.get("erw1"): raise ValueError("Stimmung leer")
    return out


def vb_grenze():
    """Reisende ueber die Grenze, monatlich, saisonbereinigt (24-10-0054), Kanada, Typ 'Travellers'."""
    k = "Traveller characteristics"
    wahl = {"Canadian residents returning from the United States of America": "kan_aus_usa", "Canadian residents returning from the United States of America, land, automobile": "kan_usa_auto",
            "Canadian residents returning from the United States of America, air": "kan_usa_flug", "United States of America residents entering Canada": "us_nach_kan",
            "Canadian residents returning from countries other than the United States of America": "kan_aus_uebrige"}
    rows = sc_tabelle(24100054, ab="2015-01", filter_={k: list(wahl), "Traveller type": ["Travellers"]}, felder=(k,))
    out = {wahl[n]: sorted([[x["d"], x["v"]] for x in rows if x["geo"] == "Canada" and x[k] == n]) for n in wahl}
    if not out["kan_aus_usa"]: raise ValueError("Grenzreisen leer")
    return out


def vb_einkommen():
    """Woher das Einkommen der Haushalte kommt (36-10-0112, saisonbereinigt, Jahresrate, Mio. CAD). Namen wiederholen sich (Transfers), daher Block je Reihenfolge der CSV."""
    z = zipfile.ZipFile(io.BytesIO(get_bytes(SC % 36100112, timeout=600)))
    name = [n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    gew = {"Compensation of employees": "arbeit", "Plus: net mixed income": "selbst", "Rental income of households": "miete", "Property income received": "vermoegen",
           "Employment insurance benefits": "ei", "Social security benefits": "sozial", "Other benefits": "sonst_leist", "Equals: household disposable income": "verfuegbar"}
    ser, blk = {}, None
    for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")):
        if not r["Seasonal adjustment"].startswith("Seasonally") or r["REF_DATE"] < "1990" or r["VALUE"] in ("", None): continue
        e = r["Estimates"]
        if e == "Compensation of employees": blk = None
        elif e == "Plus: current transfers received": blk = "recv"
        elif e == "Less: current transfers paid": blk = "paid"
        elif e == "Plus: net capital transfers received": blk = "cap"
        key = gew.get(e)
        if key is None and blk == "recv":
            key = {"From non-profit institutions serving households": "t_npish", "From corporations": "t_firmen", "From non-residents": "t_ausland"}.get(e)
        if key is None: continue
        try: ser.setdefault(key, []).append([r["REF_DATE"], float(r["VALUE"])])
        except ValueError: pass
    for k in ser: ser[k].sort()
    if not ser.get("arbeit"): raise ValueError("Einkommen leer")
    return {"serien": ser}


def vb_vermoegen():
    """Woraus das Vermoegen der Haushalte besteht (36-10-0580, Sektor Haushalte, Marktwerte, Mio. CAD, quartalsweise)."""
    z = zipfile.ZipFile(io.BytesIO(get_bytes(SC % 36100580, timeout=600)))
    name = [n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    roh, sektion = {}, {}
    for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")):
        if r["Sectors"] != "Households" or r["Valuation"] != "Market value" or r["REF_DATE"] < "2010": continue
        d, c = r["REF_DATE"], r["Categories"]
        if c == "Total assets": sektion[d] = "a"
        elif c == "Liabilities and net worth": sektion[d] = "p"
        try: v = float(r["VALUE"])
        except ValueError: continue
        roh[(d, sektion.get(d, "a"), c)] = v
    daten = sorted({k[0] for k in roh})
    if not daten: raise ValueError("Vermoegen leer")
    def s_(sec, c): return {d: roh[(d, sec, c)] for d in daten if (d, sec, c) in roh}
    A = lambda c: s_("a", c)
    Pp = lambda c: s_("p", c)
    wohn = {d: A("Dwellings").get(d, 0) + A("Land underlying dwellings").get(d, 0) for d in daten}
    out = {"aktiva": {}, "passiva": {}}
    def put(grp, key, dct): out[grp][key] = [[d, round(dct[d], 0)] for d in daten if d in dct]
    put("aktiva", "wohnimmobilien", wohn)
    put("aktiva", "konsumgueter", A("Consumer durables"))
    put("aktiva", "sonst_sach", {d: A("Non-financial assets").get(d, 0) - wohn[d] - A("Consumer durables").get(d, 0) for d in daten})
    put("aktiva", "einlagen", A("Total currency and deposits"))
    put("aktiva", "aktien_fonds", A("Equity and investment fund shares"))
    put("aktiva", "renten", A("Life insurance and pensions"))
    put("aktiva", "anleihen", A("Debt securities"))
    put("aktiva", "sonst_fin", {d: A("Total financial assets").get(d, 0) - A("Total currency and deposits").get(d, 0) - A("Equity and investment fund shares").get(d, 0)
                                 - A("Life insurance and pensions").get(d, 0) - A("Debt securities").get(d, 0) for d in daten})
    put("aktiva", "gesamt", A("Total assets"))
    put("aktiva", "finanz_gesamt", A("Total financial assets"))
    put("passiva", "hypotheken", Pp("Mortgages"))
    put("passiva", "konsumkredit", Pp("Consumer credit"))
    put("passiva", "sonst_kredite", Pp("Non-mortgage loans"))
    put("passiva", "sonst_verb", {d: Pp("Total financial liabilities").get(d, 0) - Pp("Mortgages").get(d, 0) - Pp("Consumer credit").get(d, 0) - Pp("Non-mortgage loans").get(d, 0) for d in daten})
    put("passiva", "verb_gesamt", Pp("Total financial liabilities"))
    put("passiva", "netto", Pp("Net worth"))
    if not out["aktiva"]["gesamt"] or not out["passiva"]["netto"]: raise ValueError("Vermoegen unvollstaendig")
    out["stand"] = daten[-1]
    return out


def verbraucher(alt=None):
    alt = alt or {}
    out, fehler = {}, {}
    for n, f in (("konto", vb_konto), ("konsum", vb_kategorien), ("einzelhandel", vb_einzelhandel), ("stimmung", vb_stimmung), ("grenze", vb_grenze),
                 ("einkommen", vb_einkommen), ("vermoegen", vb_vermoegen)):
        try: out[n] = f()
        except Exception as e:
            fehler[n] = str(e)[:140]; print("FEHLER Verbraucher", n, e, flush=True)
            if n in ("einkommen", "vermoegen") and alt.get(n) is not None: out[n] = alt[n]
    out["_fehler"] = fehler
    if not out.get("konto"): raise ValueError("Verbraucher: keine Kontodaten")
    return out


# ---------------- Oberthema 9: Umwelt und Klima ----------------
UM_TYP = {"Total all types of electricity generation": "gesamt", "Hydraulic turbine": "wasser", "Nuclear steam turbine": "kern", "Wind power turbine": "wind", "Solar": "solar",
          "Total electricity production from combustible fuels": "brennstoffe", "Tidal power turbine": "gezeiten", "Other types of electricity generation": "sonstige"}


def um_strom():
    k = "Type of electricity generation"
    rows = sc_zeilen(25100015, lambda r: r["Class of electricity producer"].startswith("Total all classes") and r[k] in UM_TYP and r["REF_DATE"] >= "2008-01", felder=(k,))
    out = {"canada": {}, "mix12": {}}
    for n, kz in UM_TYP.items():
        out["canada"][kz] = sorted([[x["d"], x["v"]] for x in rows if x["geo"] == "Canada" and x[k] == n])
    letzter = max(r["d"] for r in rows if r["geo"] == "Canada")
    mon12 = sorted({r["d"] for r in rows if r["geo"] == "Canada"})[-12:]
    for geo in ["Canada"] + PROV:
        sub = {}
        for n, kz in UM_TYP.items():
            sub[kz] = round(sum(x["v"] for x in rows if x["geo"] == geo and x[k] == n and x["d"] in mon12), 1)
        if sub.get("gesamt"): out["mix12"]["CA" if geo == "Canada" else KURZ[geo]] = sub
    out["von"], out["bis"] = mon12[0], mon12[-1]
    if not out["canada"]["gesamt"]: raise ValueError("Strom leer")
    return out


def um_thg():
    z = zipfile.ZipFile(io.BytesIO(get_bytes(SC % 38100097, timeout=600)))
    name = [n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    rows = []
    for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")):
        if r["VALUE"] in ("", None): continue
        try: rows.append((r["REF_DATE"], r["GEO"], r["Sector"].strip(), float(r["VALUE"]), r["UOM"], r["SCALAR_FACTOR"]))
        except ValueError: pass
    jahr = max(x[0] for x in rows)
    out = {"jahr": jahr, "einheit": rows[0][4] + " " + rows[0][5], "prov": {}, "sektoren": []}
    for geo in ["Canada"] + PROV:
        out["prov"]["CA" if geo == "Canada" else KURZ[geo]] = sorted([[x[0], x[3]] for x in rows if x[1] == geo and x[2] == "Total, industries and households"])
    ca = [x for x in rows if x[0] == jahr and x[1] == "Canada" and not x[2].startswith("Total")]
    out["sektoren"] = sorted([[x[2], x[3]] for x in ca], key=lambda t: -t[1])[:25]
    # Summe aller Branchen- und Haushaltszeilen entspricht dem Gesamtwert der UNFCCC-Meldung (Gesamt "Branchen und Haushalte" ist davor, ohne Abgleich)
    un = [x for x in rows if x[0] == jahr and x[1] == "Canada" and x[2].startswith("Total, United Nations")]
    out["unfccc"] = un[0][3] if un else None
    if not out["prov"].get("CA"): raise ValueError("THG leer")
    return out


OWID_ENERGIE = "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"
OWID_CO2 = "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv"


def owid_zeilen(url):
    t = get_bytes(url, timeout=300).decode("utf-8")
    return [x for x in csv.DictReader(io.StringIO(t)) if x["country"] == "Canada"]


def owid_reihe(rows, spalte, ab=1985, faktor=1.0, runden=2):
    out = []
    for x in rows:
        v = x.get(spalte)
        if v not in (None, "") and int(x["year"]) >= ab: out.append([int(x["year"]), round(float(v) * faktor, runden)])
    out.sort()
    return out


def um_mix(en):
    """Strommix nach Quelle (Anteile in %), Our World in Data auf Basis von Ember und Energy Institute."""
    spalten = [("Kohle", "coal_share_elec"), ("Öl", "oil_share_elec"), ("Gas", "gas_share_elec"), ("Kernkraft", "nuclear_share_elec"), ("Wasserkraft", "hydro_share_elec"),
               ("Wind", "wind_share_elec"), ("Solar", "solar_share_elec"), ("Biomasse", "biofuel_share_elec")]
    reihen = [{"n": n, "r": owid_reihe(en, c)} for n, c in spalten]
    reihen = [r for r in reihen if len(r["r"]) > 5]
    if len(reihen) < 5: raise ValueError("Strommix zu kurz")
    return {"reihen": reihen, "erzeugung": owid_reihe(en, "electricity_generation", 1985, 1.0, 1),
            "quelle": "Our World in Data auf Basis von Ember und Energy Institute (Statistical Review of World Energy), Anteile an der Stromerzeugung",
            "link": "https://ourworldindata.org/electricity-mix"}


def um_bilanz_sc():
    """Energiebilanz Kanada aus Statistics Canada 25-10-0029 (Terajoule, jaehrlich): Produktion, Importe, Exporte je Energietraeger als Bruttostroeme."""
    z = zipfile.ZipFile(io.BytesIO(get_bytes(SC % 25100029, timeout=600)))
    name = [n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n][0]
    tab = {}
    for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")):
        if r["GEO"] != "Canada" or r["VALUE"] in ("", None): continue
        try: tab[(r["REF_DATE"], r["Fuel type"], r["Supply and demand characteristics"])] = float(r["VALUE"])
        except ValueError: pass
    P = "Primary energy"
    jahre = sorted({k[0] for k in tab if k[1] == P and k[2] == "Production" and (k[0], P, "Imports") in tab and (k[0], P, "Exports") in tab and (k[0], P, "Availability") in tab})
    if not jahre: raise ValueError("Energiebilanz leer")
    y = jahre[-1]
    pj = lambda v: round(v / 1000.0, 1)
    g = lambda yy, f, c: tab.get((yy, f, c), 0.0)
    prim = [("Rohöl", "Crude oil"), ("Erdgas", "Natural gas"), ("Erdgasflüssigkeiten (NGL)", "Gas plant natural gas liquids (NGLs)"), ("Kohle", "Total coal"),
            ("Strom aus Wasser, Kernkraft und anderen Erneuerbaren (Primärstrom)", "Primary electricity, hydro, nuclear, and other renewables"), ("Erneuerbare Brennstoffe (Biokraftstoffe, Holz)", "Renewable fuels")]
    sek = [("Raffinierte Erdölprodukte (Sekundärenergie, nicht in der Summe oben)", "Total refined petroleum products"), ("Koks (Sekundärenergie, nicht in der Summe oben)", "Coke")]
    def teil(n, f):
        return {"n": n, "prod": pj(g(y, f, "Production")), "imp": pj(g(y, f, "Imports")), "exp": pj(g(y, f, "Exports")), "einh": "PJ"}
    br = [teil(n, f) for n, f in prim] + [teil(n, f) for n, f in sek]
    prod, imp, exp, verf = g(y, P, "Production"), g(y, P, "Imports"), g(y, P, "Exports"), g(y, P, "Availability")
    reihe = []
    for yy in jahre:
        av = g(yy, P, "Availability")
        if av and int(yy) >= 1995: reihe.append([int(yy), round((g(yy, P, "Imports") - g(yy, P, "Exports")) / av * 100, 1)])
    return {"jahr": int(y), "einheit": "PJ", "gesamt": {"prod": pj(prod), "imp": pj(imp), "exp": pj(exp), "netto": pj(imp - exp), "verbrauch": pj(verf),
                                                    "abh": round((imp - exp) / verf * 100, 1)},
            "brennstoffe": br, "abh_reihe": reihe, "quelle": "Statistics Canada, Tabelle 25-10-0029 (Angebot und Nachfrage von Primär- und Sekundärenergie, Terajoule, jährlich)",
            "link": "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510002901"}


def um_co2(co):
    spalten = [("Gesamt", "co2"), ("Kohle", "coal_co2"), ("Öl", "oil_co2"), ("Gas", "gas_co2"), ("Zement", "cement_co2"), ("Abfackeln (Flaring)", "flaring_co2"),
               ("Sonstige Industrie", "other_industry_co2"), ("Mit Landnutzung", "co2_including_luc"), ("Je Einwohner (t)", "co2_per_capita")]
    reihen = {n: owid_reihe(co, c, 1990, 1.0, 2) for n, c in spalten}
    if len(reihen["Gesamt"]) < 10: raise ValueError("CO2 leer")
    return {"reihen": reihen, "quelle": "Global Carbon Project (Fossile CO2-Emissionen) über Our World in Data", "link": "https://ourworldindata.org/co2/country/canada"}


def umwelt(alt=None):
    alt = alt or {}
    out, fehler = {}, {}
    for n, f in (("strom", um_strom), ("thg", um_thg)):
        try: out[n] = f()
        except Exception as e:
            fehler[n] = str(e)[:140]; print("FEHLER Umwelt", n, e, flush=True)
            if alt.get(n) is not None: out[n] = alt[n]
    try:
        en = owid_zeilen(OWID_ENERGIE)
        try: out["mix"] = um_mix(en); print("OK umwelt mix", flush=True)
        except Exception as e:
            fehler["mix"] = str(e)[:140]; print("FEHLER Umwelt mix", e, flush=True)
            if alt.get("mix") is not None: out["mix"] = alt["mix"]
    except Exception as e:
        fehler["energie"] = str(e)[:140]; print("FEHLER Umwelt energie", e, flush=True)
        if alt.get("mix") is not None: out["mix"] = alt["mix"]
    try: out["bilanz"] = um_bilanz_sc(); print("OK umwelt bilanz", flush=True)
    except Exception as e:
        fehler["bilanz"] = str(e)[:140]; print("FEHLER Umwelt bilanz", e, flush=True)
        if alt.get("bilanz") is not None and alt["bilanz"].get("einheit") == "PJ": out["bilanz"] = alt["bilanz"]
    try: out["co2"] = um_co2(owid_zeilen(OWID_CO2)); print("OK umwelt co2", flush=True)
    except Exception as e:
        fehler["co2"] = str(e)[:140]; print("FEHLER Umwelt co2", e, flush=True)
        if alt.get("co2") is not None: out["co2"] = alt["co2"]
    out["_fehler"] = fehler
    if not out.get("strom") and not out.get("thg") and not out.get("mix"): raise ValueError("Umwelt leer")
    return out


# ---------------- Oberthema 1: Politik ----------------
def politik():
    """Abgeordnete des Unterhauses (ourcommons.ca XML): Sitze je Partei und je Provinz."""
    t = get_bytes("https://www.ourcommons.ca/members/en/search/xml").decode("utf-8")
    mem = re.findall(r"<MemberOfParliament>(.*?)</MemberOfParliament>", t, flags=re.S)
    if len(mem) < 300: raise ValueError("Abgeordnetenliste zu kurz: %d" % len(mem))
    partei, prov, ab = {}, {}, ""
    for m in mem:
        p = re.search(r"<CaucusShortName>(.*?)</CaucusShortName>", m).group(1)
        pr = re.search(r"<ConstituencyProvinceTerritoryName>(.*?)</ConstituencyProvinceTerritoryName>", m).group(1)
        partei[p] = partei.get(p, 0) + 1
        prov.setdefault(pr, {})
        prov[pr][p] = prov[pr].get(p, 0) + 1
    return {"abgeordnete": len(mem), "sitze_gesamt": 343, "partei": partei, "prov": prov,
            "stand": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"), "quelle": "https://www.ourcommons.ca/members/en/search/xml"}


# ---------------- Oberthema 11: Immobilien ----------------
IMM_CMA = ["Toronto, Ontario", "Vancouver, British Columbia", "Montréal, Quebec", "Calgary, Alberta", "Edmonton, Alberta", "Ottawa-Gatineau, Ontario/Quebec",
           "Winnipeg, Manitoba", "Halifax, Nova Scotia", "Québec, Quebec", "Victoria, British Columbia", "Saskatoon, Saskatchewan", "Regina, Saskatchewan",
           "Kitchener-Cambridge-Waterloo, Ontario", "Hamilton, Ontario", "London, Ontario", "St. John's, Newfoundland and Labrador"]


def imm_cma_namen(rows):
    """CMA-Namen in StatCan-Tabellen sind teils mit/ohne Akzent und Teilregionen; nimmt exakte Treffer, sonst Vorsatz."""
    alle = sorted({r["geo"] for r in rows})
    out = {}
    for c in IMM_CMA:
        if c in alle: out[c] = c; continue
        stamm = c.split(",")[0].split("-")[0].replace("é", "e").replace("Q", "Q")
        tr = [a for a in alle if a.replace("é", "e").startswith(stamm) and a.endswith(c.split(",")[-1].strip())]
        if tr: out[c] = tr[0]
    return out


def imm_preise():
    rows = sc_tabelle(18100205, ab="1981-01", filter_={"New housing price indexes": ["Total (house and land)"]})
    geos = {"Canada": "Canada"}
    for p in PROV: geos[p] = p
    na = imm_cma_namen(rows)
    out = {"kanada": None, "prov": {}, "cma": {}}
    g = reihe_je(rows, lambda r: r["geo"])
    out["kanada"] = g.get("Canada")
    for p in PROV:
        if p in g: out["prov"][KURZ[p]] = g[p]
    for c, n in na.items():
        if n in g: out["cma"][c] = g[n]
    if not out["kanada"]: raise ValueError("NHPI leer")
    return out


def imm_miete():
    rows = sc_tabelle(34100133, ab="1990", filter_={"Type of structure": ["Apartment structures of six units and over"],
                      "Type of unit": ["Two bedroom units", "One bedroom units"]}, felder=("Type of unit",))
    na = imm_cma_namen(rows)
    out = {"zwei": {}, "eins": {}}
    for c, n in na.items():
        for k, t in (("zwei", "Two bedroom units"), ("eins", "One bedroom units")):
            r = sorted([[x["d"], x["v"]] for x in rows if x["geo"] == n and x["Type of unit"] == t])
            if r: out[k][c] = r
    return out


def imm_leerstand():
    rows = sc_tabelle(34100127, ab="1990")
    na = imm_cma_namen(rows)
    out = {}
    for c, n in na.items():
        r = sorted([[x["d"], x["v"]] for x in rows if x["geo"] == n])
        if r: out[c] = r
    ge = sorted({x["geo"] for x in rows if x["geo"].startswith("Census metropolitan") or x["geo"] == "Canada"})
    if "Census metropolitan areas" in ge:
        out["Alle CMA"] = sorted([[x["d"], x["v"]] for x in rows if x["geo"] == "Census metropolitan areas"])
    return out


def imm_bau():
    """Baubeginne: monatlich, saisonbereinigt, Jahresrate (34-10-0158)."""
    out = {"starts": {}}
    g = reihe_je(sc_tabelle(34100158, ab="1990-01"), lambda r: r["geo"])
    for geo, r in g.items():
        if geo == "Canada": out["starts"]["CA"] = r
        elif geo in KURZ: out["starts"][KURZ[geo]] = r
    if not out["starts"].get("CA"): raise ValueError("Baubeginne leer")
    return out


def imm_zins():
    rows = sc_tabelle(34100145, ab="1990-01")
    return sorted([[r["d"], r["v"]] for r in rows])


def imm_unverkauft():
    rows = sc_tabelle(34100149, ab="2000-01", filter_={"Type of dwelling unit": ["Total units"]}, felder=("Completed dwelling units",))
    out = {}
    for k, t in (("unverkauft", "Unabsorbed inventory"), ("absorbiert", "Absorptions")):
        out[k] = sorted([[x["d"], x["v"]] for x in rows if x["geo"] == "Census metropolitan areas" and x["Completed dwelling units"] == t])
    return out


def imm_bevoelkerung():
    rows = sc_tabelle(17100009, ab="2000-01-01")
    g = reihe_je(rows, lambda r: r["geo"])
    out = {"CA": g.get("Canada")}
    for p in PROV:
        if p in g: out[KURZ[p]] = g[p]
    if not out["CA"]: raise ValueError("Bevoelkerung leer")
    return out


def xlsx_blatt(daten, blattname):
    """Liest ein Tabellenblatt einer xlsx-Datei (ohne Zusatzpakete) -> Liste von Zeilen (Listen aus Text/Zahlen/None)."""
    import xml.etree.ElementTree as ET
    z = zipfile.ZipFile(io.BytesIO(daten))
    M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rid = next(s.get(R + "id") for s in wb.find(M + "sheets") if s.get("name") == blattname)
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
            z_ = []
            for c in e.findall(M + "c"):
                col = re.match(r"[A-Z]+", c.get("r")).group(0)
                idx = 0
                for ch in col: idx = idx * 26 + ord(ch) - 64
                while len(z_) < idx - 1: z_.append(None)
                v = c.find(M + "v")
                if v is None: z_.append(None); continue
                if c.get("t") == "s": z_.append(ss[int(v.text)])
                elif c.get("t") in ("str", "inlineStr"): z_.append(v.text)
                else:
                    try: z_.append(float(v.text))
                    except Exception: z_.append(v.text)
            zeilen.append(z_)
            e.clear()
    return zeilen


# Grossstadtregion (StatCan-Name) -> Blatt der CREA-Datei (Gebiet des Immobilienverbands, deckt sich nicht genau mit der Grossstadtregion)
CMA_CREA = {"St. John's": "ST_JOHNS_NL", "Halifax": "HALIFAX_DARTMOUTH", "Fredericton": "FREDERICTON", "Moncton": "GREATER_MONCTON", "Saint John": "SAINT_JOHN_NB",
            "Montréal": "MONTREAL_CMA", "Québec": "QUEBEC_CMA", "Barrie": "BARRIE_AND_DISTRICT", "Belleville - Quinte West": "QUINTE_AND_DISTRICT", "Brantford": "BRANTFORD_REGION",
            "Greater Sudbury": "SUDBURY", "Guelph": "GUELPH_AND_DISTRICT", "Hamilton": "HAMILTON_BURLINGTON", "Kingston": "KINGSTON_AND_AREA",
            "Kitchener - Cambridge - Waterloo": "KITCHENER_WATERLOO", "London": "LONDON_ST_THOMAS", "Ottawa - Gatineau (Ontario part)": "OTTAWA",
            "Peterborough": "PETERBOROUGH_AND_KAWARTHAS", "St. Catharines - Niagara": "NIAGARA_REGION", "Toronto": "GREATER_TORONTO", "Windsor": "WINDSOR_ESSEX",
            "Winnipeg": "WINNIPEG", "Regina": "REGINA", "Saskatoon": "SASKATOON", "Calgary": "CALGARY", "Edmonton": "EDMONTON", "Chilliwack": "CHILLIWACK_AND_DISTRICT",
            "Vancouver": "GREATER_VANCOUVER", "Victoria": "VICTORIA", "Abbotsford - Mission": "FRASER_VALLEY"}
CREA_ZIP = "https://www.crea.ca/files/mls-hpi-data/MLS_HPI_DEC15-EN.zip"


def imm_karte():
    """Kaufpreise (CREA, MLS-HPI-Richtpreis, Monat) und Mieten (Statistics Canada 46-10-0092, Quartal) je Grossstadtregion fuer die Heatmap."""
    out = {"regionen": {}}
    # Kaufpreise
    z = zipfile.ZipFile(io.BytesIO(get_bytes(CREA_ZIP, timeout=300)))
    daten = z.read("Not Seasonally Adjusted (M).xlsx")
    letzter = None
    for cma, blatt in CMA_CREA.items():
        zl = [r for r in xlsx_blatt(daten, blatt) if r and isinstance(r[0], float)]
        if not zl: continue
        kopf = {k: i for i, k in enumerate(next(r for r in xlsx_blatt(daten, blatt) if r and r[0] == "Date"))}
        l = zl[-1]; d = datetime.date(1899, 12, 30) + datetime.timedelta(days=int(l[0]))
        vj = next((r for r in zl if (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(r[0]))).strftime("%Y-%m") == "%04d-%02d" % (d.year - 1, d.month)), None)
        def g(r, k):
            i = kopf.get(k)
            v = r[i] if r and i is not None and len(r) > i else None
            return round(v) if isinstance(v, float) else None
        out["regionen"].setdefault(cma, {})["preis"] = {"gebiet": blatt, "datum": d.strftime("%Y-%m"), "gesamt": g(l, "Composite_Benchmark"), "einfamilienhaus": g(l, "Single_Family_Benchmark"),
                                                        "wohnung": g(l, "Apartment_Benchmark"), "reihenhaus": g(l, "Townhouse_Benchmark"), "gesamt_vj": g(vj, "Composite_Benchmark")}
        if letzter is None or d.strftime("%Y-%m") > letzter: letzter = d.strftime("%Y-%m")
    out["preis_stand"] = letzter
    # Mieten
    rows = sc_tabelle(46100092, ab="2024-01", filter_={"Rental unit type": ["Apartment - 2 bedrooms", "Apartment - 1 bedroom"], "Estimates": ["Average asking rent", "Average paid rent"]},
                      felder=("Rental unit type", "Estimates"))
    suff = ", Census metropolitan area (CMA)"
    ids = {("Apartment - 2 bedrooms", "Average asking rent"): "zi2_angebot", ("Apartment - 2 bedrooms", "Average paid rent"): "zi2_bezahlt", ("Apartment - 1 bedroom", "Average asking rent"): "zi1_angebot"}
    mon = sorted({r["d"] for r in rows})
    for r in rows:
        if not r["geo"].endswith(suff): continue
        key = ids.get((r["Rental unit type"], r["Estimates"]))
        if not key: continue
        out["regionen"].setdefault(r["geo"][:-len(suff)], {}).setdefault("miete", {}).setdefault(key, []).append([r["d"], r["v"]])
    for v in out["regionen"].values():
        for k in v.get("miete", {}): v["miete"][k].sort()
    out["miete_stand"] = mon[-1] if mon else None
    if not any("preis" in v for v in out["regionen"].values()) or not any("miete" in v for v in out["regionen"].values()): raise ValueError("Karte: Preise oder Mieten leer")
    out["quelle_preis"] = "CREA, MLS Home Price Index (Richtpreis Gesamt, nicht saisonbereinigt, monatlich)"; out["quelle_miete"] = "Statistics Canada, Tabelle 46-10-0092 (Angebotsmiete und gezahlte Miete, experimentelle Schätzung)"
    return out


def immobilien(alt=None):
    alt = alt or {}
    out, fehler = {}, {}
    for n, f in (("preise", imm_preise), ("miete", imm_miete), ("leerstand", imm_leerstand), ("bau", imm_bau), ("zins", imm_zins),
                 ("unverkauft", imm_unverkauft), ("bevoelkerung", imm_bevoelkerung), ("karte", imm_karte)):
        try: out[n] = f()
        except Exception as e:
            fehler[n] = str(e)[:140]; print("FEHLER Immobilien", n, e, flush=True)
            if n == "karte" and alt.get("karte") is not None: out["karte"] = alt["karte"]
    out["_fehler"] = fehler
    if not out.get("preise"): raise ValueError("Immobilien: keine Preisdaten")
    return out


TEILE = {"zentralbank": zentralbank, "inflation": inflation, "arbeitsmarkt": arbeitsmarkt, "wirtschaft": wirtschaft, "handel": handel, "oel": oel, "immobilien": immobilien, "finanz": finanz, "verbraucher": verbraucher, "umwelt": umwelt, "politik": politik}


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
            daten[n] = TEILE[n](daten.get(n)) if n in ("umwelt", "immobilien", "verbraucher") else TEILE[n]()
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
