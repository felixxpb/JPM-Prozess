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


TEILE = {"zentralbank": zentralbank, "inflation": inflation, "arbeitsmarkt": arbeitsmarkt, "wirtschaft": wirtschaft, "handel": handel, "oel": oel}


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
