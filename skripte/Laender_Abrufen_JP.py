# -*- coding: utf-8 -*-
"""
Laender_Abrufen_JP.py - Datenabruf fuer die Laenderanalyse Japan (Stand 2026-12-30, Teil Zentralbank).

Quellen (am 2026-12-30 vom PC und vom GitHub-Server geprueft):
  - Bank of Japan, BOJ Time-Series Data Search API (https://www.stat-search.boj.or.jp/api/v1/, ohne Schluessel, Handbuch Stand 18.02.2026)
  - Finanzministerium (MOF), Zinssaetze japanischer Staatsanleihen (CSV, taeglich)
  - e-Stat API (Statistikamt, Verbraucherpreisindex 2025-Basis, Tabelle 0004052037); Schluessel aus der Umgebungsvariable ESTAT_APP_ID (nie ausgeben)
  - BoJ-Webseiten (Mitglieder des Policy Board, Sitzungstermine) und Wikipedia (Textabschnitte)
Jeder Teil ist einzeln abgesichert: faellt eine Quelle aus, bleibt der letzte gute Stand stehen.
Schreibt laender/daten/jp.js (window.JP_DATEN = {...}).
Aufruf: python -X utf8 Laender_Abrufen_JP.py [teil ...]   (ohne Teil: alles; LAENDER_DATEN setzt den Zielordner)
"""
import json, os, sys, re, io, csv, time, html, gzip, datetime, urllib.request, urllib.parse

HIER = os.path.dirname(os.path.abspath(__file__))
ZIEL = os.environ.get("LAENDER_DATEN") or os.path.normpath(os.path.join(HIER, "..", "laender", "daten"))
DATEI = os.path.join(ZIEL, "jp.js")
UA = {"User-Agent": "Mozilla/5.0 (JPM-Prozess Laenderanalyse)", "Accept-Encoding": "gzip"}
BOJ = "https://www.stat-search.boj.or.jp/api/v1/"
BOJW = "https://www.boj.or.jp"
WP = "https://en.wikipedia.org"


def get_bytes(url, wiederholen=3, timeout=120):
    letzte = None
    for i in range(wiederholen):
        try:
            d = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
            try:
                d = gzip.decompress(d)
            except Exception:
                pass
            return d
        except Exception as e:
            letzte = e
            time.sleep(2 + i * 4)
    raise letzte


def datum(code, freq):
    """BoJ-Datumscode -> ISO-Text (Monat 'JJJJ-MM', Tag 'JJJJ-MM-TT', Jahr 'JJJJ')."""
    s = str(code)
    if freq == "Q":
        return "%s-%02d" % (s[:4], int(s[4:6]) * 3)
    if freq == "D" or len(s) == 8:
        return "%s-%s-%s" % (s[:4], s[4:6], s[6:8])
    if len(s) == 6:
        return "%s-%s" % (s[:4], s[4:6])
    return s[:4]


def boj_reihen(db, codes, start, freq="M"):
    """Holt Zeitreihen der BoJ-API (gleiche Haeufigkeit je Aufruf). Rueckgabe {code: [[datum, wert], ...]} ohne leere Werte."""
    out = {c: [] for c in codes}
    pos = None
    for _ in range(40):
        u = BOJ + "getDataCode?format=json&lang=en&db=%s&code=%s&startDate=%s" % (db, urllib.parse.quote(",".join(codes), safe=",@"), start)
        if pos:
            u += "&startPosition=%s" % pos
        d = json.loads(get_bytes(u).decode("utf-8"))
        if d.get("STATUS") != 200:
            raise ValueError("BoJ-API %s: %s" % (db, d.get("MESSAGE")))
        for rs in d.get("RESULTSET", []):
            v = rs["VALUES"]
            for dt, w in zip(v["SURVEY_DATES"], v["VALUES"]):
                if w is not None:
                    out[rs["SERIES_CODE"]].append([datum(dt, freq), w])
        pos = d.get("NEXTPOSITION")
        if not pos:
            break
        time.sleep(1)
    return out


def runden(r, f=1.0, nd=3):
    return [[a, round(b * f, nd)] for a, b in r]


# ---------------- Teil: zentralbank ----------------
def jgb_rendite():
    """Monatsdurchschnitt der Renditen 2, 10 und 30 Jahre (Finanzministerium, taegliche CSV)."""
    t = get_bytes("https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv", timeout=180).decode("utf-8", "replace")
    zeilen = list(csv.reader(io.StringIO(t)))
    kopf = next(z for z in zeilen if z and z[0] == "Date")
    spalten = {n: kopf.index(n) for n in ("2Y", "10Y", "30Y")}
    sums = {n: {} for n in spalten}
    letzter = None
    for z in zeilen:
        if not z or not re.match(r"\d{4}/\d+/\d+$", z[0]):
            continue
        j, m, tg = [int(x) for x in z[0].split("/")]
        if j < 1990:
            continue
        letzter = "%04d-%02d-%02d" % (j, m, tg)
        for n, i in spalten.items():
            try:
                v = float(z[i])
            except Exception:
                continue
            a = sums[n].setdefault("%04d-%02d" % (j, m), [0.0, 0])
            a[0] += v
            a[1] += 1
    return {"r2": [[k, round(s / c, 3)] for k, (s, c) in sorted(sums["2Y"].items())],
            "r10": [[k, round(s / c, 3)] for k, (s, c) in sorted(sums["10Y"].items())],
            "r30": [[k, round(s / c, 3)] for k, (s, c) in sorted(sums["30Y"].items())], "letzter_tag": letzter}


def estat_cpi():
    """Verbraucherpreise Japan (2025-Basis, e-Stat 0004052037), Veraenderung zum Vorjahr in %, monatlich, ab 1991."""
    k = os.environ.get("ESTAT_APP_ID", "")
    if not k:
        raise ValueError("ESTAT_APP_ID fehlt")
    out = {}
    for key, cat in (("gesamt", "0001"), ("kern", "0161"), ("kernkern", "0178")):
        p = {"appId": k, "lang": "E", "statsDataId": "0004052037", "cdTab": "3", "cdCat01": cat, "cdArea": "00000", "cdTimeFrom": "1991000101", "limit": "100000", "metaGetFlg": "N", "annotationGetFlg": "N"}
        u = "https://api.e-stat.go.jp/rest/3.0/app/json/getStatsData?" + urllib.parse.urlencode(p)
        d = json.loads(get_bytes(u.replace(k, k)).decode("utf-8"))["GET_STATS_DATA"]
        if d["RESULT"]["STATUS"] != 0:
            raise ValueError("e-Stat: %s" % d["RESULT"].get("ERROR_MSG"))
        v = d["STATISTICAL_DATA"]["DATA_INF"]["VALUE"]
        if isinstance(v, dict):
            v = [v]
        reihe = []
        for x in v:
            c = x["@time"]
            m = int(c[6:8])
            if m == 0 or x["$"] in ("-", "***", "x"):
                continue
            reihe.append(["%s-%02d" % (c[:4], m), float(x["$"])])
        reihe.sort()
        out[key] = reihe
    return out


def wiki_text():
    ex = json.loads(get_bytes(WP + "/w/api.php?action=query&prop=extracts&explaintext=1&titles=Bank_of_Japan&format=json&exsectionformat=plain").decode("utf-8"))
    txt = list(ex["query"]["pages"].values())[0]["extract"]
    absaetze = [a.strip() for a in txt.split("\n\n\n")[0].split("\n") if a.strip()]

    def abschnitt(name):
        i = txt.find("\n" + name + "\n")
        if i < 0:
            return []
        j = txt.find("\n\n\n", i + len(name) + 2)
        return [a.strip() for a in txt[i + len(name) + 2: j if j > 0 else None].split("\n") if a.strip()]
    return {"einleitung": absaetze, "preisstabilitaet": abschnitt("Price stability"), "finanzsystem": abschnitt("Financial system stability"),
            "url": WP + "/wiki/Bank_of_Japan", "quelle": "Wikipedia, Bank of Japan"}


def mitglieder():
    t = get_bytes(BOJW + "/en/about/organization/policyboard/index.htm").decode("utf-8", "replace")
    s = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))
    i = s.find("Members of the Policy Board Governor")
    j = s.find("Related Releases", i)
    blk = s[i + len("Members of the Policy Board"): j]
    out = []
    for m in re.finditer(r"(Governor|Deputy Governor|Member of the Policy Board) ([A-Z]{2,}(?: [A-Z]{2,})*) ([A-Z][a-z]+)", blk):
        out.append({"amt": m.group(1), "familie": m.group(2).title(), "vorname": m.group(3)})
    if len(out) < 7:
        raise ValueError("Mitgliederliste unerwartet: %d" % len(out))
    return {"liste": out, "url": BOJW + "/en/about/organization/policyboard/index.htm", "quelle": "Bank of Japan, Policy Board (Members of the Policy Board)"}


def termine():
    t = get_bytes(BOJW + "/en/mopo/mpmsche_minu/index.htm").decode("utf-8", "replace")
    s = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))
    s = re.sub(r"\[PDF [^\]]*\]", "", s)
    s = re.sub(r"\s+", " ", s)
    monate = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "June": 6, "July": 7, "Aug": 8, "Sept": 9, "Oct": 10, "Nov": 11, "Dec": 12}
    out = {}
    for m in re.finditer(r"(20\d\d) Table : \1 Date of MPM(.*?)(?=Note: The time of release|\d{4} Table :|$)", s):
        jahr = int(m.group(1))
        rest = m.group(2)
        liste = []
        for r in re.finditer(r"([A-Z][a-z]{2,4})\.? (\d+) \([A-Za-z.]+\), (\d+) \([A-Za-z.]+\)((?: [A-Z][a-z]{2,4}\.? \d+ \([A-Za-z.]+\)| -)?)", rest):
            mo = monate.get(r.group(1))
            if not mo:
                continue
            ende = int(r.group(3))
            nach = r.group(4).strip()
            outlook = bool(re.match(r"%s\.? %d \(" % (r.group(1), ende), nach))
            liste.append({"d": "%04d-%02d-%02d" % (jahr, mo, ende), "von": "%04d-%02d-%02d" % (jahr, mo, int(r.group(2))), "outlook": outlook})
        out[str(jahr)] = liste
    if not out.get("2027"):
        raise ValueError("keine Termine 2027 gefunden")
    return {"jahre": out, "url": BOJW + "/en/mopo/mpmsche_minu/index.htm", "quelle": "Bank of Japan, Schedule of Monetary Policy Meetings"}


def fred_monat(serie):
    """Monatsreihe aus FRED (Monatsdurchschnitt), ab 1990. Schluessel aus FRED_API_KEY (nie ausgeben)."""
    k = os.environ.get("FRED_API_KEY", "")
    if not k:
        raise ValueError("FRED_API_KEY fehlt")
    u = "https://api.stlouisfed.org/fred/series/observations?" + urllib.parse.urlencode({"series_id": serie, "api_key": k, "file_type": "json", "observation_start": "1990-01-01", "frequency": "m", "aggregation_method": "avg"})
    d = json.loads(get_bytes(u).decode("utf-8"))
    out = []
    for o in d["observations"]:
        try:
            out.append([o["date"][:7], round(float(o["value"]), 3)])
        except Exception:
            pass
    if len(out) < 100:
        raise ValueError("FRED %s: zu wenige Werte" % serie)
    return out


def interventionen():
    """Eingriffe am Devisenmarkt (Finanzministerium, Historical Data CSV): Tageseintraege und Quartalssummen, Betraege in 100 Mio. Yen."""
    t = get_bytes("https://www.mof.go.jp/english/policy/international_policy/reference/feio/foreign_exchange_intervention_operations.csv", timeout=120).decode("cp932", "replace")
    tage, quartale, jahr = [], [], None
    mon = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}
    for z in csv.reader(io.StringIO(t)):
        if len(z) < 9:
            continue
        betrag = z[6].replace(",", "").strip()
        if re.fullmatch(r"(January|February|March|April|May|June|July|August|September|October|November|December|[A-Z][a-z]+) - [A-Za-z]+ \d{4}", z[3].strip()) and betrag.lstrip("-").isdigit():
            quartale.append([z[3].strip(), int(betrag)])
            continue
        if z[3].strip().isdigit():
            jahr = int(z[3])
        if z[4].strip() in mon and z[5].strip().isdigit() and betrag.lstrip("-").isdigit() and jahr:
            tage.append(["%04d-%02d-%02d" % (jahr, mon[z[4].strip()], int(z[5])), int(betrag), z[8].strip()])
    if len(tage) < 30:
        raise ValueError("Interventions-CSV unerwartet: %d Tage" % len(tage))
    monat = None
    try:
        idx = get_bytes("https://www.mof.go.jp/english/policy/international_policy/reference/feio/index.html", timeout=60).decode("utf-8", "replace")
        m = re.search(r'href="(?:https://www\.mof\.go\.jp/english/policy/international_policy/reference/feio/)?(monthly/\d+e\.html)"', idx)
        if m:
            u = "https://www.mof.go.jp/english/policy/international_policy/reference/feio/" + m.group(1)
            tx = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", get_bytes(u, timeout=60).decode("utf-8", "replace"))))
            mm = re.search(r"for the period from ([A-Z][a-z]+ \d+, \d{4}) through ([A-Z][a-z]+ \d+, \d{4})\s*[^\d¥￥]{0,6}[¥￥]\s*([\d,]+)", tx)
            if mm:
                monat = {"von": mm.group(1).strip(), "bis": mm.group(2).strip(), "betrag": int(mm.group(3).replace(",", "")), "url": u}
    except Exception as e:
        print("  Monatsmeldung uebersprungen:", repr(e)[:100])
    return {"tage": tage, "quartale": quartale, "monat": monat, "einheit": "100 Mio. Yen", "url": "https://www.mof.go.jp/english/policy/international_policy/reference/feio/index.html", "quelle": "Finanzministerium Japan, Foreign Exchange Intervention Operations (Historical Data)"}


FOF_SEKTOREN = [("zentralbank", "110"), ("banken", "120"), ("versicherung_pension", "130"), ("investmentfonds", "160"), ("staat", "420"), ("haushalte", "430"), ("ausland", "500"), ("gesamt", "700")]


def staatsanleihen_halter():
    """Flow of Funds (Bank of Japan, DB FF): Halter von 'Central government securities and FILP bonds', Bestand, Quartalsende, in Billionen Yen."""
    codes = ["FOF_FFAS%sA311" % c for _, c in FOF_SEKTOREN]
    d = boj_reihen("FF", codes, "199704", "Q")
    out = {k: runden(d["FOF_FFAS%sA311" % c], 1e-4) for k, c in FOF_SEKTOREN}
    if len(out["gesamt"]) < 40:
        raise ValueError("Flow of Funds: zu wenige Werte")
    return out


def inflationserwartung():
    """Tankan: Durchschnittliche Inflationserwartung der Unternehmen (allgemeine Preise, alle Unternehmen, alle Branchen), 1, 3 und 5 Jahre voraus."""
    cs = ["TK99F0000204HCQ00000", "TK99F0000205HCQ00000", "TK99F0000206HCQ00000"]
    d = boj_reihen("CO", cs, "200001", "Q")
    return {"j1": d[cs[0]], "j3": d[cs[1]], "j5": d[cs[2]]}


def zentralbank(alt=None):
    alt = alt or {}
    out = {}

    def teil(name, f):
        try:
            out[name] = f()
        except Exception as e:
            print("  Teil", name, "uebersprungen:", repr(e)[:160])
            out[name] = alt.get(name)
    BIO = 1e-4  # 100 Mio. Yen -> Billionen Yen
    def leitzins():
        r = boj_reihen("IR01", ["MADR1M"], "199001")
        c = boj_reihen("FM02", ["STRACLUCON"], "199001")
        t = boj_reihen("FM01", ["STRDCLUCON"], "202501", "D")
        return {"basic_loan_m": r["MADR1M"], "call_m": c["STRACLUCON"], "call_tag": t["STRDCLUCON"][-120:]}
    def bilanz():
        cs = ["MABJMTA", "MABJMA5B", "MABJMA003", "MABJMA004", "MABJMA002", "MABJMA32", "MABJMA12", "MABJML1", "MABJML11"]
        d = boj_reihen("BS01", cs, "199804")
        return {"summe": runden(d["MABJMTA"], BIO), "jgb": runden(d["MABJMA5B"], BIO), "etf": runden(d["MABJMA003"], BIO), "jreit": runden(d["MABJMA004"], BIO),
                "unternehmensanleihen": runden(d["MABJMA002"], BIO), "kredite": runden(d["MABJMA32"], BIO), "fremdwaehrung": runden(d["MABJMA12"], BIO),
                "banknoten": runden(d["MABJML1"], BIO), "girokonten": runden(d["MABJML11"], BIO)}
    def geldbasis():
        d = boj_reihen("MD01", ["MABS1AN11", "MABS1AN11@"], "199001")
        return {"niveau": runden(d["MABS1AN11"], BIO), "yoy": d["MABS1AN11@"]}
    def tankan():
        d = boj_reihen("CO", ["TK99F1000601GCQ01000", "TK99F2000601GCQ01000"], "199001", "Q")
        return {"gross_industrie": d["TK99F1000601GCQ01000"], "gross_dienste": d["TK99F2000601GCQ01000"]}
    def yen():
        d = boj_reihen("FM08", ["FXERM07"], "199001")
        return {"usdjpy": d["FXERM07"]}
    teil("yen", yen)
    teil("halter", staatsanleihen_halter)
    teil("erwartung", inflationserwartung)
    teil("usa", lambda: {"fedfunds": fred_monat("FEDFUNDS"), "rendite10": fred_monat("GS10"), "quelle": "FRED (Federal Reserve Board): FEDFUNDS und GS10, Monatsdurchschnitte"})
    teil("interventionen", interventionen)
    teil("zins", leitzins)
    teil("tankan", tankan)
    teil("bilanz", bilanz)
    teil("geldbasis", geldbasis)
    teil("rendite", jgb_rendite)
    teil("cpi", estat_cpi)
    teil("wiki", wiki_text)
    teil("mitglieder", mitglieder)
    teil("termine", termine)
    return out


# ---------------- Hilfen: xlsx ohne Zusatzpakete ----------------
def xlsx_blatt(daten, blattname):
    """Liest ein Tabellenblatt einer xlsx-Datei (nur Standardbibliothek) -> Liste von Zeilen (Text, Zahl oder None)."""
    import zipfile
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


# ---------------- Teil: inflation ----------------
INF_CODES = [("gesamt", "0001"), ("kern", "0161"), ("kernkern", "0178"), ("energie", "0167"), ("waren", "0202"), ("dienste", "0220"),
             ("nahrung", "0002"), ("wohnen", "0045"), ("licht_wasser", "0054"), ("hausrat", "0060"), ("kleidung", "0082"), ("gesundheit", "0107"),
             ("verkehr_komm", "0111"), ("bildung", "0118"), ("freizeit", "0122"), ("sonstiges", "0145"),
             ("nahrung_ohne_frisch", "0172"), ("frisch", "0157"), ("reis", "0004"), ("strom", "0056"), ("gas", "0057"), ("benzin", "7301")]


def estat_reihe(cat, area="00000", tab="3", von="1991000101"):
    k = os.environ.get("ESTAT_APP_ID", "")
    if not k:
        raise ValueError("ESTAT_APP_ID fehlt")
    p = {"appId": k, "lang": "E", "statsDataId": "0004052037", "cdTab": tab, "cdCat01": cat, "cdArea": area, "cdTimeFrom": von, "limit": "100000", "metaGetFlg": "N", "annotationGetFlg": "N"}
    d = json.loads(get_bytes("https://api.e-stat.go.jp/rest/3.0/app/json/getStatsData?" + urllib.parse.urlencode(p)).decode("utf-8"))["GET_STATS_DATA"]
    if d["RESULT"]["STATUS"] != 0:
        raise ValueError("e-Stat: %s" % d["RESULT"].get("ERROR_MSG"))
    v = d["STATISTICAL_DATA"]["DATA_INF"]["VALUE"]
    if isinstance(v, dict):
        v = [v]
    out = []
    for x in v:
        c = x["@time"]
        m = int(c[6:8])
        if m == 0 or x["$"] in ("-", "***", "x"):
            continue
        out.append(["%s-%02d" % (c[:4], m), float(x["$"])])
    out.sort()
    return out


def cpi_gewichte():
    """Gewichte (Japan, je 10.000) aus der Positionsliste des Statistikamts (2025-Basis)."""
    b = get_bytes("https://www.stat.go.jp/english/data/cpi/zuhyou/2025base-list.xlsx", timeout=120)
    zeilen = xlsx_blatt(b, "List")
    out, namen = {}, {}
    for r in zeilen[3:]:
        if len(r) > 11 and isinstance(r[11], float):
            code = (r[7] or r[8] or "")
            if isinstance(code, float):
                code = "%04d" % int(code)
            name = next((x for x in r[:7] if isinstance(x, str) and x.strip()), "")
            if code:
                out.setdefault(code, r[11] / 100.0)
                namen.setdefault(code, name.strip())
    return out, namen


def inflation(alt=None):
    alt = alt or {}
    out = {}

    def teil(name, f):
        try:
            out[name] = f()
        except Exception as e:
            print("  Teil", name, "uebersprungen:", repr(e)[:160])
            out[name] = alt.get(name)

    def reihen():
        return {k: estat_reihe(c) for k, c in INF_CODES}

    def tokyo():
        return {k: estat_reihe(c, "13100") for k, c in (("gesamt", "0001"), ("kern", "0161"), ("kernkern", "0178"))}

    def gew():
        w, n = cpi_gewichte()
        return {"prozent": {k: round(w[c], 2) for k, c in INF_CODES if c in w}, "namen": {k: n.get(c, "") for k, c in INF_CODES}}

    def erzeuger():
        d = boj_reihen("PR01", ["PRCG20_2200000000%", "PRCG20_2600000000%"], "199101")
        return {"erzeuger": d["PRCG20_2200000000%"], "import_yen": d["PRCG20_2600000000%"]}
    teil("reihen", reihen)
    teil("tokyo", tokyo)
    teil("gewichte", gew)
    teil("preise_bank", erzeuger)
    out["quelle"] = "e-Stat, 2025-Base Consumer Price Index (Tabelle 0004052037, Jahresrate); Statistikamt, Positionsliste 2025-Basis (Gewichte); Bank of Japan, PR01 (Erzeuger- und Importpreise)"
    out["url"] = "https://www.e-stat.go.jp/en/stat-search/files?stat_infid=000040520370"
    return out


TEILE = {"zentralbank": zentralbank, "inflation": inflation}


def lade_alt():
    try:
        t = open(DATEI, encoding="utf-8").read()
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except Exception:
        return {}


def main():
    teile = sys.argv[1:] or list(TEILE)
    d = lade_alt()
    for n in teile:
        try:
            d[n] = TEILE[n](d.get(n))
            fehl = [k for k, v in d[n].items() if v is None]
            print("OK ", n, "(ohne Daten: %s)" % ", ".join(fehl) if fehl else "")
        except Exception as e:
            print("FEHLER", n, repr(e)[:200])
    d["stand"] = datetime.date.today().isoformat()
    os.makedirs(ZIEL, exist_ok=True)
    open(DATEI, "w", encoding="utf-8").write("window.JP_DATEN = " + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + ";\n")


if __name__ == "__main__":
    main()
