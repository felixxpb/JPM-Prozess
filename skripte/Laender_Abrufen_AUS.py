# -*- coding: utf-8 -*-
"""
Laender_Abrufen_AUS.py - Datenabruf fuer die Laenderanalyse Australien (Stand 2026-12-03, Oberthema 2 Finanz, 3 Zentralbank, 4 Wirtschaft, 5 Handel, 6 Inflation, 7 Arbeitsmarkt, 11 Immobilien)

Holt (alles ohne Zugangsschluessel):
  - RBA-Statistiktabellen (CSV): A1 Bilanz, A2 Zinsbeschluesse, F1 Cash Rate taeglich, F2 Renditen,
    F5 Kreditzinsen, F11.1 Wechselkurse, D1 Kreditwachstum
  - RBA-Webseiten: Cash-Rate-Seite (Beschluesse mit Statement/Minutes-Links), Kalender (Sitzungstermine),
    Statement on Monetary Policy (Kurzfassung), Beschluss-Statement (Abstimmung, falls dort angegeben)
  - ABS Data API: Inflation (CPI, Jahresrate, monatlich), Arbeitslosenquote (Labour Force, monatlich)
  - ABS Arbeitsmarkt (Oberthema 7): Labour Force, Job Vacancies, WPI, Migration, Produktivitaet (Data API) und
    die Excel-Tabellen IAO1/IAO2 (Branche nach Geschlecht und Alter; nur neu geladen, wenn eine neue Ausgabe erscheint)
  - BIS: Verschuldung der privaten Haushalte
  - Finanz (Oberthema 2): APRA-Excel-Dateien (ADI monatlich/vierteljaehrlich, Super), BIS (Verschuldung, Schuldendienst),
    ABS Lending Indicators, RBA E2/D1/F5 (nur Server)
  - Immobilien (Oberthema 11): ABS Data API (Residential Dwellings, Lending Indicators, Building Approvals, Building Activity,
    Net Overseas Migration, Population, CPI Mieten, Census 2021 Median Miete)
  - Wirtschaft (Oberthema 4): ABS Data API (ANA_AGG, ANA_EXP, CAPEX, QBIS), ABS-Excel (ASNA 5204005 Branchen, GFS annual Staatsfinanzen),
    Budget 2026-27 (Word-Datei Statement 3), AEMO (Preis und Nachfrage je Region, Monatsdateien)
WICHTIG: Die RBA-Webseite sperrt Skripte vom PC aus (403), laesst aber den GitHub-Server durch.
Dieses Skript ist daher nur auf dem Server voll testbar. Jeder Teil ist einzeln abgesichert: faellt eine
Quelle aus, bleibt der letzte gute Stand stehen. Die Struktur der RBA-Dateien wird ins Protokoll geschrieben.
  - Politik (Oberthema 1): Wikidata (Amtsinhaber PM, Treasurer, Oppositionsfuehrer, Governor-General), Wikipedia (Sitzverteilung Haus und Senat),
    Server-Test aph.gov.au (Statuscodes im Schluessel politik.aph)
Schreibt laender/daten/aus.js (window.AUS_DATEN = {...}).
Aufruf: python -X utf8 Laender_Abrufen_AUS.py   (Umgebungsvariable LAENDER_DATEN setzt den Zielordner)
"""
import json, re, os, sys, html, csv, io, datetime, time, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
ZIEL = os.environ.get("LAENDER_DATEN") or os.path.normpath(os.path.join(HIER, "..", "laender", "daten"))
DATEI = os.path.join(ZIEL, "aus.js")
UA = {"User-Agent": "Mozilla/5.0 (JPM-Prozess Laenderanalyse)"}
RBA = "https://www.rba.gov.au"
MON = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
MONEN = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
         "september": 9, "october": 10, "november": 11, "december": 12}


def get(url, wiederholen=3):
    letzte = None
    for i in range(wiederholen):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read().decode("utf-8-sig", "replace")
        except Exception as e:
            letzte = e
            time.sleep(2 + i * 4)
    raise letzte


def text(seite):
    s = re.sub(r"(?s)<(script|style).*?</\1>", "", seite)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).replace("\xa0", " ").strip()


def datum(s):
    """'23-Jan-1990', '30/06/1969', '4 Nov 2026', '2026-11-04' -> 'JJJJ-MM-TT' oder None"""
    s = s.strip()
    m = re.fullmatch(r"(\d{1,2})[-/ ]([A-Za-z]{3})[a-z]*[-/ ](\d{4})", s)
    if m and m.group(2).lower() in MON:
        return "%s-%02d-%02d" % (m.group(3), MON[m.group(2).lower()], int(m.group(1)))
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return "%s-%02d-%02d" % (m.group(3), int(m.group(2)), int(m.group(1)))
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    return s if m else None


# ---------------- RBA-Tabellen (CSV) ----------------
def rba_tabelle(name):
    """Liest eine RBA-CSV-Tabelle. Rueckgabe: {Series-ID: {"n": Titel, "r": [[Datum, Wert-oder-Text], ...]}}"""
    zeilen = list(csv.reader(io.StringIO(get("%s/statistics/tables/csv/%s-data.csv" % (RBA, name)))))
    titel = ids = None
    start = None
    for i, z in enumerate(zeilen):
        if z and z[0] == "Title": titel = z
        if z and z[0] == "Series ID":
            ids = z; start = i + 1; break
    if not ids: raise ValueError(name + ": Kopf nicht erkannt")
    print("TABELLE", name, "Spalten:", [(ids[j], titel[j][:40]) for j in range(1, min(len(ids), 30))], flush=True)
    out = {ids[j]: {"n": titel[j], "r": []} for j in range(1, len(ids))}
    for z in zeilen[start:]:
        if not z or not z[0]: continue
        d = datum(z[0])
        if not d: continue
        for j in range(1, min(len(z), len(ids))):
            v = z[j].strip()
            if v == "": continue
            try: out[ids[j]]["r"].append([d, float(v)])
            except ValueError: out[ids[j]]["r"].append([d, v])
    return out


def monatsende(r):
    m = {}
    for d, v in r:
        if isinstance(v, float): m[d[:7]] = [d, v]
    return [m[k] for k in sorted(m)]


def finde(tab, ids, teile=()):
    """Waehlt eine Reihe nach Series-ID, sonst nach Titel (alle 'teile' muessen im Titel stehen)."""
    for i in ids:
        if i in tab and tab[i]["r"]: return i, tab[i]
    for i, s in tab.items():
        if teile and all(t.lower() in s["n"].lower() for t in teile) and s["r"]: return i, s
    raise ValueError("Reihe nicht gefunden: " + "/".join(list(ids) + list(teile)))


def reihe(tab, ids, teile=(), ab="1990-01-01", monat=True):
    i, s = finde(tab, ids, teile)
    r = [[d, v] for d, v in s["r"] if isinstance(v, float) and d >= ab]
    if monat: r = monatsende(r)
    return {"id": i, "n": s["n"], "r": r}


# ---------------- Zinsbeschluesse (A2) ----------------
def beschluesse():
    t = rba_tabelle("a2")
    i, aend = finde(t, ["ARBAMPCCCR"], ["change", "cash rate target"])
    j, neu = finde(t, ["ARBAMPCNCRT"], ["new cash rate target"])
    out = []
    for d, v in neu["r"]:
        zahl = v
        if isinstance(v, str):  # vor Aug 1990: Spanne "17.00 to 17.50" -> Mitte
            z = re.findall(r"-?\d+\.\d+", v)
            if not z: continue
            zahl = sum(float(x) for x in z) / len(z)
        a = next((w for dd, w in aend["r"] if dd == d), None)
        if isinstance(a, str):
            z = re.findall(r"-?\d+\.\d+", a); a = sum(float(x) for x in z) / len(z) if z else None
        out.append([d, round(zahl, 2), a])
    if not out: raise ValueError("A2 leer")
    return out  # [Datum, neuer Zielsatz, Aenderung]


# ---------------- Cash-Rate-Seite: Beschluesse mit Statement-/Minutes-Links ----------------
def cashseite():
    s = get(RBA + "/statistics/cash-rate/")
    res = []
    for tr in re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", s):
        zellen = re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", tr)
        if len(zellen) < 3: continue
        d = datum(text(zellen[0]))
        if not d: continue
        links = {}
        for h, t in re.findall(r'(?s)<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', tr):
            t = text(t).lower()
            if "statement" in t: links["statement"] = h
            elif "minutes" in t: links["minutes"] = h
        try:
            aend = float(text(zellen[1]).replace("+", ""))
            satz = float(text(zellen[2]))
        except ValueError:
            continue
        res.append({"d": d, "aend": aend, "satz": satz,
                    "statement": (RBA + links["statement"]) if links.get("statement", "").startswith("/") else links.get("statement"),
                    "minutes": (RBA + links["minutes"]) if links.get("minutes", "").startswith("/") else links.get("minutes")})
    if not res: raise ValueError("Cash-Rate-Seite: keine Zeilen erkannt")
    return sorted(res, key=lambda x: x["d"], reverse=True)[:40]


# ---------------- Sitzungstermine (Kalender) ----------------
def _sitzungen(t):
    res = []
    for m in re.finditer(r"Monetary Policy Board Meeting(?: Monetary Policy Decision)? (\d{1,2})(?: ([A-Z][a-z]+))?\s*[–-]\s*(\d{1,2}) ([A-Z][a-z]+) (20\d\d)", t):
        m2 = MONEN.get(m.group(4).lower()); m1 = MONEN.get((m.group(2) or m.group(4)).lower())
        if not m1 or not m2: continue
        jahr = int(m.group(5))
        res.append({"von": "%04d-%02d-%02d" % (jahr, m1, int(m.group(1))), "bis": "%04d-%02d-%02d" % (jahr, m2, int(m.group(3)))})
    return res


def termine():
    res = []
    for u in ("/schedules-events/calendar/?topics=mone", "/schedules-events/calendar/"):
        try:
            t = text(get(RBA + u))
            neu = _sitzungen(t)
            print("TERMINE", u, "Seitenlaenge", len(t), "Sitzungen", len(neu), flush=True)
            res += neu
        except Exception as e:
            print("TERMINE Fehler", u, e, flush=True)
    # Fallback: kommende Protokoll-Daten (Datei heisst nach dem ersten Sitzungstag)
    try:
        s = get(RBA + "/monetary-policy/rba-board-minutes/%d/" % datetime.date.today().year)
        for d in re.findall(r"/rba-board-minutes/20\d\d/(20\d\d-\d\d-\d\d)\.html", s):
            bis = datetime.date.fromisoformat(d)   # Dateiname = Beschlusstag (zweiter Sitzungstag)
            res.append({"von": (bis - datetime.timedelta(days=1)).isoformat(), "bis": d})
    except Exception as e:
        print("TERMINE Protokollliste Fehler", e, flush=True)
    seen, out = set(), []
    for x in sorted(res, key=lambda x: x["bis"]):
        if x["bis"] not in seen: seen.add(x["bis"]); out.append(x)
    print("TERMINE gefunden:", len(out), [x["bis"] for x in out][-8:], flush=True)
    if not out: raise ValueError("keine Sitzungstermine erkannt")
    return out


# ---------------- Abstimmung im Board (Statement des letzten Beschlusses) ----------------
def abstimmung(cash):
    """Sucht im Beschluss-Statement nach der Aufzeichnung der Stimmen. Findet sich keine, bleibt das Feld leer."""
    for b in cash[:2]:
        if not b.get("statement"): continue
        t = text(get(b["statement"]))
        sat = re.split(r"(?<=[a-z%)])\.\s+(?=[A-Z“])", t)
        i = next((k for k, x in enumerate(sat) if re.search(r"(?i)voted|by majority|unanimous|vote was", x)), None)
        print("STATEMENT", b["d"], b["statement"], "Laenge", len(t), "| Abstimmung:", sat[i][:300] if i is not None else "nicht gefunden", flush=True)
        if i is not None:
            teil = [sat[i]]
            for x in sat[i + 1:i + 4]:
                if re.search(r"(?i)voted|members? (?:voted|preferred)", x): teil.append(x)
                else: break
            satz = ". ".join(x.strip().rstrip(".") for x in teil) + "."
            zahl = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
            gruppen = [{"n": zahl[g.group(1).lower()], "text": g.group(2).strip()}
                       for g in re.finditer(r"(?i)(one|two|three|four|five|six|seven|eight|nine) members? voted to ((?:[^;.]|\.(?=\d))+)", satz)]
            return {"d": b["d"], "satz": satz, "url": b["statement"], "gruppen": gruppen}
    return None


# ---------------- Statement on Monetary Policy ----------------
def smp():
    s = get(RBA + "/publications/smp/")
    links = sorted(set(re.findall(r'href="(/publications/smp/20\d\d/[a-z]{3}/)"', s)),
                   key=lambda h: (int(re.search(r"/(20\d\d)/", h).group(1)), MON.get(re.search(r"/20\d\d/([a-z]{3})/", h).group(1), 0)), reverse=True)
    if not links: raise ValueError("kein SMP-Link")
    url = RBA + links[0]
    t = text(get(url))
    m = re.search(r"Statement on Monetary Policy [–-] ([A-Z][a-z]+ 20\d\d) In Brief (.{100,900}?) (?:Read Overview|What is going on)", t)
    return {"url": url, "titel": ("Statement on Monetary Policy – " + m.group(1)) if m else "Statement on Monetary Policy",
            "kurz": m.group(2) if m else t[:500], "ausgaben": links[:8]}


# ---------------- Rahmenwerk (Statement on the Conduct of Monetary Policy) und Board ----------------
def rahmen():
    """Holt den Wortlaut des geltenden Rahmenwerks (Juli 2025) und das Board; liefert wichtige Saetze woertlich."""
    t = text(get(RBA + "/monetary-policy/framework/stmt-conduct-mp-9-2025-07-10.html"))
    saetze = [x.strip() for x in re.split(r"(?<=[.])\s+", t) if 40 < len(x) < 420]
    wichtig = [x for x in saetze if re.search(r"(?i)(inflation|employment|per cent|vote|votes|quorum|members)", x)][:14]
    print("RAHMEN Saetze:", wichtig[:6], flush=True)
    board = {}
    try:
        b = text(get(RBA + "/about-rba/boards/monetary-policy-board/"))
        i = b.find("Members")
        board = {"auszug": b[i:i + 1800] if i >= 0 else b[:1800]}
        print("BOARD Auszug:", board["auszug"][:900], flush=True)
    except Exception as e:
        print("BOARD Fehler", e, flush=True)
    return {"saetze": wichtig, "board": board, "url": RBA + "/monetary-policy/framework/stmt-conduct-mp-9-2025-07-10.html"}


# ---------------- Mitglieder des Boards (Statutory Appointments) ----------------
def mitglieder():
    """Liest die Amtszeiten der Board-Mitglieder aus der RBA-Seite 'Statutory Appointments'."""
    t = text(get(RBA + "/about-rba/statutory-appointments.html"))
    k = t.find("Name Position Provision of Act")
    t = t[k:] if k >= 0 else t
    k2 = t.find("Payments System Board")
    t = t[:k2] if k2 > 0 else t[:8000]
    heute = datetime.date.today().isoformat()
    ROLLEN = r"(Governor|Deputy Governor|Secretary to the Treasury|Monetary Policy Board Member|Member)"
    out = []
    for m in re.finditer(r"(\d{1,2} [A-Z][a-z]{2,8} 20\d\d) (\d{1,2} [A-Z][a-z]{2,8} 20\d\d)", t):
        vor = t[max(0, m.start() - 230):m.start()]
        r = list(re.finditer(ROLLEN + r"(?= |$)", vor))
        if not r: continue
        rolle = r[-1].group(1)
        worte = vor[:r[-1].start()].split()
        name = []
        while worte and len(name) < 4 and (re.fullmatch(r"[A-Z][\w.’'-]+", worte[-1]) or worte[-1] in ("AM", "AO", "AC"))                 and worte[-1] not in ("Ends", "Act", "Position", "Name", "officio", "Ex", "Appointment", "Appointments", "Board", "Policy", "Monetary"):
            name.insert(0, worte.pop())
        if not name: continue
        von, bis = datum(m.group(1)), datum(m.group(2))
        out.append({"name": " ".join(name), "rolle": rolle if rolle != "Member" else "Monetary Policy Board Member", "von": von, "bis": bis, "aktuell": bool(bis and bis >= heute)})
    print("MITGLIEDER gefunden:", [(x["name"], x["rolle"], x["bis"]) for x in out], flush=True)
    if not out:
        print("STATUTORY Auszug:", t[:2500], flush=True)
        raise ValueError("keine Mitglieder erkannt")
    return out


# ---------------- ABS ----------------
def abs_csv(pfad):
    return list(csv.DictReader(io.StringIO(get("https://data.api.abs.gov.au/rest/data/" + pfad + "&format=csv"))))


def abs_reihe(pfad, ab="1998-01"):
    out = []
    for x in abs_csv(pfad):
        p = x.get("TIME_PERIOD", "")
        if re.fullmatch(r"\d{4}-\d{2}", p) and x.get("OBS_VALUE") not in (None, "") and p >= ab:
            out.append([p + "-01", round(float(x["OBS_VALUE"]), 2)])
    out.sort()
    if not out: raise ValueError("ABS leer: " + pfad)
    return out


def abs_cpi():
    return abs_reihe("ABS,CPI,2.0.0/3.10001.10.50.M?startPeriod=1998-01")


def oecd_cpi_q():
    """Inflation (Jahresrate, quartalsweise) seit 1990 aus der OECD (lange Reihe fuer den Zeitstrahl)."""
    u = ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0/"
         "AUS.Q.N.CPI.PA._T.N.GY?startPeriod=1990-Q1&format=csvfile")
    out = []
    for x in csv.DictReader(io.StringIO(get(u))):
        m = re.fullmatch(r"(\d{4})-Q([1-4])", x.get("TIME_PERIOD", ""))
        if m and x.get("OBS_VALUE"):
            out.append(["%s-%02d-01" % (m.group(1), (int(m.group(2)) - 1) * 3 + 1), round(float(x["OBS_VALUE"]), 2)])
    out.sort()
    if not out: raise ValueError("OECD CPI leer")
    return out


def abs_alq():
    return abs_reihe("ABS,LF,1.0.0/M13.3.1599.20.AUS.M?startPeriod=1978-02", "1978-02")


# ---------------- BIS: Haushaltsverschuldung ----------------
BIS_URL = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_TC/2.0/Q.AU.%s.A.%s.770.A?format=csv&startPeriod=1990-Q1"


def bis_reihe(sektor, bew):
    r = list(csv.DictReader(io.StringIO(get(BIS_URL % (sektor, bew)))))
    out = []
    for x in r:
        m = re.fullmatch(r"(\d{4})-Q([1-4])", x.get("TIME_PERIOD", ""))
        if m and x.get("OBS_VALUE"):
            out.append(["%s-%02d-01" % (m.group(1), (int(m.group(2)) - 1) * 3 + 1), round(float(x["OBS_VALUE"]), 1)])
    if not out: raise ValueError("BIS leer")
    return out



# ---------------- Inflation (Oberthema 6): ABS CPI, Gewichte, RBA G1/G2/G3 ----------------
INFL_GR = {  # ABS-Gruppe -> [Schluessel, Name, Farbe, Text]
 "20001": ["nahr", "Nahrung und alkoholfreie Getränke", "hsl(28,70%,46%)", "Lebensmittel, alkoholfreie Getränke sowie Restaurant- und Imbissmahlzeiten (ABS-Gruppe „Food and non-alcoholic beverages“, Restaurant- und Take-away-Mahlzeiten gehören dazu)."],
 "20003": ["wohnen", "Wohnen", "hsl(205,55%,42%)", "Mieten, Neubaukosten von Eigentümern (der CPI misst selbstgenutztes Wohnen über den Kauf neuer Wohnungen, nicht über unterstellte Mieten), Instandhaltung, Grundsteuern, Wasser, Strom und Gas."],
 "20005": ["verkehr", "Verkehr", "hsl(175,50%,36%)", "Fahrzeugkauf, Treibstoff, Wartung und öffentlicher Nahverkehr. Treibstoff zählt die ABS zu den volatilen Posten."],
 "115489": ["freizeit", "Freizeit und Kultur", "hsl(265,42%,50%)", "Unterhaltungselektronik, Urlaubsreisen im In- und Ausland, Sport, Haustiere, Bücher und Spiele."],
 "20004": ["haushalt", "Haushaltsführung", "hsl(45,65%,42%)", "Möbel, Haushaltsgeräte, Textilien, Haushaltsdienste, Körperpflege und Kinderbetreuung."],
 "115486": ["gesundheit", "Gesundheit", "hsl(190,45%,38%)", "Medikamente, medizinische und zahnärztliche Dienste sowie Krankenhausleistungen."],
 "20006": ["alktab", "Alkohol und Tabak", "hsl(15,35%,40%)", "Bier, Wein, Spirituosen und Tabakwaren."],
 "126670": ["finanz", "Versicherung und Finanzdienste", "hsl(310,40%,48%)", "Versicherungen, direkte Kontogebühren und sonstige Finanzdienste."],
 "115493": ["bildung", "Bildung", "hsl(340,50%,48%)", "Vorschule, Primar- und Sekundarschule, Hochschulen."],
 "20002": ["kleidung", "Bekleidung und Schuhe", "hsl(80,35%,38%)", "Kleidung, Schuhe und Zubehör."],
 "115488": ["kommunikation", "Kommunikation", "hsl(120,30%,34%)", "Post, Telefon, Internet und Telekommunikationsgeräte."]}
INFL_DE = {
 "40005":"Brot","40006":"Kuchen und Kekse","40007":"Frühstückscerealien","40008":"Sonstige Getreideprodukte","40009":"Rind und Kalb","131178":"Schwein","40010":"Lamm und Ziege","40012":"Geflügel","40014":"Sonstiges Fleisch","40015":"Fisch und Meeresfrüchte","40001":"Milch","40002":"Käse","40004":"Eis und sonstige Milchprodukte","114121":"Obst","114122":"Gemüse","40027":"Eier","40029":"Marmelade, Honig, Aufstriche","97549":"Würzmittel und Zusatzstoffe","97550":"Öle und Fette","115501":"Snacks und Süßwaren","40034":"Sonstige Nahrungsmittel","40030":"Kaffee, Tee, Kakao","115520":"Wasser, Limonaden, Säfte","40025":"Restaurantmahlzeiten","40026":"Imbiss und Fast Food",
 "40089":"Spirituosen","40088":"Wein","40087":"Bier","40090":"Tabak",
 "97551":"Herrenbekleidung","97554":"Damenbekleidung","97555":"Kinderbekleidung","40045":"Herrenschuhe","40046":"Damenschuhe","40047":"Kinderschuhe","97557":"Accessoires","40048":"Reinigung und Reparatur von Kleidung",
 "30014":"Mieten","97559":"Neubau durch Eigentümer","40053":"Instandhaltung und Reparatur der Wohnung","97560":"Grundsteuern und Gebühren","97558":"Wasser und Abwasser","40055":"Strom","115524":"Gas und andere Brennstoffe",
 "40058":"Möbel","131185":"Teppiche und Bodenbeläge","131183":"Haushaltstextilien","40060":"Große Haushaltsgeräte","115484":"Kleine Elektrogeräte","115485":"Glas, Geschirr, Küchenutensilien","40066":"Werkzeug für Haus und Garten","40067":"Reinigungs- und Pflegemittel","40095":"Körperpflegeprodukte","97564":"Sonstige Verbrauchsgüter im Haushalt","115498":"Kinderbetreuung","40096":"Friseur und Körperpflegedienste","115500":"Sonstige Haushaltsdienste",
 "40094":"Medikamente","40092":"Medizinische Hilfsmittel","40091":"Medizinische und Krankenhausleistungen","40093":"Zahnärztliche Leistungen",
 "40080":"Fahrzeuge","40084":"Ersatzteile und Zubehör","40081":"Treibstoff","40085":"Wartung und Reparatur","40083":"Sonstige Kfz-Dienste","40086":"Nahverkehrstarife",
 "40077":"Post","40078":"Telekommunikation (Geräte und Dienste)",
 "40098":"Unterhaltungselektronik und Computer","131190":"Medien und digitale Dienste","97567":"Bücher","131192":"Zeitungen, Zeitschriften, Schreibwaren","40101":"Urlaub im Inland (Reise und Unterkunft)","40102":"Urlaub im Ausland (Reise und Unterkunft)","97571":"Sport-, Camping- und Freiluftausrüstung","97572":"Spiele, Spielzeug, Hobbys","40073":"Haustiere und Zubehör","40072":"Tierärzte und Dienste für Haustiere","97573":"Sportausübung","97574":"Sonstige Freizeit- und Kulturdienste",
 "115495":"Vorschule und Grundschule","115496":"Sekundarschule","115497":"Hochschule",
 "115529":"Versicherungen","131194":"Kontoführung und Kreditgebühren","1144":"Sonstige Finanzdienste"}
INFL_G2 = {"20001":"GCPIFYP","20006":"GCPIATYP","20002":"GCPICFYP","20003":"GCPIHOYP","20004":"GCPIHCSYP","115486":"GCPIHEYP","20005":"GCPITYP","115488":"GCPICYP","115489":"GCPIRYP","115493":"GCPIEYP","126670":"GCPIFISYP"}
ABS_CPI_LINK = "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/latest-release"


def abs_serie(pfad, ab="1998-01-01"):
    """ABS-Reihe (monatlich 'JJJJ-MM' oder quartalsweise 'JJJJ-Qn') -> [[Datum, Wert], ...]"""
    out = []
    for x in abs_csv(pfad):
        p = x.get("TIME_PERIOD", "")
        v = x.get("OBS_VALUE")
        if v in (None, ""): continue
        m = re.fullmatch(r"(\d{4})-(\d{2})", p)
        q = re.fullmatch(r"(\d{4})-Q([1-4])", p)
        d = "%s-%s-01" % (m.group(1), m.group(2)) if m else ("%s-%02d-01" % (q.group(1), (int(q.group(2)) - 1) * 3 + 1) if q else None)
        if d and d >= ab: out.append([d, round(float(v), 2)])
    out.sort()
    return out


def yoy_aus_index(r, schritt):
    """Jahresrate aus einer Indexreihe (schritt = 12 bei Monats-, 4 bei Quartalsdaten)."""
    return [[r[i][0], round((r[i][1] / r[i - schritt][1] - 1) * 100, 2)] for i in range(schritt, len(r)) if r[i - schritt][1]]


def struktur_cpi():
    """Hierarchie (Gruppe > Untergruppe > Position) und Namen aus der ABS-Struktur der CPI-Gewichte."""
    t = get("https://data.api.abs.gov.au/rest/dataflow/ABS/CPI_WEIGHTS?detail=full&references=descendants")
    m = re.search(r'<structure:Codelist id="CL_CPI_WEIGHTS_INDEX".*?</structure:Codelist>', t, re.S).group(0)
    I = {}
    for c in re.finditer(r'<structure:Code id="([^"]+)">(.*?)</structure:Code>', m, re.S):
        n = re.search(r'<common:Name xml:lang="en">([^<]+)', c.group(2)); p = re.search(r'<Ref id="([^"]+)"', c.group(2))
        I[c.group(1)] = (html.unescape(n.group(1)), p.group(1) if p else None)
    return I


def inflation():
    I = struktur_cpi()
    gew = {}
    zeit = None
    for x in abs_csv("ABS,CPI_WEIGHTS,1.0.0/1..50.Q?lastNObservations=1"):
        gew[x["INDEX"]] = float(x["OBS_VALUE"]); zeit = x["TIME_PERIOD"]
    kinder = {}
    for k, (n, par) in I.items(): kinder.setdefault(par, []).append(k)
    blaetter = [k for k in I if k not in kinder and k in gew]

    def gruppe(k):
        while I[k][1] and I[k][1] != "10001": k = I[k][1]
        return k
    # Monatliche Jahresraten je Position (ABS, vollstaendiger Monats-CPI)
    rate = {}
    for x in abs_csv("ABS,CPI,2.0.0/3..10.50.M?startPeriod=2024-01"):
        m = re.fullmatch(r"(\d{4})-(\d{2})", x.get("TIME_PERIOD", ""))
        if m and x.get("OBS_VALUE") not in (None, ""):
            rate.setdefault(x["INDEX"], []).append(["%s-%s-01" % (m.group(1), m.group(2)), round(float(x["OBS_VALUE"]), 2)])
    for k in rate: rate[k].sort()
    g2 = {}
    try:
        t2 = rba_tabelle("g2")
        for gk, sid in INFL_G2.items():
            if sid in t2: g2[gk] = [[d, v] for d, v in t2[sid]["r"] if isinstance(v, float) and d >= "1990-01-01"]
    except Exception as e:
        print("FEHLER G2", e, flush=True)
    gruppen = []
    for gk, (key, name, farbe, text) in INFL_GR.items():
        teile = [{"c": b, "n": INFL_DE.get(b, I[b][0]), "w": round(gew[b], 3), "r": rate.get(b, [])} for b in blaetter if gruppe(b) == gk]
        teile.sort(key=lambda t: -t["w"])
        gruppen.append({"k": key, "n": name, "f": farbe, "t": text, "code": gk, "w": round(sum(t["w"] for t in teile), 3), "teile": teile,
                        "r": rate.get(gk, []), "lang": g2.get(gk, [])})
    rest = round(100 - sum(g["w"] for g in gruppen), 2)
    reihen = {}

    def abs_m(key, name, idx, ts):
        try:
            r = abs_serie("ABS,CPI,2.0.0/3.%s.%s.50.M?startPeriod=2024-01" % (idx, ts), "2024-01-01")
            if r: reihen[key] = {"n": name, "code": idx, "r": r, "qname": "ABS, Consumer Price Index (Data API CPI, Messgröße „Percentage change from previous year“, Index " + idx + ")", "qurl": ABS_CPI_LINK, "qlabel": "ABS, Consumer Price Index"}
        except Exception as e: print("FEHLER", key, e, flush=True)
    for key, name, idx, ts in [("cpi", "Inflation gesamt (CPI)", "10001", "10"), ("tm", "Kerninflation: Trimmed Mean", "999902", "20"), ("wm", "Kerninflation: Weighted Median", "999903", "20"),
                               ("waren", "Waren (CPI-Komponente)", "104101", "10"), ("dienste", "Dienstleistungen (CPI-Komponente)", "104104", "10"),
                               ("handel", "Handelbare Güter (Tradables)", "102675", "10"), ("nichthandel", "Nicht handelbare Güter (Non-tradables)", "102676", "10"),
                               ("ohne", "CPI ohne Nahrung und Energie", "131197", "10"), ("ohnevol", "CPI ohne volatile Posten", "104122", "10"),
                               ("strom", "Strompreise", "40055", "10"), ("treibstoff", "Treibstoffpreise", "40081", "10"), ("miete", "Mieten", "30014", "10")]:
        abs_m(key, name, idx, ts)
    # lange Reihen und Erwartungen (RBA)
    try:
        t1 = rba_tabelle("g1")
        for key, name, sid in [("cpi_q", "Inflation gesamt, lange Reihe (quartalsweise)", "GCPIAGYP"), ("tm_q", "Trimmed Mean, lange Reihe (quartalsweise)", "GCPIOCPMTMYP"),
                               ("wm_q", "Weighted Median, lange Reihe (quartalsweise)", "GCPIOCPMWMYP"), ("handel_q", "Handelbare Güter, lange Reihe", "GCPITIYP"), ("nichthandel_q", "Nicht handelbare Güter, lange Reihe", "GCPINTIYP")]:
            if sid in t1:
                reihen[key] = {"n": name, "code": sid, "r": [[d, v] for d, v in t1[sid]["r"] if isinstance(v, float) and d >= "1990-01-01"], "qname": "RBA, Tabelle G1 (Consumer Price Inflation), Reihe " + sid, "qurl": "https://www.rba.gov.au/statistics/tables/", "qlabel": "RBA, Statistiktabellen"}
    except Exception as e: print("FEHLER G1", e, flush=True)
    try:
        t3 = rba_tabelle("g3")
        for key, name, sid in [("erw_haush", "Erwartungen Haushalte, 1 Jahr voraus (Umfrage)", "GCONEXP"), ("erw_firmen", "Erwartungen Firmen, 3 Monate voraus (Umfrage)", "GBUSEXP"),
                               ("erw_gew1", "Erwartungen Gewerkschaften, 1 Jahr voraus", "GUNIEXPY"), ("erw_gew2", "Erwartungen Gewerkschaften, 2 Jahre voraus", "GUNIEXPYY"),
                               ("erw_markt1", "Erwartungen Marktökonomen, 1 Jahr voraus", "GMAREXPY"), ("erw_markt2", "Erwartungen Marktökonomen, 2 Jahre voraus", "GMAREXPYY"),
                               ("erw_be10", "Marktimplizite Inflation, 10 Jahre (Break-even)", "GBONYLD")]:
            if sid in t3 and t3[sid]["r"]:
                r = [[d, v] for d, v in t3[sid]["r"] if isinstance(v, float) and d >= "2000-01-01"]
                if r: reihen[key] = {"n": name, "code": sid, "r": r, "qname": "RBA, Tabelle G3 (Inflation Expectations), Reihe " + sid, "qurl": "https://www.rba.gov.au/statistics/tables/", "qlabel": "RBA, Statistiktabellen"}
    except Exception as e: print("FEHLER G3", e, flush=True)
    # Preise vorgelagert und Loehne (ABS, quartalsweise Jahresraten)
    for key, name, pfad in [("ppi", "Erzeugerpreise (Endnachfrage, ohne Exporte)", "ABS,PPI_FD,1.1.0/3.TOT.TOT.TOTXE.Q"),
                            ("import", "Importpreise (alle Gruppen)", "ABS,ITPI_IMP,1.0.0/3.6011001.Q"),
                            ("lohn", "Löhne gesamt (Wage Price Index, Jahresrate)", "ABS,WPI,1.2.0/3.THRPEB.7.TOT.10.AUS.Q"),
                            ("lohnpriv", "Löhne Privatwirtschaft (Wage Price Index, Jahresrate)", "ABS,WPI,1.2.0/3.THRPEB.1.TOT.10.AUS.Q")]:
        try:
            r = abs_serie(pfad + "?startPeriod=1997-Q1", "1998-01-01")
            fl = pfad.split("/")[0].split(",")[1]
            if r: reihen[key] = {"n": name, "code": fl, "r": r, "qname": "ABS, Data API " + fl + " (Messgröße „Percentage change from corresponding quarter of previous year“)", "qurl": "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation", "qlabel": "ABS, Preisindizes und Inflation"}
        except Exception as e: print("FEHLER", key, e, flush=True)
    try:
        ti2 = rba_tabelle("i2")
        for key, name, sid in [("rohstoff", "Rohstoffpreise gesamt (RBA-Index, AUD, Jahresrate)", "GRCPAIAD"),
                               ("rohstoff_bulk", "Massengüter wie Eisenerz und Kohle (RBA-Index, AUD, Jahresrate)", "GRCPBCAD"),
                               ("rohstoff_agrar", "Agrarrohstoffe (RBA-Index, AUD, Jahresrate)", "GRCPRCAD"),
                               ("rohstoff_metall", "Basismetalle (RBA-Index, AUD, Jahresrate)", "GRCPBMAD")]:
            if sid in ti2 and ti2[sid]["r"]:
                yy = yoy_aus_index(monatsende([[d, v] for d, v in ti2[sid]["r"] if isinstance(v, float)]), 12)
                yy = [x for x in yy if x[0] >= "2000-01-01"]
                if yy: reihen[key] = {"n": name, "code": sid, "r": yy, "qname": "RBA, Tabelle I2 (Commodity Prices), Reihe " + sid + ", Jahresrate berechnet aus dem Monatsindex", "qurl": "https://www.rba.gov.au/statistics/frequency/commodity-prices/", "qlabel": "RBA, Index of Commodity Prices"}
            else: print("FEHLER I2: Reihe fehlt", sid, flush=True)
    except Exception as e: print("FEHLER I2", e, flush=True)
    if not reihen.get("cpi") or not gruppen: raise ValueError("Inflationsdaten unvollstaendig")
    return {"gewichtsperiode": zeit, "gruppen": gruppen, "rest": rest, "reihen": reihen, "stand": reihen["cpi"]["r"][-1][0], "quelle": ABS_CPI_LINK}


# ---------------- Oberthema 7: Arbeitsmarkt ----------------
LF_SEITE = "https://www.abs.gov.au/statistics/labour/employment-and-unemployment/labour-force-australia/latest-release"
BR_DE = {"Agriculture, Forestry and Fishing": ("A", "Land- und Forstwirtschaft, Fischerei"), "Mining": ("B", "Bergbau"),
         "Manufacturing": ("C", "Verarbeitendes Gewerbe"), "Electricity, Gas, Water and Waste Services": ("D", "Energie, Wasser, Abfall"),
         "Construction": ("E", "Bau"), "Wholesale Trade": ("F", "Großhandel"), "Retail Trade": ("G", "Einzelhandel"),
         "Accommodation and Food Services": ("H", "Gastgewerbe"), "Transport, Postal and Warehousing": ("I", "Verkehr, Post, Lagerei"),
         "Information Media and Telecommunications": ("J", "Medien, Information, Telekommunikation"),
         "Financial and Insurance Services": ("K", "Finanz- und Versicherungsdienste"), "Rental, Hiring and Real Estate Services": ("L", "Vermietung und Immobilien"),
         "Professional, Scientific and Technical Services": ("M", "Wissenschaft, Technik, freie Berufe"),
         "Administrative and Support Services": ("N", "Verwaltungs- und Unterstützungsdienste"), "Public Administration and Safety": ("O", "Öffentliche Verwaltung und Sicherheit"),
         "Education and Training": ("P", "Bildung"), "Health Care and Social Assistance": ("Q", "Gesundheits- und Sozialwesen"),
         "Arts and Recreation Services": ("R", "Kunst und Freizeit"), "Other Services": ("S", "Sonstige Dienste")}


def get_bytes(url, wiederholen=3):
    letzte = None
    for i in range(wiederholen):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180).read()
        except Exception as e:
            letzte = e
            time.sleep(2 + i * 4)
    raise letzte


def xlsx_blatt(daten, blattname="Data 1"):
    """Liest ein Tabellenblatt einer xlsx-Datei (ohne Zusatzpakete) -> Liste von Zeilen (Listen aus Text/Zahlen/None)."""
    import zipfile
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


def xl_datum(v):
    return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(v))).isoformat() if isinstance(v, float) else None


def iao(url):
    """IAO-Tabelle (ABS Labour Force): Blatt 'Data 2' = vierteljaehrlich seit 1984, Blatt 'Data 1' = monatlich ab August 2026.
    Rueckgabe: Zeilen mit Datum als Text (JJJJ-MM-TT); wo beide Blaetter denselben Monat haben, gilt das Monatsblatt."""
    daten = get_bytes(url)
    teile = {}
    for blatt in ("Data 2", "Data 1"):
        try: zl = xlsx_blatt(daten, blatt)
        except StopIteration: continue
        k = next((i for i, z in enumerate(zl) if z and z[0] in ("Mid-quarter month", "Month")), None)
        if k is None: continue
        teile[blatt] = [[xl_datum(z[0])] + z[1:] for z in zl[k + 1:] if z and isinstance(z[0], float)]
    monat = set(r[0] for r in teile.get("Data 1", []))
    return [r for r in teile.get("Data 2", []) if r[0] not in monat] + teile.get("Data 1", [])


def arbeitsmarkt_branchen(alt):
    """Beschaeftigte nach Branche, Geschlecht und Alter aus den ABS-Tabellen IAO1 und IAO2 (Labour Force, Australia, vierteljaehrlich)."""
    seite = get(LF_SEITE)
    h1 = re.search(r'href="([^"]*/IAO1\.xlsx)"', seite)
    h2 = re.search(r'href="([^"]*/IAO2\.xlsx)"', seite)
    if not (h1 and h2): raise ValueError("IAO1/IAO2 nicht auf der ABS-Seite gefunden")
    marke = h1.group(1)
    if alt and alt.get("marke") == marke and alt.get("branchen"):
        print("Branchen: keine neue ABS-Veroeffentlichung, alter Stand bleibt", marke, flush=True)
        return alt
    basis = "https://www.abs.gov.au"
    print("Branchen: lade", marke, flush=True)
    z1 = iao(basis + marke)
    z2 = iao(basis + h2.group(1))
    # IAO1: Datum, Geschlecht, Region, Branche, Vollzeit, Teilzeit, Stunden VZ, Stunden TZ
    sex = {}
    for z in z1:
        d, s, reg, b = z[0], z[1], z[2], z[3]
        if b not in BR_DE or "old standards" in str(reg): continue
        try: v = (z[4] or 0) + (z[5] or 0)
        except TypeError: continue
        e = sex.setdefault(b, {}).setdefault(d, [0.0, 0.0])
        e[0 if s == "Females" else 1] += v
    # IAO2: Datum, Alter, Branche, VZ, TZ, Stunden VZ, Stunden TZ
    tot, alter, stund, vollz = {}, {}, {}, {}
    ages = []
    for z in z2:
        d, a, b = z[0], z[1], z[2]
        if b not in BR_DE: continue
        try:
            v = (z[3] or 0) + (z[4] or 0)
            st = (z[5] or 0) + (z[6] or 0)
        except TypeError: continue
        tot.setdefault(b, {})[d] = tot.setdefault(b, {}).get(d, 0) + v
        stund.setdefault(b, {})[d] = stund.setdefault(b, {}).get(d, 0) + st
        vollz.setdefault(b, {})[d] = vollz.setdefault(b, {}).get(d, 0) + (z[3] or 0)
        al = alter.setdefault(b, {}).setdefault(d, {})
        al[a] = al.get(a, 0) + v
        if a not in ages: ages.append(a)
    ds = sorted(set(d for b in tot for d in tot[b]))
    letzt = ds[-1]
    ziel = datetime.date.fromisoformat(letzt) - datetime.timedelta(days=365)
    vj = min(ds, key=lambda d: abs((datetime.date.fromisoformat(d) - ziel).days))
    if abs((datetime.date.fromisoformat(vj) - ziel).days) > 45: vj = None
    out = []
    for b, (k, de) in BR_DE.items():
        if b not in tot: continue
        sd = sorted(sex.get(b, {}))
        out.append({"k": k, "n": de, "en": b,
                    "r": [[d, round(v, 1)] for d, v in sorted(tot[b].items())],
                    "f": [[d, round(sex[b][d][0], 1)] for d in sd], "m": [[d, round(sex[b][d][1], 1)] for d in sd],
                    "alter": [round(alter[b].get(letzt, {}).get(a, 0), 1) for a in ages],
                    "alterVj": [round(alter[b].get(vj, {}).get(a, 0), 1) for a in ages] if vj else [],
                    "std": [[d, round(stund[b][d], 0)] for d in sorted(stund[b])],
                    "vz": [[d, round(vollz[b][d], 1)] for d in sorted(vollz[b])]})
    return {"marke": marke, "stand": letzt, "vj": vj, "alterNamen": ages, "branchen": out,
            "quelle": "ABS, Labour Force, Australia, Tabellen IAO1 (Branche und Geschlecht) und IAO2 (Branche und Alter), vierteljährlich",
            "qurl": basis + "/statistics/labour/employment-and-unemployment/labour-force-australia/latest-release"}


def arbeitsmarkt(alt=None):
    reihen = {}
    LFL = LF_SEITE

    def add(key, name, pfad, grp, qname, qurl, qlabel, einh, ab="1978-01-01"):
        try:
            r = abs_serie(pfad, ab)
            if r: reihen[key] = {"n": name, "g": grp, "code": pfad.split("/")[0].split(",")[1], "r": r, "qname": qname, "qurl": qurl, "qlabel": qlabel, "einh": einh}
            else: print("LEER", key, flush=True)
        except Exception as e: print("FEHLER", key, e, flush=True)
    LFQ = ("ABS, Labour Force, Australia (Data API LF, saisonbereinigt)", LFL, "ABS, Labour Force, Australia")
    LF = "ABS,LF,1.0.0/%s.%s.%s.20.AUS.M"
    LU = "ABS,LF_UNDER/%s.%s.%s.20.AUS.M"          # Unterbeschaeftigung und Unterauslastung
    LA = "ABS,LF_AGES,1.0.0/%s.%s.%s.20.AUS.M"     # Altersgruppen
    for key, name, mz, sx, ag, grp, einh, vorlage in [
            ("emp", "Beschäftigungsquote (Anteil der Beschäftigten an der Bevölkerung ab 15)", "M16", "3", "1599", "besch", "%", LF),
            ("part", "Erwerbsquote (Anteil der Erwerbspersonen an der Bevölkerung ab 15)", "M12", "3", "1599", "besch", "%", LF),
            ("besch", "Beschäftigte (in Tausend)", "M3", "3", "1599", "besch", "Tsd.", LF),
            ("vollzeit", "Beschäftigte Vollzeit (in Tausend)", "M1", "3", "1599", "besch", "Tsd.", LF),
            ("teilzeit", "Beschäftigte Teilzeit (in Tausend)", "M2", "3", "1599", "besch", "Tsd.", LF),
            ("alq", "Arbeitslosenquote", "M13", "3", "1599", "alq", "%", LF),
            ("alq_m", "Arbeitslosenquote Männer", "M13", "1", "1599", "alq", "%", LF),
            ("alq_f", "Arbeitslosenquote Frauen", "M13", "2", "1599", "alq", "%", LF),
            ("alq_j", "Arbeitslosenquote 15- bis 24-Jährige", "M13", "3", "1524", "alq", "%", LA),
            ("arbeitslose", "Arbeitslose (in Tausend)", "M6", "3", "1599", "alq", "Tsd.", LF),
            ("ub_quote", "Unterbeschäftigungsquote (Anteil an den Erwerbspersonen)", "M23", "3", "1599", "unter", "%", LU),
            ("ub_anteil", "Unterbeschäftigte (Anteil an den Beschäftigten)", "M22", "3", "1599", "unter", "%", LU),
            ("ub_zahl", "Unterbeschäftigte (in Tausend)", "M21", "3", "1599", "unter", "Tsd.", LU),
            ("ub_f", "Unterbeschäftigungsquote Frauen", "M23", "2", "1599", "unter", "%", LU),
            ("ub_m", "Unterbeschäftigungsquote Männer", "M23", "1", "1599", "unter", "%", LU),
            ("unterausl", "Unterauslastung (Arbeitslose plus Unterbeschäftigte, Anteil an den Erwerbspersonen)", "M24", "3", "1599", "unter", "%", LU)]:
        fl = vorlage.split("/")[0].split(",")[1]
        q = ("ABS, Labour Force, Australia (Data API %s, saisonbereinigt)" % fl, LFL, "ABS, Labour Force, Australia")
        add(key, name, vorlage % (mz, sx, ag) + "?startPeriod=1978-02", grp, q[0], q[1], q[2], einh)
    # Arbeitsstunden (Tausend Stunden -> Millionen Stunden pro Monat)
    try:
        r = [[d, round(v / 1000, 1)] for d, v in abs_serie("ABS,LF_HOURS/M18.3.1599.TOT.20.AUS.M?startPeriod=1978-02", "1978-01-01")]
        if r: reihen["std"] = {"n": "Geleistete Arbeitsstunden pro Monat (in Millionen)", "g": "unter", "code": "LF_HOURS", "r": r, "einh": "Mio. Std.",
                               "qname": "ABS, Labour Force, Australia (Data API LF_HOURS, Monthly hours worked in all jobs, saisonbereinigt)", "qurl": LFL, "qlabel": "ABS, Labour Force, Australia"}
    except Exception as e: print("FEHLER std", e, flush=True)
    add("stellen", "Offene Stellen (in Tausend)", "ABS,JV/M1.7.TOT.20.AUS.Q?startPeriod=1983-Q1", "nachfrage",
        "ABS, Job Vacancies (Data API JV, saisonbereinigt)", "https://www.abs.gov.au/statistics/labour/jobs/job-vacancies-australia/latest-release", "ABS, Job Vacancies, Australia", "Tsd.", "1983-01-01")
    try:
        al = {d[:7]: v for d, v in reihen["arbeitslose"]["r"]}
        r = []
        for d, v in reihen["stellen"]["r"]:
            mid = "%s-%02d" % (d[:4], int(d[5:7]) + 1)
            if mid in al and v: r.append([d, round(al[mid] / v, 2)])
        if r: reihen["jestelle"] = {"n": "Arbeitslose je offene Stelle", "g": "nachfrage", "code": "LF M6 / JV M1", "r": r, "einh": "",
                                    "qname": "berechnet: Arbeitslose (ABS Labour Force) geteilt durch offene Stellen (ABS Job Vacancies), je Quartalsmitte", "qurl": LFL, "qlabel": "ABS, Labour Force und Job Vacancies"}
    except Exception as e: print("FEHLER jestelle", e, flush=True)
    WQ = ("ABS, Wage Price Index (Data API WPI, Messgröße „Percentage change from corresponding quarter of previous year“)",
          "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/wage-price-index-australia/latest-release", "ABS, Wage Price Index, Australia")
    for key, name, pfad in [("lohn", "Löhne gesamt (Wage Price Index, Stundenlöhne ohne Boni, Jahresrate)", "ABS,WPI,1.2.0/3.THRPEB.7.TOT.10.AUS.Q"),
                            ("lohn_priv", "Löhne Privatwirtschaft (Jahresrate)", "ABS,WPI,1.2.0/3.THRPEB.1.TOT.10.AUS.Q"),
                            ("lohn_oeff", "Löhne öffentlicher Sektor (Jahresrate)", "ABS,WPI,1.2.0/3.THRPEB.2.TOT.10.AUS.Q"),
                            ("lohn_bonus", "Löhne gesamt inklusive Boni (Jahresrate)", "ABS,WPI,1.2.0/3.THRPIB.7.TOT.10.AUS.Q"),
                            ("lohn_q", "Löhne gesamt, Veränderung zum Vorquartal", "ABS,WPI,1.2.0/2.THRPEB.7.TOT.10.AUS.Q")]:
        qn = WQ[0] if key != "lohn_q" else WQ[0].replace("corresponding quarter of previous year", "previous quarter")
        add(key, name, pfad + "?startPeriod=1997-Q1", "lohn", qn, WQ[1], WQ[2], "%", "1998-01-01")
    try:
        cm = dict(abs_serie("ABS,CPI,2.0.0/3.10001.10.50.M?startPeriod=1998-01", "1998-01-01"))
        cd = {}
        for d, v in cm.items():
            mo = int(d[5:7])
            if mo in (3, 6, 9, 12): cd["%s-%02d-01" % (d[:4], mo - 2)] = v
        rl = [[d, round(v - cd[d], 2)] for d, v in reihen["lohn"]["r"] if d in cd]
        if rl: reihen["reallohn"] = {"n": "Reallöhne (Lohnwachstum minus Inflation, Jahresrate)", "g": "lohn", "code": "WPI minus CPI", "r": rl, "einh": "%",
                                     "qname": "berechnet: Wage Price Index (Jahresrate) minus Verbraucherpreise (ABS CPI, Jahresrate, Wert des jeweils letzten Quartalsmonats)", "qurl": WQ[1], "qlabel": "ABS, Wage Price Index und CPI"}
    except Exception as e: print("FEHLER reallohn", e, flush=True)
    ZQ = ("ABS, Net overseas migration (Data API NOM_FY, Jahre bis 30. Juni)", "https://www.abs.gov.au/statistics/people/population/national-state-and-territory-population/latest-release", "ABS, National, state and territory population")
    for key, name, mz in [("nom", "Nettozuwanderung aus dem Ausland (Jahr bis 30. Juni)", "3"), ("nom_zu", "Zuwanderung aus dem Ausland (Jahr bis 30. Juni)", "1"), ("nom_ab", "Abwanderung ins Ausland (Jahr bis 30. Juni)", "2")]:
        try:
            r = []
            for x in abs_csv("ABS,NOM_FY/%s.TOT.3.AUS.A?startPeriod=1990" % mz):
                p = x.get("TIME_PERIOD", "")
                if re.fullmatch(r"\d{4}", p) and x.get("OBS_VALUE"): r.append([p + "-06-30", round(float(x["OBS_VALUE"]))])
            r.sort()
            if r: reihen[key] = {"n": name, "g": "mig", "code": "NOM_FY M" + mz, "r": r, "einh": "Personen", "qname": ZQ[0], "qurl": ZQ[1], "qlabel": ZQ[2]}
        except Exception as e: print("FEHLER", key, e, flush=True)
    PQ = ("ABS, Australian System of National Accounts (Data API ANA_AGG, saisonbereinigt)",
          "https://www.abs.gov.au/statistics/economy/national-accounts/australian-national-accounts-national-income-expenditure-and-product/latest-release", "ABS, Australian National Accounts: National Income, Expenditure and Product")
    try:
        idx = abs_serie("ABS,ANA_AGG/M5.GPM_PHW.20.AUS.Q?startPeriod=1990-Q1", "1990-01-01")
        if idx:
            reihen["prod_idx"] = {"n": "Produktivität: BIP je geleistete Arbeitsstunde (Index)", "g": "prod", "code": "GPM_PHW", "r": idx, "einh": "", "qname": PQ[0], "qurl": PQ[1], "qlabel": PQ[2]}
            reihen["prod_yoy"] = {"n": "Produktivität: BIP je Arbeitsstunde, Veränderung zum Vorjahr", "g": "prod", "code": "GPM_PHW", "r": yoy_aus_index(idx, 4), "einh": "%",
                                  "qname": PQ[0] + ", Jahresrate berechnet aus dem Index", "qurl": PQ[1], "qlabel": PQ[2]}
    except Exception as e: print("FEHLER prod", e, flush=True)
    for key, name, item in [("stunden_bip", "Arbeitsstunden der Gesamtwirtschaft (Index)", "GPM_HRW")]:
        try:
            r = abs_serie("ABS,ANA_AGG/M5.%s.20.AUS.Q?startPeriod=1990-Q1" % item, "1990-01-01")
            if r: reihen[key] = {"n": name, "g": "prod", "code": item, "r": r, "einh": "", "qname": PQ[0], "qurl": PQ[1], "qlabel": PQ[2]}
        except Exception as e: print("FEHLER", key, e, flush=True)
    visa = {}
    try:
        for x in abs_csv("ABS,OMAD_VISA/M1.1041+1020+22+23+24+1040+11+12+02+01.AUS.Q?startPeriod=2018-Q1"):
            m = re.fullmatch(r"(\d{4})-Q([1-4])", x.get("TIME_PERIOD", ""))
            if m and x.get("OBS_VALUE"): visa.setdefault(x["VISA"], []).append(["%s-%02d-01" % (m.group(1), (int(m.group(2)) - 1) * 3 + 1), round(float(x["OBS_VALUE"]))])
        for k in visa: visa[k].sort()
    except Exception as e: print("FEHLER visa", e, flush=True)
    if not reihen.get("alq") or not reihen.get("lohn"): raise ValueError("Arbeitsmarktdaten unvollstaendig")
    out = {"reihen": reihen, "visa": visa, "stand": reihen["alq"]["r"][-1][0], "quelle": LFL}
    try:
        out["br"] = arbeitsmarkt_branchen((alt or {}).get("br"))
    except Exception as e:
        print("FEHLER Branchen", e, flush=True)
        if alt and alt.get("br"): out["br"] = alt["br"]
        out["_fehler_br"] = str(e)[:140]
    return out


# ---------------- Oberthema 5: Handel ----------------
def abs_codes(fluss, teil):
    """Codeliste einer ABS-Datenstruktur -> {Code: Name}; teil = Bestandteil des Codelisten-Namens (z. B. 'COUNTRY')."""
    req = urllib.request.Request("https://data.api.abs.gov.au/rest/datastructure/ABS/%s?references=children&detail=full" % fluss,
                                 headers={"Accept": "application/vnd.sdmx.structure+json", "User-Agent": UA["User-Agent"]})
    d = json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8"))["data"]
    out = {}
    for c in d["codelists"]:
        if teil in c["id"]:
            for k in c["codes"]: out[k["id"]] = k["name"]
    return out


def monat_plus(ym, n):
    j, m = int(ym[:4]), int(ym[5:7]) - 1 + n
    return "%04d-%02d" % (j + m // 12, m % 12 + 1)


LAENDER = set()   # Laendercodes der Warenstatistik (zum Filtern der Dienstleistungsstatistik)
KEIN_LAND = re.compile(r"(nfd|nec\b|Total|Ship and Aircraft|not available|Unknown|Confidential|ASEAN|European Union|Re-imports|Antarctic|Fishing Zone|Former|Czechoslovakia|Netherlands Antilles|\bnes\b|^(EU|APEC|OECD|G20|ASEAN)$)", re.I)
SITC_ROH = [("281", "Eisenerz"), ("321", "Kohle"), ("343", "Erdgas (LNG)"), ("971", "Gold (nicht monetär)"), ("333", "Rohöl"), ("283", "Kupfererz"), ("285", "Aluminiumerz und Tonerde"),
            ("284", "Nickelerz"), ("286", "Uranerz"), ("684", "Aluminium"), ("041", "Weizen"), ("043", "Gerste"), ("011", "Rindfleisch"), ("268", "Wolle")]
STAAT_DE = {"1": "New South Wales", "2": "Victoria", "3": "Queensland", "4": "Südaustralien", "5": "Westaustralien", "6": "Tasmanien", "7": "Nordterritorium", "8": "Hauptstadtterritorium", "9": "Ohne Bundesstaat", "F": "Re-Exporte"}


def merch_rows(fluss, sitc, land, staat, ab):
    return abs_csv("ABS,%s/%s.%s.%s.M?startPeriod=%s" % (fluss, sitc, land, staat, ab))


def handel_waren(fehler):
    out = {}
    ld = abs_codes("MERCH_EXP", "COUNTRY")
    ld.update(abs_codes("MERCH_IMP", "COUNTRY"))
    # letzter Monat
    r0 = abs_csv("ABS,MERCH_EXP/TOT.TOT.TOT.M?startPeriod=2026-01")
    L = max(x["TIME_PERIOD"] for x in r0)
    ab = monat_plus(L, -23)
    cur = set(monat_plus(L, -i) for i in range(12))
    vjm = set(monat_plus(L, -12 - i) for i in range(12))
    out.update({"stand": L, "von": monat_plus(L, -11), "bis": L, "vj_von": monat_plus(L, -23), "vj_bis": monat_plus(L, -12)})

    def summe(rows, dim):
        """rows -> {(dim-wert, sitc): [cur, vj]} in Mio. AUD (Rohwerte in Tausend AUD)"""
        d = {}
        for x in rows:
            p = x["TIME_PERIOD"]
            if x.get("OBS_VALUE") in (None, ""): continue
            v = float(x["OBS_VALUE"]) / 1000.0
            k = (x[dim], x["COMMODITY_SITC"])
            e = d.setdefault(k, [0.0, 0.0])
            if p in cur: e[0] += v
            elif p in vjm: e[1] += v
        return d

    partner, produkte, kat, roh = {}, {}, {}, {}
    for fl, rich, dim in (("MERCH_EXP", "exp", "COUNTRY_DEST"), ("MERCH_IMP", "imp", "COUNTRY_ORIGIN")):
        try:
            d = summe(merch_rows(fl, "TOT", "", "TOT", ab), dim)
            lst = []
            for (c, _), (v, vj) in d.items():
                nm = ld.get(c, c)
                if c == "TOT" or KEIN_LAND.search(nm): continue
                if nm == "No Country Details": nm = "Ohne Länderangabe (vertraulich)"
                if v > 0 or vj > 0: lst.append({"c": c, "n": nm, "v": round(v, 1), "vj": round(vj, 1)}); LAENDER.add(c)
            lst.sort(key=lambda t: -t["v"])
            partner[rich] = lst
            tot = d.get(("TOT", "TOT"), [0, 0])
            out.setdefault("summe", {})[rich] = [round(tot[0], 1), round(tot[1], 1)]
        except Exception as e:
            fehler["partner_" + rich] = str(e)[:120]; print("FEHLER partner", rich, e, flush=True)
        try:
            d = summe(merch_rows(fl, "0+1+2+3+4+5+6+7+8+9", "", "TOT", ab), dim)
            pr, kt = [], {}
            for (c, s), (v, vj) in d.items():
                if c == "TOT": pr.append({"k": s, "v": round(v, 1), "vj": round(vj, 1)})
                else:
                    nm = ld.get(c, c)
                    if KEIN_LAND.search(nm) or v <= 0: continue
                    kt.setdefault(s, []).append({"c": c, "n": nm, "v": round(v, 1)})
            pr.sort(key=lambda t: t["k"]); produkte[rich] = pr
            kat[rich] = {s: sorted(l, key=lambda t: -t["v"])[:20] for s, l in kt.items()}
        except Exception as e:
            fehler["produkte_" + rich] = str(e)[:120]; print("FEHLER produkte", rich, e, flush=True)
    out["partner"], out["produkte"], out["kat"] = partner, produkte, kat
    # Rohstoffe (Exporte und Importe)
    try:
        codes = "+".join(c for c, _ in SITC_ROH)
        for fl, rich, dim in (("MERCH_EXP", "exp", "COUNTRY_DEST"), ("MERCH_IMP", "imp", "COUNTRY_ORIGIN")):
            d = summe(merch_rows(fl, codes, "", "TOT", ab), dim)
            for s, nm in SITC_ROH:
                tot = d.get(("TOT", s), [0, 0])
                p = [{"c": c, "n": ("Ohne Länderangabe (vertraulich)" if ld.get(c, c) == "No Country Details" else ld.get(c, c)), "v": round(v, 1)} for (c, ss), (v, vj) in d.items() if ss == s and c != "TOT" and not KEIN_LAND.search(ld.get(c, c)) and v > 0]
                p.sort(key=lambda t: -t["v"])
                roh.setdefault(s, {"k": s, "n": nm})[rich] = {"v": round(tot[0], 1), "vj": round(tot[1], 1), "partner": p[:10]}
        out["roh"] = [roh[s] for s, _ in SITC_ROH if s in roh]
    except Exception as e:
        fehler["roh"] = str(e)[:120]; print("FEHLER roh", e, flush=True)
    # Exporte nach Herkunfts-Bundesstaat
    try:
        d = summe(merch_rows("MERCH_EXP", "TOT+281+321+343+971", "TOT", "", ab), "STATE_ORIGIN")
        st = []
        for k in "1 2 3 4 5 6 7 8 9 F".split():
            t = d.get((k, "TOT"))
            if not t: continue
            st.append({"k": k, "n": STAAT_DE[k], "v": round(t[0], 1), "vj": round(t[1], 1),
                       "g": {s: round(d.get((k, s), [0, 0])[0], 1) for s in ("281", "321", "343", "971")}})
        st.sort(key=lambda t: -t["v"])
        out["staaten"] = st
    except Exception as e:
        fehler["staaten"] = str(e)[:120]; print("FEHLER staaten", e, flush=True)
    return out


def handel_reihen(fehler):
    R = {}
    BQ = ("ABS, Balance of Payments and International Investment Position (Data API BOP, saisonbereinigt, laufende Preise, Mio. AUD)", "https://www.abs.gov.au/statistics/economy/international-trade/balance-payments-and-international-investment-position-australia/latest-release", "ABS, Balance of Payments and International Investment Position")

    def add(key, name, pfad, grp, qn, ql, qb, einh="Mio. AUD", ab="1990-01-01", fkt=None):
        try:
            r = abs_serie(pfad, ab)
            if fkt: r = fkt(r)
            if r: R[key] = {"n": name, "g": grp, "r": r, "einh": einh, "qname": qn, "qurl": ql, "qlabel": qb}
            else: print("LEER", key, flush=True)
        except Exception as e: fehler["reihe_" + key] = str(e)[:80]; print("FEHLER", key, e, flush=True)
    for key, name, it in [("leist", "Leistungsbilanz (Saldo pro Quartal)", "100"), ("waren", "Saldo Waren (Zahlungsbilanz)", "170"), ("dienste", "Saldo Dienstleistungen", "180"),
                          ("prim", "Saldo Primäreinkommen (Zinsen, Dividenden, Löhne)", "8700"), ("sek", "Saldo Sekundäreinkommen (laufende Übertragungen)", "8100"),
                          ("exp_gd", "Exporte von Waren und Dienstleistungen (pro Quartal)", "110"), ("imp_gd", "Importe von Waren und Dienstleistungen (pro Quartal)", "120")]:
        def fk(r, it=it):
            return [[d, v] for d, v in r] if it != "120" else [[d, -v] for d, v in r]
        add(key, name, "ABS,BOP/1.%s.20.Q?startPeriod=1990-Q1" % it, "bop", BQ[0], BQ[1], BQ[2], fkt=fk)
    add("fin", "Finanzkonto (Nettokapitalströme, nicht saisonbereinigt)", "ABS,BOP/1.8800.10.Q?startPeriod=1990-Q1", "bop", BQ[0].replace("saisonbereinigt", "nicht saisonbereinigt"), BQ[1], BQ[2])
    add("tot", "Terms of Trade (Waren und Dienstleistungen, Index)", "ABS,BOP/4.130.20.Q?startPeriod=1990-Q1", "preise", "ABS, Balance of Payments (Data API BOP, Terms of Trade, saisonbereinigt)", BQ[1], BQ[2], einh="")
    add("tot_w", "Terms of Trade Waren (Index)", "ABS,BOP/4.170.20.Q?startPeriod=1990-Q1", "preise", "ABS, Balance of Payments (Data API BOP, Terms of Trade Waren, saisonbereinigt)", BQ[1], BQ[2], einh="")
    add("exp_idx", "Exportpreise Waren und Dienste (Preisindex)", "ABS,BOP/3.110.20.Q?startPeriod=1990-Q1", "preise", "ABS, Balance of Payments (Data API BOP, implizite Preisindizes der Exporte, saisonbereinigt)", BQ[1], BQ[2], einh="")
    add("imp_idx", "Importpreise Waren und Dienste (Preisindex)", "ABS,BOP/3.120.20.Q?startPeriod=1990-Q1", "preise", "ABS, Balance of Payments (Data API BOP, implizite Preisindizes der Importe, saisonbereinigt)", BQ[1], BQ[2], einh="")
    for k, n in (("exp_idx", "Exportpreise Waren und Dienste, Veränderung zum Vorjahr"), ("imp_idx", "Importpreise Waren und Dienste, Veränderung zum Vorjahr")):
        if k in R: R[k + "_yoy"] = dict(R[k], n=n, r=yoy_aus_index(R[k]["r"], 4), einh="%", qname=R[k]["qname"] + ", Jahresrate berechnet aus dem Index")
    # Auslandsvermoegen (Net International Investment Position)
    IQ = ("ABS, International Investment Position (Data API IIP, Stand am Quartalsende, Mio. AUD; Vorzeichen der ABS: Vermögen negativ, Verbindlichkeiten positiv)", "https://www.abs.gov.au/statistics/economy/international-trade/balance-payments-and-international-investment-position-australia/latest-release", "ABS, International Investment Position")
    for key, name, it in (("iip_netto", "Auslandsvermögensstatus netto (Nettoverbindlichkeiten gegenüber dem Ausland)", "1300A"), ("iip_verb", "Auslandsverbindlichkeiten insgesamt", "1250A"), ("iip_verm", "Auslandsvermögen insgesamt", "1200A")):
        def fk2(r, key=key): return [[d, -v] for d, v in r] if key == "iip_verm" else r
        add(key, name, "ABS,IIP/6.%s.TOT.TOT.T.700.10.Q?startPeriod=1990-Q1" % it, "iip", IQ[0], IQ[1], IQ[2], fkt=fk2)
    # Waren monatlich (ITGS, saisonbereinigt)
    IT = ("ABS, International Trade in Goods (Data API ITGS, saisonbereinigt, laufende Preise, Mio. AUD pro Monat)", "https://www.abs.gov.au/statistics/economy/international-trade/international-trade-goods/latest-release", "ABS, International Trade in Goods")
    for key, name, it, grp in [("m_exp", "Warenexporte insgesamt (pro Monat)", "1000", "monat"), ("m_imp", "Warenimporte insgesamt (pro Monat)", "2000", "monat"), ("m_saldo", "Handelsbilanz Waren (Saldo pro Monat)", "170", "monat"),
                               ("m_erz", "Exporte: Metallerze und Mineralien (pro Monat)", "1400", "monat"), ("m_kohle", "Exporte: Kohle, Koks (pro Monat)", "1450", "monat"),
                               ("m_gas", "Exporte: übrige Brennstoffe, vor allem LNG und Öl (pro Monat)", "1500", "monat"), ("m_gold", "Exporte: Gold, nicht monetär (pro Monat)", "1900", "monat"),
                               ("m_agrar", "Exporte: Agrargüter (pro Monat)", "1100", "monat"), ("m_masch", "Exporte: Maschinen (pro Monat)", "1600", "monat"),
                               ("m_konsum", "Importe: Konsumgüter (pro Monat)", "2100", "monat"), ("m_kapital", "Importe: Investitionsgüter (pro Monat)", "2450", "monat"),
                               ("m_vor", "Importe: Vorleistungen und übrige Waren (pro Monat)", "2800", "monat"), ("m_treib", "Importe: Treibstoffe und Schmierstoffe (pro Monat)", "2950", "monat")]:
        add(key, name, "ABS,ITGS/M1.%s.20.AUS.M?startPeriod=1990-01" % it, grp, IT[0], IT[1], IT[2], ab="1990-01-01")
    return R


def handel_dienste(fehler):
    """Dienstleistungshandel nach Art und Partnerland (ABS, Kalenderjahr)."""
    ART = [("3", "Transport"), ("4", "Reisen (inkl. Studierende)"), ("422", "  davon Reisen zu Ausbildungszwecken"), ("1122", "Bildungsdienste (ohne Reisen)"), ("5", "Bau"), ("6", "Versicherung und Altersvorsorge"),
           ("7", "Finanzdienste"), ("8", "Gebühren für geistiges Eigentum"), ("9", "Telekommunikation, IT und Information"), ("10", "Sonstige Unternehmensdienste"), ("11", "Persönliche, kulturelle und Freizeitdienste"), ("12", "Staatliche Dienste")]
    nm = abs_codes("TRADE_SERV_CNTRY_CY", "COUNTRY")
    r0 = abs_csv("ABS,TRADE_SERV_CNTRY_CY/EXP+IMP.TOTAL.TOT.A?startPeriod=2022")
    jahr = max(x["TIME_PERIOD"] for x in r0)
    vj = str(int(jahr) - 1)
    out = {"jahr": jahr, "vj": vj, "typen": {k: n for k, n in ART}}
    art = {"exp": {}, "imp": {}}
    for x in abs_csv("ABS,TRADE_SERV_CNTRY_CY/EXP+IMP.%s.TOT.A?startPeriod=%s" % ("+".join(k for k, _ in ART) + "+TOTAL", vj)):
        if x.get("OBS_VALUE") in (None, ""): continue
        e = art["exp" if x["EXP_IMP"] == "EXP" else "imp"].setdefault(x["EBOPS"], {})
        e[x["TIME_PERIOD"]] = abs(float(x["OBS_VALUE"]))
    out["art"] = art
    land = {"exp": {}, "imp": {}}
    for x in abs_csv("ABS,TRADE_SERV_CNTRY_CY/EXP+IMP.TOTAL..A?startPeriod=%s" % vj):
        c = x["COUNTRY"]
        n = nm.get(c, c)
        if c == "TOT" or c not in LAENDER or KEIN_LAND.search(n) or x.get("OBS_VALUE") in (None, ""): continue
        land["exp" if x["EXP_IMP"] == "EXP" else "imp"].setdefault(c, {"c": c, "n": n})[x["TIME_PERIOD"]] = abs(float(x["OBS_VALUE"]))
    out["land"] = {r: sorted(([{"c": v["c"], "n": v["n"], "v": v.get(jahr, 0), "vj": v.get(vj, 0)} for v in d.values()]), key=lambda t: -t["v"])[:20] for r, d in land.items()}
    # Ausbildungsreisen nach Land (Exporte)
    try:
        ed = {}
        for x in abs_csv("ABS,TRADE_SERV_CNTRY_CY/EXP.422..A?startPeriod=%s" % jahr):
            c = x["COUNTRY"]; n = nm.get(c, c)
            if c == "TOT" or c not in LAENDER or KEIN_LAND.search(n) or x.get("OBS_VALUE") in (None, ""): continue
            ed[c] = {"c": c, "n": n, "v": abs(float(x["OBS_VALUE"]))}
        out["bildung_land"] = sorted(ed.values(), key=lambda t: -t["v"])[:10]
    except Exception as e: fehler["bildung_land"] = str(e)[:80]
    out["quelle"] = "ABS, International Trade in Services by Country, by EBOPS and Country (Data API TRADE_SERV_CNTRY_CY), Kalenderjahr, Mio. AUD"
    return out


def handel(alt=None):
    fehler = {}
    out = {}
    try: out.update(handel_waren(fehler))
    except Exception as e: fehler["waren"] = str(e)[:120]; print("FEHLER Waren", e, flush=True)
    try: out["reihen"] = handel_reihen(fehler)
    except Exception as e: fehler["reihen"] = str(e)[:120]; print("FEHLER Reihen", e, flush=True)
    try: out["dienste"] = handel_dienste(fehler)
    except Exception as e: fehler["dienste"] = str(e)[:120]; print("FEHLER Dienste", e, flush=True)
    if alt:
        for k, v in alt.items():
            if out.get(k) in (None, [], {}) and k != "_fehler": out[k] = v
    if not out.get("partner") or not out["partner"].get("exp"): raise ValueError("Handelsdaten unvollstaendig")
    out["_fehler"] = fehler
    return out


# ---------------- Finanz und Kredit (Oberthema 2) ----------------
# Quellen: APRA (monatliche und vierteljaehrliche ADI-Statistik, Super-Statistik; Excel-Dateien, ohne Schluessel),
# BIS (Verschuldung, Schuldendienst), ABS Lending Indicators (Data API), RBA E2/D1/F5 (nur Server, jeder Teil einzeln abgesichert).
import urllib.parse
APRA = "https://www.apra.gov.au"
APRA_SEITEN = {
    "monat": ("/news-and-publications/monthly-authorised-deposit-taking-institution-statistics", ("back-series",)),
    "zentral": ("/news-and-publications/quarterly-authorised-deposit-taking-institution-statistics", ("centralised publication",)),
    "leistung": ("/news-and-publications/quarterly-authorised-deposit-taking-institution-statistics", ("institution performance",)),
    "super": ("/news-and-publications/quarterly-superannuation-statistics", ("superannuation performance statistics",)),
}
BIG4 = [("cba", "Commonwealth Bank", "Commonwealth Bank"), ("wbc", "Westpac", "Westpac"),
        ("nab", "NAB", "National Australia Bank"), ("anz", "ANZ", "Australia and New Zealand Banking")]


def apra_link(key):
    seite, muster = APRA_SEITEN[key]
    t = get(APRA + seite)
    for h in re.findall(r'href="([^"]+\.xlsx)"', t):
        u = urllib.parse.unquote(h).lower()
        if all(m in u for m in muster) and "june_2019" not in u:
            return APRA + h if h.startswith("/") else h
    raise ValueError("APRA-Link nicht gefunden: " + key)


def q_ende(txt):
    """'Sep 2026' / 'Sep 2023*' -> '2026-09-30'"""
    m = re.match(r"\s*([A-Za-z]{3})\s+(\d{4})", str(txt))
    if not m or m.group(1).lower() not in MON: return None
    mo = MON[m.group(1).lower()]
    return "%s-%02d-%02d" % (m.group(2), mo, {3: 31, 6: 30, 9: 30, 12: 31}.get(mo, 28))


def num(v):
    return v if isinstance(v, float) else None


def zeile_mit(rows, label, ab=0):
    for i in range(ab, len(rows)):
        z = rows[i]
        if z and isinstance(z[0], str) and z[0].strip().lower() == label.strip().lower(): return i
    raise ValueError("Zeile nicht gefunden: " + label)


def kopf_quartale(rows, minimum=8):
    """Findet die Kopfzeile mit Quartalsangaben ('Dec 2004' ...) -> (Zeilenindex, {Spalte: Datum})"""
    for i, z in enumerate(rows[:40]):
        sp = {j: q_ende(x) for j, x in enumerate(z) if isinstance(x, str) and re.match(r"\s*[A-Z][a-z]{2} \d{4}\*?\s*$", x)}
        sp = {j: d for j, d in sp.items() if d}
        if len(sp) >= minimum: return i, sp
    raise ValueError("Quartalskopf nicht erkannt")


def reihe_aus(rows, label, kopf, faktor=1.0, ab=0, ab_datum="2000-01-01"):
    i = zeile_mit(rows, label, ab)
    out = []
    for j, d in kopf.items():
        v = rows[i][j] if j < len(rows[i]) else None
        if isinstance(v, float) and d >= ab_datum: out.append([d, round(v * faktor, 4)])
    return sorted(out)


def apra_monat(daten):
    rows = xlsx_blatt(daten, "Table 1")
    h = next(i for i, z in enumerate(rows[:8]) if z and z[0] == "Period")
    kop = [str(x or "") for x in rows[h]]

    def sp(*teile):
        return next(j for j, k in enumerate(kop) if all(t.lower() in k.lower() for t in teile))
    C = {"aktiva": sp("total residents assets"), "kredite": sp("total residents loans"), "unt": sp("loans to non-financial"),
         "fin": sp("loans to financial"), "staat": sp("loans to general government"), "eigen": sp("owner-occ"), "invest": sp("investment"),
         "karten": sp("credit cards"), "hh_sonst": sp("loans to households: other"), "einlagen": sp("total residents deposits"),
         "ein_hh": sp("deposits by households"), "ein_unt": sp("deposits by non-financial")}
    # Spalte 'investment' kann auch 'Investment securities' treffen: nur Haushaltskredite gelten
    C["invest"] = next(j for j, k in enumerate(kop) if "households" in k.lower() and "investment" in k.lower())
    gesamt, big = {}, {k: {} for k, _, _ in BIG4}
    namen = {}
    for z in rows[h + 1:]:
        if len(z) < 30 or not isinstance(z[0], float): continue
        ym = xl_datum(z[0])[:7]
        nm = str(z[2] if len(z) > 2 else "")
        if nm.lower().startswith("total"): continue
        g = gesamt.setdefault(ym, {k: 0.0 for k in C})
        for k, j in C.items():
            v = z[j] if j < len(z) else None
            if isinstance(v, float): g[k] += v
        for key, _, teil in BIG4:
            if nm.startswith(teil):
                b = big[key].setdefault(ym, {k: 0.0 for k in C})
                namen[key] = nm
                for k, j in C.items():
                    v = z[j] if j < len(z) else None
                    if isinstance(v, float): b[k] += v
    mon = sorted(gesamt)
    if len(mon) < 12: raise ValueError("Monatsstatistik zu kurz")

    def ser(dct, k):
        return [[m + "-01", round(dct[m][k] / 1000.0, 2)] for m in mon if m in dct]
    out = {"stand": mon[-1], "gesamt": {k: ser(gesamt, k) for k in C}, "banken": {}}
    for key, kurz, _ in BIG4:
        if not big[key]: raise ValueError("Bank fehlt: " + key)
        out["banken"][key] = {"name": namen[key], "kurz": kurz, **{k: ser(big[key], k) for k in ("aktiva", "kredite", "einlagen", "eigen", "invest", "ein_hh")}}
    for k in ("kredite", "einlagen", "aktiva"):
        a = []
        for m in mon:
            s4 = sum(big[b][m][k] for b, _, _ in BIG4 if m in big[b])
            a.append([m + "-01", round(100.0 * s4 / gesamt[m][k], 2)])
        out["anteil_" + k] = a
    return out


def apra_zentral(daten):
    rows = xlsx_blatt(daten, "Table 4")
    h = next(i for i, z in enumerate(rows[:8]) if z and z[0] == "Period")
    kop = [str(x or "") for x in rows[h]]

    def sp(*teile):
        return next(j for j, k in enumerate(kop) if all(t.lower() in k.lower() for t in teile))
    cd, cs, ce = sp("entity quarter end"), sp("sector"), sp("entity")
    ce = next(j for j, k in enumerate(kop) if k.strip().lower() == "entity")
    cc, cr, cq = sp("total common equity tier 1"), sp("total risk-weighted"), sp("common equity tier 1 capital ratio")
    ct, cl, cn = sp("total capital ratio"), sp("mean liquidity"), sp("net stable")
    cet1 = sp("total common equity tier 1 capital")
    per, sek = {}, {}
    for z in rows[h + 1:]:
        if len(z) <= cs or not isinstance(z[cd], float): continue
        z = list(z) + [None] * (len(kop) - len(z))
        d = xl_datum(z[cd]); nm = str(z[ce]); sector = str(z[cs])
        if sector in ("Major banks", "Other domestic banks", "Foreign subsidiary banks", "Foreign branch banks"):
            s = sek.setdefault(sector, {}).setdefault(xl_datum(z[0]), [0.0, 0.0])
            if isinstance(z[cet1], float) and isinstance(z[cr], float): s[0] += z[cet1]; s[1] += z[cr]
        for key, _, teil in BIG4:
            if sector == "Major banks" and nm.startswith(teil):
                f = lambda j, m=100.0: round(z[j] * m, 2) if isinstance(z[j], float) else None
                per.setdefault(key, {})[d] = {"cet1": f(cq), "tcr": f(ct), "lcr": f(cl), "nsfr": f(cn), "cet1m": round(z[cet1] / 1000.0, 2) if isinstance(z[cet1], float) else None, "rwa": round(z[cr] / 1000.0, 2) if isinstance(z[cr], float) else None}
    if len(per) < 4: raise ValueError("Grossbanken in Zentralstatistik fehlen")
    out = {"banken": {}, "sektor": {}}
    for key, d in per.items():
        out["banken"][key] = {k: sorted([[x, v[k]] for x, v in d.items() if v.get(k) is not None]) for k in ("cet1", "tcr", "lcr", "nsfr", "cet1m", "rwa")}
    for s, d in sek.items():
        out["sektor"][s] = sorted([[x, round(100.0 * v[0] / v[1], 2)] for x, v in d.items() if v[1]])
    return out


def apra_leistung(daten):
    rows = xlsx_blatt(daten, "Tab 4d")
    _, kopf = kopf_quartale(rows)
    kopf = {j: d for j, d in kopf.items() if d >= "2013-01-01"}
    out = {}
    for k, lab, f in (("npl", "Non-performing to loans and advances", 100.0), ("npl_mrd", "Non-performing", 1 / 1000.0), ("kredite_mrd", "Gross loans and advances", 1 / 1000.0)):
        try:
            ab = zeile_mit(rows, "Credit exposures") if k == "npl_mrd" else 0
            out[k] = reihe_aus(rows, lab, kopf, f, ab, "2013-01-01")
        except Exception as e:
            print("Tab 4d:", k, e, flush=True)
    if not out.get("npl"): raise ValueError("Vermoegensqualitaet (Tab 4d) leer")
    return out


def apra_super(daten):
    out = {}
    rows = xlsx_blatt(daten, "KeyStats ")
    _, kopf = kopf_quartale(rows, 4)
    stop = next(i for i, z in enumerate(rows) if any(isinstance(x, str) and x.strip() == "Number of entities" for x in z[:2]))
    teil = rows[:stop]
    typen = {}
    for lab, k in (("Industry", "industrie"), ("Public sector", "oeffentlich"), ("Retail", "retail"), ("Corporate", "unternehmen"),
                   ("Small APRA funds", "klein"), ("Self-managed super funds", "smsf"), ("Exempt public sector superannuation schemes", "befreit"),
                   ("Balance of life office statutory funds", "leben"), ("Total", "gesamt"), ("Total APRA-regulated", "apra")):
        i = zeile_mit(teil, lab)
        typen[k] = sorted([[d, round(rows[i][j], 2)] for j, d in kopf.items() if j < len(rows[i]) and isinstance(rows[i][j], float)])
    out["typen"] = typen
    r1 = xlsx_blatt(daten, "Table 1a")
    _, k1 = kopf_quartale(r1)
    ser = {}
    for k, lab, f in (("beitr", "Total contributions", 1 / 1000.0), ("arbeitgeber", "Employer", 1 / 1000.0), ("sg", "of which: Super guarantee contributions", 1 / 1000.0),
                      ("mitglieder", "Member", 1 / 1000.0), ("leistungen", "Benefit payments", 1 / 1000.0), ("netto", "Net contribution flows", 1 / 1000.0),
                      ("ertrag", "Net earnings after tax", 1 / 1000.0), ("vermoegen", "Net assets at the end of the quarter", 1 / 1000.0)):
        try: ser[k] = reihe_aus(r1, lab, k1, f, 0, "2004-01-01")
        except Exception as e: print("Super 1a:", k, e, flush=True)
    r3 = xlsx_blatt(daten, "Table 1c")
    _, k3 = kopf_quartale(r3)
    for k, lab in (("rendite_q", "Rate of Return (%)"), ("rendite_5j", "Five year annualised Rate of Return (%)")):
        try: ser[k] = reihe_aus(r3, lab, k3, 100.0, 0, "2004-01-01")
        except Exception as e: print("Super 1c:", k, e, flush=True)
    out["reihen"] = ser
    try:
        ra = xlsx_blatt(daten, "Table 1d")
        _, ka = kopf_quartale(ra)
        jl = max(ka.values())
        cj = next(j for j, d in ka.items() if d == jl)
        st = zeile_mit(ra, "Total investments")
        tot = ra[st][cj]
        al = []
        for lab, de in (("Cash", "Bargeld und Einlagen"), ("Fixed income", "Anleihen"), ("Equity", "Aktien"), ("Property", "Immobilien"),
                        ("Infrastructure", "Infrastruktur"), ("Commodities", "Rohstoffe"), ("Other", "Sonstiges")):
            i = zeile_mit(ra[:st + 1], lab)
            al.append([de, round(ra[i][cj] / 1000.0, 1), round(100.0 * ra[i][cj] / tot, 1)])
        out["alloc"] = {"stand": jl, "teile": al}
    except Exception as e:
        print("Super Anlageklassen:", e, flush=True)
    if not typen.get("gesamt"): raise ValueError("Super: Gesamtvermoegen fehlt")
    return out


def bis_dsr(b):
    r = list(csv.DictReader(io.StringIO(get("https://stats.bis.org/api/v2/data/dataflow/BIS/WS_DSR/1.0/Q.AU.%s?format=csv&startPeriod=1999-Q1" % b))))
    out = []
    for x in r:
        m = re.fullmatch(r"(\d{4})-Q([1-4])", x.get("TIME_PERIOD", ""))
        if m and x.get("OBS_VALUE"): out.append(["%s-%02d-01" % (m.group(1), (int(m.group(2)) - 1) * 3 + 1), round(float(x["OBS_VALUE"]), 1)])
    if not out: raise ValueError("BIS DSR leer")
    return out


def abs_vergabe():
    """ABS Lending Indicators (neu vergebene Kredite, saisonbereinigt, Mrd. AUD pro Quartal)"""
    def q(p):
        m = re.fullmatch(r"(\d{4})-Q([1-4])", p)
        return "%s-%02d-01" % (m.group(1), (int(m.group(2)) - 1) * 3 + 1) if m else None
    out = {}
    for x in abs_csv("ABS,LEND_HOUSING/all?startPeriod=2010-Q1"):
        if (x["MEASURE"], x["LOAN_PURPOSE"], x["LENDER_TYPE"], x["TSEST"], x["REGION"]) != ("FIN_VAL", "TOTDWELL", "TOT", "20", "AUS"): continue
        k = {"TOT": "wohn", "DV5167": "eigen", "DV5168": "invest"}.get(x["HOUSING_PURPOSE"])
        d = q(x["TIME_PERIOD"])
        if k and d and x["OBS_VALUE"]: out.setdefault(k, []).append([d, round(float(x["OBS_VALUE"]) / 1000.0, 2)])
    for x in abs_csv("ABS,LEND_PERSONAL/all?startPeriod=2010-Q1"):
        if (x["MEASURE"], x["LOAN_PURPOSE"], x["LOAN_TYPE"], x["LENDER_TYPE"], x["TSEST"], x["REGION"]) != ("FIN_VAL", "TOTLOANPURP_EXCLREFIN", "DV8270", "TOT", "20", "AUS"): continue
        d = q(x["TIME_PERIOD"])
        if d and x["OBS_VALUE"]: out.setdefault("persoenlich", []).append([d, round(float(x["OBS_VALUE"]) / 1000.0, 2)])
    for k in out: out[k].sort()
    if not out.get("wohn"): raise ValueError("Lending Indicators leer")
    return out


def rba_haushalt():
    """RBA E2 (Haushaltsfinanzen), D1 Geldmenge, F5 Zinsen: Titel werden gesucht, nicht Kennungen geraten. Nur Server."""
    out = {}
    t = rba_tabelle("e2")

    def suche(pos, neg=()):
        for i, s in t.items():
            n = s["n"].lower()
            if all(p in n for p in pos) and not any(x in n for x in neg) and s["r"]:
                r = [[d, v] for d, v in s["r"] if isinstance(v, float) and d >= "1990-01-01"]
                if r: return {"id": i, "n": s["n"], "r": r}
        return None
    for k, pos, neg in (("schuld_eink", ("household debt", "income"), ("housing", "servic", "excluding")),
                        ("wohnschuld_eink", ("housing debt", "income"), ("servic", "investor", "owner")),
                        ):
        try:
            r = suche(pos, neg)
            if r: out[k] = r
            else: print("RBA E2: nichts gefunden fuer", k, flush=True)
        except Exception as e: print("RBA E2", k, e, flush=True)
    try:
        d1 = rba_tabelle("d1")
        out["geldmenge12"] = reihe(d1, [], ["broad money", "12-month"], "1990-01-01", False)
    except Exception as e: print("RBA D1 Geldmenge:", e, flush=True)
    try:
        f5 = rba_tabelle("f5")
        out["var_invest"] = reihe(f5, [], ["housing loans", "banks", "variable", "standard", "investor"], "1990-01-01", False)
    except Exception as e: print("RBA F5 Investor:", e, flush=True)
    if not out: raise ValueError("RBA-Haushaltsdaten leer")
    return out


def finanz(alt=None):
    alt = alt or {}
    fehler, out, links = {}, {}, dict(alt.get("_links") or {})

    def teil(name, f):
        try: out[name] = f()
        except Exception as e:
            fehler[name] = str(e)[:140]; print("FEHLER Finanz", name, e, flush=True)
            if alt.get(name) is not None: out[name] = alt[name]

    def apra(key, name, f):
        try:
            link = apra_link(key)
        except Exception as e:
            fehler[name] = str(e)[:140]; print("FEHLER Finanz", name, e, flush=True)
            if alt.get(name) is not None: out[name] = alt[name]
            return
        if links.get(key) == link and alt.get(name):
            out[name] = alt[name]; print("Finanz", name, "unveraendert (Link gleich)", flush=True); return
        try:
            out[name] = f(get_bytes(link)); links[key] = link
        except Exception as e:
            fehler[name] = str(e)[:140]; print("FEHLER Finanz", name, e, flush=True)
            if alt.get(name) is not None: out[name] = alt[name]
    apra("monat", "monat", apra_monat)
    apra("zentral", "kapital", apra_zentral)
    apra("leistung", "qualitaet", apra_leistung)
    apra("super", "super", apra_super)
    teil("bis", lambda: {"P": bis_reihe("P", "M"), "H": bis_reihe("H", "M"), "N": bis_reihe("N", "M"), "G": bis_reihe("G", "M"),
                         "dsr_h": bis_dsr("H"), "dsr_p": bis_dsr("P")})
    teil("vergabe", abs_vergabe)
    teil("rba", rba_haushalt)
    teil("sparquote", lambda: abs_serie("ABS,ANA_AGG/M7.HSR.20.AUS.Q?startPeriod=1990-Q1", "1990-01-01"))
    out["_links"] = links
    out["_fehler"] = fehler
    if not out.get("monat") or not out.get("super"): raise ValueError("Finanzdaten unvollstaendig")
    return out


# ---------------- Immobilien (Oberthema 11) ----------------
# Quellen (alle ABS Data API, ohne Schluessel): RES_DWELL (Medianpreise je Region), RES_DWELL_ST (Wohnungsbestand je Staat),
# LEND_HOUSING (neue Wohnkredite), BA_GCCSA (Baugenehmigungen), BUILDING_ACTIVITY (Baubeginne/Fertigstellungen/im Bau),
# NOM_FY und ERP_Q (Zuwanderung, Bevoelkerung), CPI (Mieten, Jahresrate, 8 Hauptstaedte), Census 2021 G02 (Median Miete je Woche, GCCSA).
IMM_GCCSA = {"1GSYD": "Greater Sydney", "1RNSW": "Rest of NSW", "2GMEL": "Greater Melbourne", "2RVIC": "Rest of Vic.", "3GBRI": "Greater Brisbane", "3RQLD": "Rest of Qld",
             "4GADE": "Greater Adelaide", "4RSAU": "Rest of SA", "5GPER": "Greater Perth", "5RWAU": "Rest of WA", "6GHOB": "Greater Hobart", "6RTAS": "Rest of Tas.",
             "7GDAR": "Greater Darwin", "7RNTE": "Rest of NT", "8ACTE": "Australian Capital Territory"}
IMM_STAATEN = {"1": "New South Wales", "2": "Victoria", "3": "Queensland", "4": "Südaustralien", "5": "Westaustralien", "6": "Tasmanien", "7": "Nordterritorium", "8": "Hauptstadtterritorium", "AUS": "Australien"}


def imm_datum(p):
    m = re.fullmatch(r"(\d{4})-Q([1-4])", p)
    if m: return "%s-%02d-01" % (m.group(1), (int(m.group(2)) - 1) * 3 + 1)
    m = re.fullmatch(r"(\d{4})-(\d{2})", p)
    if m: return p + "-01"
    m = re.fullmatch(r"(\d{4})", p)
    return p + "-01-01" if m else None


def imm_reihe(rows, faktor=1.0, runden=2):
    out = []
    for x in rows:
        d = imm_datum(x.get("TIME_PERIOD", ""))
        v = x.get("OBS_VALUE")
        if d and v not in (None, ""):
            try: out.append([d, round(float(v) * faktor, runden)])
            except ValueError: pass
    out.sort()
    return out


def imm_mult(x):
    try: return 10 ** int(x.get("UNIT_MULT") or 0)
    except ValueError: return 1


def imm_preise():
    namen = abs_codes("RES_DWELL", "MEASURE")
    code = {}
    for k, n in namen.items():
        n = n.lower()
        if "median" in n and "house" in n: code["haus"] = k
        elif "median" in n and "attached" in n: code["wohn"] = k
        elif "number" in n and "house" in n: code["haus_n"] = k
        elif "number" in n and "attached" in n: code["wohn_n"] = k
    if len(code) < 4: raise ValueError("RES_DWELL Messgroessen nicht gefunden: " + str(namen))
    umk = {v: k for k, v in code.items()}
    roh = {}
    for x in abs_csv("ABS,RES_DWELL/all?startPeriod=2011-Q1"):
        r, m = x["REGION"], umk.get(x["MEASURE"])
        if r in IMM_GCCSA and m and x["OBS_VALUE"]:
            roh.setdefault(r, {}).setdefault(m, []).append(x)
    out = {}
    for r, d in roh.items():
        out[r] = {"n": IMM_GCCSA[r]}
        for m, rows in d.items():
            out[r][m] = imm_reihe(rows, imm_mult(rows[0]), 0)
    if len(out) < 12: raise ValueError("RES_DWELL: zu wenige Regionen")
    return out


def imm_miete():
    census = {}
    for x in abs_csv("ABS,C21_G02_SA2/6..GCCSA.?startPeriod=2021"):
        if x["REGION"] in IMM_GCCSA and x["OBS_VALUE"]: census[x["REGION"]] = float(x["OBS_VALUE"])
    cpr = {"1": "1GSYD", "2": "2GMEL", "3": "3GBRI", "4": "4GADE", "5": "5GPER", "6": "6GHOB", "7": "7GDAR", "8": "8ACTE", "50": "AUS"}
    roh = {}
    for x in abs_csv("ABS,CPI,2.0.0/3.115522.10.1+2+3+4+5+6+7+8+50.M?startPeriod=2015-01"):
        c = cpr.get(x["REGION"])
        if c: roh.setdefault(c, []).append(x)
    jahr = {c: imm_reihe(r) for c, r in roh.items()}
    if not census and not jahr: raise ValueError("Mieten leer")
    return {"census": census, "census_jahr": "2021", "jahr": jahr}


def imm_bestand():
    namen = {"1": "wert", "2": "wert_hh", "4": "anzahl", "5": "mittel"}
    roh = {}
    for x in abs_csv("ABS,RES_DWELL_ST/all?startPeriod=2011-Q1"):
        r, m = x["REGION"], namen.get(x["MEASURE"])
        if r in IMM_STAATEN and m and x["OBS_VALUE"]: roh.setdefault(r, {}).setdefault(m, []).append(x)
    out = {}
    for r, d in roh.items():
        out[r] = {"n": IMM_STAATEN[r]}
        for m, rows in d.items():
            f = imm_mult(rows[0])
            # Betrag in Mrd. AUD (wert), Anzahl in Tausend (anzahl), Preis in AUD (mittel)
            out[r][m] = imm_reihe(rows, f / 1e9 if m in ("wert", "wert_hh") else (f / 1000.0 if m == "anzahl" else f), 1 if m != "mittel" else 0)
    if not out: raise ValueError("Wohnungsbestand leer")
    return out


def imm_kredit():
    rows = abs_csv("ABS,LEND_HOUSING/all?startPeriod=2010-Q1")

    def ser(f, faktor=1.0, runden=2):
        return imm_reihe([x for x in rows if f(x)], faktor, runden)
    ok = lambda x: x["TSEST"] == "20" and x["LENDER_TYPE"] == "TOT"
    aus = {
        "wohn": ser(lambda x: ok(x) and x["MEASURE"] == "FIN_VAL" and x["LOAN_PURPOSE"] == "TOTDWELL" and x["HOUSING_PURPOSE"] == "TOT" and x["REGION"] == "AUS", 0.001),
        "eigen": ser(lambda x: ok(x) and x["MEASURE"] == "FIN_VAL" and x["LOAN_PURPOSE"] == "TOTDWELL" and x["HOUSING_PURPOSE"] == "DV5167" and x["REGION"] == "AUS", 0.001),
        "invest": ser(lambda x: ok(x) and x["MEASURE"] == "FIN_VAL" and x["LOAN_PURPOSE"] == "TOTDWELL" and x["HOUSING_PURPOSE"] == "DV5168" and x["REGION"] == "AUS", 0.001),
        "erst_wert": ser(lambda x: ok(x) and x["MEASURE"] == "FIN_VAL" and x["LOAN_PURPOSE"] == "TOTHOUS" and x["HOUSING_PURPOSE"] == "DV5167_FHB" and x["REGION"] == "AUS", 0.001),
        "erst_anzahl": ser(lambda x: ok(x) and x["MEASURE"] == "FIN_NUM" and x["LOAN_PURPOSE"] == "TOTHOUS" and x["HOUSING_PURPOSE"] == "DV5167_FHB" and x["REGION"] == "AUS", 1, 0),
        "wohn_anzahl": ser(lambda x: ok(x) and x["MEASURE"] == "FIN_NUM" and x["LOAN_PURPOSE"] == "TOTDWELL" and x["HOUSING_PURPOSE"] == "TOT" and x["REGION"] == "AUS", 1, 0),
        "ausland": ser(lambda x: x["TSEST"] == "10" and x["LENDER_TYPE"] == "TOT" and x["MEASURE"] == "FIN_VAL" and x["LOAN_PURPOSE"] == "TOTLOANPURP" and x["HOUSING_PURPOSE"] == "DV8394" and x["REGION"] == "AUS", 0.001),
    }
    st = {}
    for c in "12345678":
        r = ser(lambda x, c=c: ok(x) and x["MEASURE"] == "FIN_VAL" and x["LOAN_PURPOSE"] == "TOTDWELL" and x["HOUSING_PURPOSE"] == "TOT" and x["REGION"] == c, 0.001)
        if r: st[c] = r
    if not aus["wohn"]: raise ValueError("Lending Indicators leer")
    return {"aus": aus, "staaten": st}


def imm_bau():
    out = {"genehmigt": {}, "genehmigt12": {}, "aktivitaet": {}}
    roh = {}
    for x in abs_csv("ABS,BA_GCCSA/1.1.9.TOT.100.10..M?startPeriod=2004-01"):
        roh.setdefault(x["REGION"], []).append(x)
    for r, rows in roh.items():
        s = imm_reihe(rows, 1, 0)
        if len(s) < 14: continue
        if r == "AUS": out["genehmigt"][r] = s   # monatliche Reihe nur fuer Australien, sonst nur die 12-Monats-Summe
        out["genehmigt12"][r] = [[s[i][0], sum(v for _, v in s[i - 11:i + 1])] for i in range(11, len(s))]
    for m, k in (("M6", "begonnen"), ("M7", "fertig"), ("M8", "im_bau")):
        roh, art = {}, None
        # Baubeginne und Fertigstellungen gibt es saisonbereinigt, "im Bau" nur als Originalreihe: Kandidaten der Reihe nach probieren
        for w, ts in (("1", "20"), ("TOT", "20"), ("1", "10"), ("TOT", "10")):
            try: rows = abs_csv("ABS,BUILDING_ACTIVITY/%s..CUR.%s.9.100.%s.Q?startPeriod=2004-Q1" % (m, w, ts))
            except Exception: continue
            if rows:
                for x in rows: roh.setdefault(x["REGION"], []).append(x)
                art = "saisonbereinigt" if ts == "20" else "Original"
                break
        for r, rows in roh.items():
            out["aktivitaet"].setdefault(r, {})[k] = imm_reihe(rows, 1, 0)
        out.setdefault("aktivitaet_art", {})[k] = art
    if not out["genehmigt"].get("AUS"): raise ValueError("Baugenehmigungen leer")
    return out


def imm_zuwanderung():
    out = {"nom": {}, "ankunft": {}, "abgang": {}, "bev": {}, "bev_j": {}}
    for m, k in (("3", "nom"), ("1", "ankunft"), ("2", "abgang")):
        roh = {}
        for x in abs_csv("ABS,NOM_FY/%s.TOT.3..A?startPeriod=2005" % m):
            roh.setdefault(x["REGION"], []).append(x)
        for r, rows in roh.items():
            if r in IMM_STAATEN: out[k][r] = imm_reihe(rows, 1, 0)
    for m, k, f, d in (("1", "bev", 1 / 1e6, 3), ("3", "bev_j", 1, 2)):
        roh = {}
        for x in abs_csv("ABS,ERP_Q/%s.3.TOT..Q?startPeriod=2005-Q1" % m):
            roh.setdefault(x["REGION"], []).append(x)
        for r, rows in roh.items():
            if r in IMM_STAATEN: out[k][r] = imm_reihe(rows, f, d)
    if not out["nom"].get("AUS"): raise ValueError("Zuwanderung leer")
    return out


def immobilien(alt=None):
    alt = alt or {}
    fehler, out = {}, {}
    for name, f in (("preise", imm_preise), ("miete", imm_miete), ("bestand", imm_bestand), ("kredit", imm_kredit), ("bau", imm_bau), ("zuwanderung", imm_zuwanderung)):
        try: out[name] = f()
        except Exception as e:
            fehler[name] = str(e)[:140]; print("FEHLER Immobilien", name, e, flush=True)
            if alt.get(name) is not None: out[name] = alt[name]
    out["_fehler"] = fehler
    if not out.get("preise"): raise ValueError("Immobilien: keine Preisdaten")
    return out


# ---------------- Zusammenbau ----------------
def zentralbank(fehler):
    zb = {}

    def teil(name, f):
        try: zb[name] = f()
        except Exception as e:
            fehler[name] = str(e)[:140]; print("FEHLER", name, e, flush=True)

    def cash_tag():
        t = rba_tabelle("f1")
        return reihe(t, ["FIRMMCRTD"], ["cash rate target"])
    def bilanz():
        t = rba_tabelle("a1")
        return {"aktiva": reihe(t, ["ARBAATAW"], ["total assets"], "2013-01-01", False),
                "wertpapiere": reihe(t, ["ARBAAASTW"], ["australian dollar securities"], "2013-01-01", False),
                "banknoten": reihe(t, ["ARBALNOIW"], ["notes on issue"], "2013-01-01", False),
                "es": reihe(t, ["ARBALESBW"], ["exchange settlement"], "2013-01-01", False),
                "regierung": reihe(t, ["ARBALDOGIAGW"], ["australian government deposits"], "2013-01-01", False)}
    def kredit():
        t = rba_tabelle("d1")
        return {"haus12": reihe(t, ["DGFACH12"], ["housing", "12-month"], "1990-01-01", False),
                "eigen12": reihe(t, ["DGFACOH12"], ["owner-occupier", "12-month"], "1990-01-01", False),
                "invest12": reihe(t, ["DGFACIH12"], ["investor", "12-month"], "1990-01-01", False)}
    def kreditzins():
        t = rba_tabelle("f5")
        return {"var_eigen": reihe(t, [], ["housing loans", "banks", "variable", "standard", "owner-occupier"], "1990-01-01", False)}
    def aud():
        neu = reihe(rba_tabelle("f11.1"), ["FXRUSD"], ["a$1=usd"], "1990-01-01")
        try:
            alt = reihe(rba_tabelle("f11"), ["FXRUSD"], ["a$1=usd"], "1990-01-01")
            m = {d[:7]: [d, v] for d, v in alt["r"]}
            for d, v in neu["r"]: m[d[:7]] = [d, v]
            neu["r"] = [m[k] for k in sorted(m)]
        except Exception as e:
            print("AUD Altreihe (F11) nicht verfuegbar:", e, flush=True)
        return neu
    def rendite():
        t = rba_tabelle("f2")
        return reihe(t, ["FCMYGBAG10D"], ["10 year"], "1990-01-01", True)
    def haushalt_bis():
        return {"H": bis_reihe("H", "M"), "N": bis_reihe("N", "M")}

    for n, f in [("beschluesse", beschluesse), ("cash_tag", cash_tag), ("bilanz", bilanz), ("kredit", kredit),
                 ("kreditzins", kreditzins), ("aud", aud), ("rendite", rendite),
                 ("cashseite", cashseite), ("rahmen", rahmen), ("mitglieder", mitglieder), ("termine", termine), ("smp", smp), ("cpi", abs_cpi), ("cpi_q", oecd_cpi_q), ("alq", abs_alq),
                 ("schulden_bis", haushalt_bis)]:
        teil(n, f)
    try: zb["abstimmung"] = abstimmung(zb.get("cashseite") or [])
    except Exception as e: fehler["abstimmung"] = str(e)[:140]; print("FEHLER abstimmung", e, flush=True)
    return zb


# ---------------- Oberthema 4: Wirtschaft ----------------
WI_BRANCHEN = [("A", "Land-, Forstwirtschaft, Fischerei", "Agriculture, forestry and fishing (A)"), ("B", "Bergbau", "Mining (B)"), ("C", "Verarbeitendes Gewerbe", "Manufacturing (C)"),
               ("D", "Strom, Gas, Wasser, Abfall", "Electricity, gas, water and waste services (D)"), ("E", "Bau", "Construction (E)"), ("F", "Großhandel", "Wholesale trade (F)"),
               ("G", "Einzelhandel", "Retail trade (G)"), ("H", "Gastgewerbe", "Accommodation and food services (H)"), ("I", "Verkehr, Post, Lagerei", "Transport, postal and warehousing (I)"),
               ("J", "Medien und Telekommunikation", "Information media and telecommunications (J)"), ("K", "Finanzen und Versicherungen", "Financial and insurance services (K)"),
               ("L", "Vermietung und Immobilien", "Rental, hiring and real estate services (L)"), ("M", "Freiberufliche und technische Dienste", "Professional, scientific and technical services (M)"),
               ("N", "Verwaltungs- und Unterstützungsdienste", "Administrative and support services (N)"), ("O", "Öffentliche Verwaltung und Sicherheit", "Public administration and safety (O)"),
               ("P", "Bildung", "Education and training (P)"), ("Q", "Gesundheit und Soziales", "Health care and social assistance (Q)"), ("R", "Kunst und Erholung", "Arts and recreation services (R)"),
               ("S", "Sonstige Dienste", "Other services (S)"), ("W", "Wohnungseigentum (unterstellte Mieten)", "Ownership of dwellings")]


def wi_q(d):
    """'2026-Q3' -> '2026-07-01'"""
    m = re.fullmatch(r"(\d{4})-Q([1-4])", d)
    return "%s-%02d-01" % (m.group(1), (int(m.group(2)) - 1) * 3 + 1) if m else None


def wi_reihe(rows, **f):
    """Quartalsreihe aus ABS-CSV-Zeilen; f = Spaltenfilter (z. B. MEASURE='M1')."""
    out = []
    for x in rows:
        if all(x.get(k) == v for k, v in f.items()) and x.get("OBS_VALUE") not in (None, ""):
            d = wi_q(x.get("TIME_PERIOD", ""))
            if d:
                try: out.append([d, round(float(x["OBS_VALUE"]) * 10 ** int(x.get("UNIT_MULT") or 0) / (10 ** int(x.get("UNIT_MULT") or 0)), 3)])
                except ValueError: pass
    out.sort()
    return out


def wi_yoy(r, abs_=False):
    return [[r[i][0], round((r[i][1] / r[i - 4][1] - 1) * 100, 2)] for i in range(4, len(r)) if r[i - 4][1]]


def wi_bip():
    rows = abs_csv("ABS,ANA_AGG,1.0.0/all?startPeriod=1989-Q1&detail=dataonly")
    A = lambda m, i, t="20": wi_reihe(rows, MEASURE=m, DATA_ITEM=i, TSEST=t)
    niv = A("M1", "GPM"); kopf = A("M1", "GPM_PCA"); nom = A("M3", "GPM")
    out = {"niveau": [p for p in niv if p[0] >= "1990-01-01"], "q": A("M2", "GPM"), "j": [p for p in wi_yoy(niv) if p[0] >= "1990-01-01"],
           "nominal": [p for p in nom if p[0] >= "1990-01-01"], "kopf": [p for p in kopf if p[0] >= "1990-01-01"], "kopf_nom": A("M3", "GPM_PCA"),
           "kopf_j": [p for p in wi_yoy(kopf) if p[0] >= "1990-01-01"],
           "stunde": A("M5", "GPM_PHW"), "stunde_q": A("M6", "GPM_PHW"), "markt_stunde": A("M5", "GVA_MKT_PHW"), "std": A("M5", "GPM_HRW"), "std_q": A("M6", "GPM_HRW"),
           "ulc": A("M5", "RULC_LAB", "30"), "tot": A("M5", "TTR"), "tot_q": A("M6", "TTR"), "nachfrage": A("M5", "DFD"), "nachfrage_q": A("M6", "DFD"),
           "gni_q": A("M2", "GNI")}
    out["stunde_j"] = [p for p in wi_yoy(out["stunde"]) if p[0] >= "1990-01-01"]
    out["markt_stunde_j"] = [p for p in wi_yoy(out["markt_stunde"]) if p[0] >= "1990-01-01"]
    out["ulc_j"] = [p for p in wi_yoy(out["ulc"]) if p[0] >= "1990-01-01"]
    out["tot_j"] = [p for p in wi_yoy(out["tot"]) if p[0] >= "1990-01-01"]
    for k in ("stunde", "markt_stunde", "std", "ulc", "tot", "nachfrage"): out[k] = [p for p in out[k] if p[0] >= "1990-01-01"]
    if not out["niveau"] or not out["q"]: raise ValueError("ANA_AGG leer")
    return out


def wi_verwendung():
    rows = abs_csv("ABS,ANA_EXP,1.0.0/all?startPeriod=1989-Q1&detail=dataonly")
    def S(m, item, sec): return wi_reihe(rows, MEASURE=m, DATA_ITEM=item, SECTOR=sec, TSEST="20")
    gdp = dict(S("C", "GPM", "SSS"))
    teile = {"konsum_h": ("FCE", "PHS"), "konsum_staat": ("FCE", "GGS"), "invest": ("GFC", "SSS"), "lager": ("IST", "SSS"), "export": ("XGS", "SSS"), "import": ("MGS", "SSS")}
    anteil = {}
    for k, (it, sec) in teile.items():
        r = S("C", it, sec)
        anteil[k] = [[d, round(v / gdp[d] * 100, 2)] for d, v in r if gdp.get(d) and d >= "1990-01-01"]
    beitr = {"konsum_h": S("TCH", "FCE", "PHS"), "konsum_staat": S("TCH", "FCE", "GGS"), "invest_priv": S("TCH", "GFC", "PSS"), "invest_oeff": S("TCH", "GFC", "GSS"),
             "lager": S("TCH", "IST", "SSS"), "export": S("TCH", "XGS", "SSS"), "import": S("TCH", "MGS", "SSS"), "bip": S("PCT_VCH", "GPM", "SSS")}
    beitr = {k: [p for p in v if p[0] >= "2010-01-01"] for k, v in beitr.items()}
    if not anteil["konsum_h"] or not beitr["bip"]: raise ValueError("ANA_EXP leer")
    return {"anteil": anteil, "beitrag": beitr, "invest_priv_n": [p for p in S("PCT_VCH", "GFC", "PSS") if p[0] >= "2010-01-01"],
            "invest_oeff_n": [p for p in S("PCT_VCH", "GFC", "GSS") if p[0] >= "2010-01-01"]}


def wi_branchen():
    seite = get("https://www.abs.gov.au/statistics/economy/national-accounts/australian-system-national-accounts/latest-release")
    m = re.search(r'href="([^"]*5204005[^"]*\.xlsx)"', seite)
    if not m: raise ValueError("ASNA Tabelle 5204005 nicht gefunden")
    url = "https://www.abs.gov.au" + m.group(1)
    z = xlsx_blatt(get_bytes(url), "Data1")
    kopf = z[0]
    k = next(i for i, r in enumerate(z) if r and r[0] == "Series ID")
    daten = [r for r in z[k + 1:] if r and isinstance(r[0], float)]
    def spalte(name, art):
        for i, t in enumerate(kopf):
            if t and t.startswith(name) and art in t: return i
        raise ValueError("Spalte fehlt: %s / %s" % (name, art))
    def fj(v):
        d = datetime.date(1899, 12, 30) + datetime.timedelta(days=int(v))
        return "%d-%02d" % (d.year - 1, (d.year) % 100)
    out = {"url": url, "liste": []}
    for code, de, en in WI_BRANCHEN:
        iw = spalte(en, "Percentage of GVA at basic prices, current prices")
        ic = spalte(en, "Current prices") if code != "W" else spalte("Ownership of dwellings", "Current prices")
        # Spalte 'Current prices ;' (nicht 'Percentage'): erste Spalte, deren Text mit 'Current prices' endet
        ic = next(i for i, t in enumerate(kopf) if t and t.startswith(en) and t.strip().endswith("Current prices ;") and "Percentage" not in t)
        ir = next((i for i, t in enumerate(kopf) if t and t.startswith(en) and t.strip().endswith("Chain volume measures - Percentage changes ;") and t.count(";") == 2), None)
        pts = [[fj(r[0]), round(r[iw], 2)] for r in daten if len(r) > iw and isinstance(r[iw], float)]
        wert = next((r[ic] for r in reversed(daten) if len(r) > ic and isinstance(r[ic], float)), None)
        rate = next((r[ir] for r in reversed(daten) if ir and len(r) > ir and isinstance(r[ir], float)), None)
        out["liste"].append({"k": code, "n": de, "anteil": pts, "wert": wert, "rate": rate})
    ib = next(i for i, t in enumerate(kopf) if t and t.startswith("Gross domestic product: Current prices"))
    out["bip_nominal"] = [[fj(r[0]), r[ib]] for r in daten if len(r) > ib and isinstance(r[ib], float)]
    out["jahr"] = out["liste"][0]["anteil"][-1][0]
    return out


WI_CAPEX = [("P01", "Bergbau"), ("P02", "Verarbeitendes Gewerbe"), ("P95", "Alle Branchen außer Bergbau"), ("TOT", "Alle Branchen")]
WI_MINING = [("06", "Kohle"), ("07", "Öl und Gas"), ("08", "Metallerze (u. a. Eisenerz)"), ("10", "Exploration und Bergbau-Dienste")]


def wi_invest():
    rows = abs_csv("ABS,CAPEX,1.0.0/all?startPeriod=2000-Q1&detail=dataonly")
    def S(ind, price="CVM", meas="M1", ts="20"): return wi_reihe(rows, MEASURE=meas, PRICE_ADJUSTMENT=price, ASSET="TOT", INDUSTRY=ind, TSEST=ts, STATE="AUS")
    out = {"real": {k: S(k) for k, _ in WI_CAPEX}, "laufend": {k: S(k, "CUR") for k, _ in WI_CAPEX}, "bergbau_teile": {k: S(k, "CUR", ts="10") for k, _ in WI_MINING}}
    if not out["real"]["TOT"]: raise ValueError("CAPEX leer")
    return out


def wi_unternehmen():
    rows = abs_csv("ABS,QBIS,1.0.0/all?startPeriod=2005-Q1&detail=dataonly")
    def S(meas, ind="TOT", price="CUR"): return wi_reihe(rows, MEASURE=meas, PRICE_ADJUSTMENT=price, INDUSTRY=ind, SCOPE="TOT", TSEST="20", REGION="AUS")
    out = {"gewinn": S("M7"), "gewinn_bergbau": S("M7", "B")}
    if not out["gewinn"]: raise ValueError("QBIS leer")
    return out


GFS_URL = "https://www.abs.gov.au/statistics/economy/government/government-finance-statistics-annual/latest-release"
GFS_TAB = (("bund", "55120DO002", "Commonwealth General Government"), ("staaten", "55120DO011", "State"), ("gemeinden", "55120DO019", "Local"))


def gfs_tabelle(daten, blatt):
    zl = xlsx_blatt(daten, blatt)
    kopf = next(z for z in zl if z and len(z) > 2 and isinstance(z[1], str) and re.fullmatch(r"\d{4}-\d{2}", z[1]))
    jahre = [j for j in kopf[1:] if isinstance(j, str) and re.fullmatch(r"\d{4}-\d{2}", j)]
    zeilen = {}
    for z in zl[zl.index(kopf) + 2:]:
        if z and isinstance(z[0], str) and len(z) > 1 and isinstance(z[1], float):
            zeilen.setdefault(z[0].strip(), [round(v, 0) for v in z[1:1 + len(jahre)] if isinstance(v, float)])
    return jahre, zeilen


def wi_staat(bip_nom):
    seite = get(GFS_URL)
    out = {}
    ZW = {"Total general public services": ("Total general public services",), "Defence": ("Defence",), "Public order and safety": ("Public order and safety", "Total public order and safety"),
          "Economic affairs": ("Economic affairs",), "Environmental protection": ("Environmental protection",), "Housing and community amenities": ("Housing and community amenities",),
          "Total health": ("Total health",), "Recreation, culture and religion": ("Recreation, culture and religion",), "Total education": ("Total education",),
          "Social protection": ("Social protection",), "Transport": ("Transport", "Total transport"), "Total Expenses": ("Total Expenses",)}
    for schluessel, tab, _ in GFS_TAB:
        m = re.search(r'href="([^"]*%s_[0-9]+\.xlsx)"' % tab, seite)
        if not m: raise ValueError("GFS-Tabelle %s nicht gefunden" % tab)
        daten = get_bytes("https://www.abs.gov.au" + m.group(1))
        j1, b1 = gfs_tabelle(daten, "Table_1"); j3, b3 = gfs_tabelle(daten, "Table_3"); j4, b4 = gfs_tabelle(daten, "Table_4")
        def R(zl, jahre, *namen):
            low = {k.lower(): v for k, v in zl.items()}
            for nm in namen:
                v = low.get(nm.lower())
                if v: return [[j, x] for j, x in zip(jahre, v)]
            return []
        low4 = {k.lower(): v for k, v in b4.items()}
        zweck = {}
        for k, alts in ZW.items():
            for nm in alts:
                if nm.lower() in low4 and low4[nm.lower()]: zweck[k] = low4[nm.lower()][-1]; break
        out[schluessel] = {"jahre": j1,
            "steuern": R(b1, j1, "Taxation revenue"), "einnahmen": R(b1, j1, "Total GFS revenue"), "ausgaben": R(b1, j1, "Total GFS expenses"),
            "saldo": R(b1, j1, "GFS Net operating balance"), "kredit": R(b1, j1, "GFS Net Lending(+)/Borrowing(-)"), "investition": R(b1, j1, "Gross fixed capital formation"),
            "zinsen": R(b1, j1, "Interest expenses n.e.c.", "Other interest expenses"), "schuldtitel": R(b3, j3, "Debt securities"),
            "verbindlichkeiten": R(b3, j3, "Total Liabilities"), "nettovermoegen": R(b3, j3, "Net financial worth"), "zweck": zweck}
        out[schluessel]["jahr"] = j1[-1]
    out["gfs_url"] = GFS_URL
    return out


def wi_budget():
    """Budget 2026-27, Statement 3 (Word-Datei): Saldo, Netto- und Bruttoschulden. Nur Saetze mit Zahlen, sonst leer."""
    import zipfile
    seite = get("https://budget.gov.au/content/bp1/index.htm")
    m = re.search(r'href="(/content/bp1/download/bp1_bs-3\.docx)"', seite)
    if not m: raise ValueError("Budget Statement 3 nicht gefunden")
    z = zipfile.ZipFile(io.BytesIO(get_bytes("https://budget.gov.au" + m.group(1))))
    x = z.read("word/document.xml").decode("utf-8")
    t = html.unescape(re.sub(r"<[^>]+>", "", x.replace("</w:p>", "\n"))).replace("\xa0", " ").replace("\u00ad", "").replace("\u2013", "-")
    t = t.replace("�", " ")
    out = {"quelle": "Budget 2026-27, Budget Paper No. 1, Statement 3", "url": "https://budget.gov.au/content/bp1/index.htm"}
    def f(pat, name):
        mm = re.search(pat, t)
        if mm: out[name] = mm.groups()
    f(r"Net debt is estimated to be ([\d.]+)\s*per\s*cent of GDP \(\$([\d.]+) billion\) at 30 June (\d{4})", "nettoschuld")
    f(r"underlying cash balance is estimated to be a (deficit|surplus) of \$([\d.]+) billion \(([\d.]+) per cent of GDP\) in (\d{4}-\d{2})", "saldo")
    f(r"gross debt to be ([\d.]+)\s*per\s*cent of GDP in (\d{4})", "bruttoschuld")
    return out


AEMO_REG = ["NSW1", "QLD1", "SA1", "TAS1", "VIC1"]


def wi_energie(alt=None):
    """AEMO Preis und Nachfrage: Monatswerte je Region (Mittelwert Preis, Mittelwert Nachfrage, Anteil Intervalle mit negativem Preis).
    Bereits abgeschlossene Monate werden aus dem letzten Stand uebernommen, nur neue und der laufende Monat werden geladen."""
    alt = (alt or {}).get("monate") or {}
    heute = datetime.date.today()
    monate = []
    j, m = heute.year, heute.month
    for _ in range(24):
        monate.append("%04d%02d" % (j, m)); m -= 1
        if m == 0: j, m = j - 1, 12
    monate.reverse()
    out = {}
    fehler = []
    for ym in monate:
        aktuell = ym == monate[-1] or ym == monate[-2]
        if ym in alt and not aktuell and len(alt[ym]) == len(AEMO_REG): out[ym] = alt[ym]; continue
        reg = {}
        for r in AEMO_REG:
            try:
                zl = list(csv.DictReader(io.StringIO(get("https://www.aemo.com.au/aemo/data/nem/priceanddemand/PRICE_AND_DEMAND_%s_%s.csv" % (ym, r), wiederholen=2))))
                pr = [float(x["RRP"]) for x in zl if x.get("RRP")]; nd = [float(x["TOTALDEMAND"]) for x in zl if x.get("TOTALDEMAND")]
                if pr: reg[r] = [round(sum(pr) / len(pr), 2), round(sum(nd) / len(nd), 0), round(sum(1 for p in pr if p < 0) / len(pr) * 100, 1), len(pr)]
            except Exception as e:
                fehler.append("%s %s" % (ym, r))
        if reg: out[ym] = reg
        elif ym in alt: out[ym] = alt[ym]
    if not out: raise ValueError("AEMO leer")
    return {"monate": out, "regionen": AEMO_REG, "luecken": fehler[:10], "url": "https://aemo.com.au/energy-systems/electricity/national-electricity-market-nem/data-nem/aggregated-data"}


def wirtschaft(alt=None):
    alt = alt or {}
    fehler = {}
    out = {}
    for k, f in (("bip", wi_bip), ("verw", wi_verwendung), ("branchen", wi_branchen), ("invest", wi_invest), ("unternehmen", wi_unternehmen), ("budget", wi_budget)):
        try: out[k] = f(); print("OK wirtschaft", k, flush=True)
        except Exception as e:
            fehler[k] = str(e)[:140]; print("FEHLER wirtschaft", k, e, flush=True)
            if alt.get(k): out[k] = alt[k]
    try:
        bn = (out.get("branchen") or {}).get("bip_nominal")
        out["staat"] = wi_staat(bn); print("OK wirtschaft staat", flush=True)
    except Exception as e:
        fehler["staat"] = str(e)[:140]; print("FEHLER wirtschaft staat", e, flush=True)
        if alt.get("staat"): out["staat"] = alt["staat"]
    try: out["energie"] = wi_energie(alt.get("energie")); print("OK wirtschaft energie", flush=True)
    except Exception as e:
        fehler["energie"] = str(e)[:140]; print("FEHLER wirtschaft energie", e, flush=True)
        if alt.get("energie"): out["energie"] = alt["energie"]
    out["stand"] = (out.get("bip") or {}).get("q", [[None]])[-1][0]
    out["_fehler"] = fehler
    return out


# ---------------------------------------------------------------------------
# Politik (Oberthema 1): Aemter aus Wikidata, Sitzverteilung aus Wikipedia (Mitgliederlisten des 48. Parlaments).
# aph.gov.au (Parlament) sperrt Abrufe vom PC; der Server-Test steht im Schluessel "aph" (Statuscodes), damit man sieht, ob eine Primaerquelle moeglich ist.
# Alles ist Sekundaerquelle (Wikipedia/Wikidata) und wird als solche angezeigt. Faellt ein Teil aus, bleibt der letzte gute Stand.
# ---------------------------------------------------------------------------
WP_UA = {"User-Agent": "JPM-Prozess Laenderanalyse (Datenabruf, automatisch)"}
WD_AEMTER = {"pm": ("Prime Minister", "Q319145"), "treasurer": ("Treasurer", "Q2390270"),
             "opposition": ("Leader of the Opposition", "Q2460433"), "gg": ("Governor-General", "Q610669")}
HAUS_ABK = {"ALP": "Labor", "LIB": "Liberal", "LNP": "Liberal National Party (QLD)", "NAT": "National", "GRN": "Greens", "CA": "Centre Alliance",
            "KAP": "Katter's Australian Party", "IND": "Unabhängige", "CSA": "Community Strong", "ONP": "One Nation"}
SENAT_ABK = {"GRN": "Greens", "ALP": "Labor", "IND": "Unabhängige", "JLN": "Jacqui Lambie Network", "LPA": "Liberal", "NPA": "National",
             "ON": "One Nation", "UAP": "United Australia Party", "PFP": "Gerard Rennick People First", "AV": "Australia's Voice"}


def wp_get(url, wiederholen=4):
    letzte = None
    for i in range(wiederholen):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=WP_UA), timeout=60).read().decode("utf-8", "replace")
        except Exception as e:
            letzte = e; time.sleep(5 + i * 8)
    raise letzte


def wp_wikitext(titel):
    import urllib.parse
    return json.loads(wp_get("https://en.wikipedia.org/w/api.php?action=parse&prop=wikitext&format=json&page=" + urllib.parse.quote(titel)))["parse"]["wikitext"]["*"]


def wt_sauber(t):
    t = re.sub(r"(?s)<ref[^>]*/>|<ref.*?</ref>", "", t)
    for _ in range(6):
        n = re.sub(r"\{\{[^{}]*\}\}", "", t)
        if n == t: break
        t = n
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)
    return re.sub(r"\s+", " ", t.replace("&nbsp;", " ")).strip(" '|!")


def wt_tabelle(txt):
    """liest eine Wikitext-Tabelle mit rowspan/colspan in eine Liste von Zeilen (Zellen als Text)"""
    i = txt.index("{|"); j = txt.index("\n|}", i)
    zeilen = re.split(r"\n\|-[^\n]*", txt[i:j])
    out = []; pend = {}
    for z in zeilen:
        zellen = []
        for ln in z.split("\n"):
            if ln[:1] in ("|", "!") and not ln.startswith(("{|", "|+", "|}")):
                zellen.extend(re.split(r"(?<!\|)\|\||!!", ln[1:]))
        if not zellen: continue
        row = []; col = 0

        def fuelle(col):
            while col in pend and pend[col][0] > 0:
                row.append(pend[col][1]); pend[col][0] -= 1; col += 1
            return col
        for c in zellen:
            col = fuelle(col)
            m = re.match(r"\s*((?:[a-zA-Z-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s|]+)\s*)+)\|(?!\|)(.*)", c, re.S)
            attr, wert = (m.group(1), m.group(2)) if m else ("", c)
            rs = int((re.search(r"rowspan\s*=\s*\"?(\d+)", attr) or [0, 1])[1]); cs = int((re.search(r"colspan\s*=\s*\"?(\d+)", attr) or [0, 1])[1])
            v = wt_sauber(wert)
            for k in range(cs):
                row.append(v)
                if rs > 1: pend[col] = [rs - 1, v]
                col += 1
        fuelle(col)
        out.append(row)
    return out


def wd_amt(q):
    import urllib.parse
    sp = ("SELECT ?pLabel ?start ?end WHERE { ?p p:P39 ?st . ?st ps:P39 wd:%s . OPTIONAL{?st pq:P580 ?start} OPTIONAL{?st pq:P582 ?end} "
          "SERVICE wikibase:label { bd:serviceParam wikibase:language 'en'. } } ORDER BY DESC(?start) LIMIT 3" % q)
    b = json.loads(wp_get("https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(sp)))["results"]["bindings"]
    offen = [x for x in b if not x.get("end")]
    x = (offen or b)[0]
    return {"name": x["pLabel"]["value"], "seit": (x.get("start") or {}).get("value", "")[:10], "aktuell": bool(offen)}


def politik_aemter():
    out = {}
    for k, (titel, q) in WD_AEMTER.items():
        out[k] = wd_amt(q); out[k]["amt"] = titel
        time.sleep(1.5)
    return out


def politik_haus():
    x = wp_wikitext("Members of the Australian House of Representatives, 2025–2028")
    i = x.index("==Current party standings==")
    teil = x[i:i + 4000]
    m = re.search(r"\{\{As of\|(\d{4})\|(\d{1,2})\|(\d{1,2})", teil)
    stand = "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3))) if m else None
    zahlen = re.findall(r"^\| style=\"background:.*\|'''(\d+)'''\s*$", teil, re.M)
    abk = re.findall(r"^\| style=\"color:.*\|\s*'''([A-Z]{2,4})'''\s*$", teil, re.M)
    if not zahlen or len(zahlen) != len(abk): raise ValueError("Haus: Tabelle nicht lesbar (%d Zahlen, %d Kuerzel)" % (len(zahlen), len(abk)))
    partei = [[HAUS_ABK.get(a, a), int(z)] for a, z in zip(abk, zahlen)]
    if sum(p[1] for p in partei) != 150: raise ValueError("Haus: Summe %d statt 150" % sum(p[1] for p in partei))
    return {"stand": stand, "partei": sorted(partei, key=lambda p: -p[1])}


def politik_senat():
    x = wp_wikitext("Members of the Australian Senate, 2025–2028")
    i = x.index("===Party composition===")
    t = wt_tabelle(x[i:])
    kopf = next(r for r in t if "GRN" in r or "ALP" in r)
    zeilen = [r for r in t if len(r) == len(kopf) and r[-2:] != ["Total", "Vacant"] and re.fullmatch(r"\d+", r[-2] or "")]
    letzte = [r for r in zeilen if r[-2] == "76"][-1]
    partei = []
    for n, a in enumerate(kopf):
        if a in SENAT_ABK and re.fullmatch(r"\d+", letzte[n] or "") and int(letzte[n]) > 0: partei.append([SENAT_ABK[a], int(letzte[n])])
    if sum(p[1] for p in partei) != 76: raise ValueError("Senat: Summe %d statt 76" % sum(p[1] for p in partei))
    ds = re.findall(r"\{\{small\|(\d{1,2}) ([A-Za-z]+) (\d{4})\}\}", x[i:])
    stand = None
    if ds:
        d, mo, y = ds[-1]; stand = "%s-%02d-%02d" % (y, MONEN.get(mo.lower(), 0), int(d))
    return {"stand": stand, "partei": sorted(partei, key=lambda p: -p[1])}


def politik_aph():
    """Server-Test: ist die Parlamentsseite erreichbar? (Primaerquelle moeglich?)"""
    erg = {}
    for u in ("https://www.aph.gov.au/", "https://www.aph.gov.au/Senators_and_Members/Parliamentarian_Search_Results?mem=1&par=-1&gen=0&ps=0",
              "https://parlinfo.aph.gov.au/", "https://www.aph.gov.au/Senators_and_Members/Senators"):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30)
            erg[u] = r.status
        except urllib.error.HTTPError as e: erg[u] = e.code
        except Exception as e: erg[u] = str(e)[:60]
    return erg


def politik(alt=None):
    alt = alt or {}
    fehler = {}; out = {}
    for k, f in (("aemter", politik_aemter), ("haus", politik_haus), ("senat", politik_senat), ("aph", politik_aph)):
        try: out[k] = f(); print("OK politik", k, flush=True)
        except Exception as e:
            fehler[k] = str(e)[:140]; print("FEHLER politik", k, e, flush=True)
            if alt.get(k): out[k] = alt[k]
    out["quelle"] = "Wikidata (Aemter), Wikipedia (Sitzverteilung, Mitgliederlisten 48. Parlament)"
    out["_abruf"] = datetime.date.today().isoformat()
    out["_fehler"] = fehler
    return out


# ---------------- Oberthema 8: Verbraucher ----------------
VB_STAATEN = [("1", "NSW", "New South Wales"), ("2", "VIC", "Victoria"), ("3", "QLD", "Queensland"), ("4", "SA", "South Australia"),
              ("5", "WA", "Western Australia"), ("6", "TAS", "Tasmanien"), ("7", "NT", "Nordterritorium"), ("8", "ACT", "Hauptstadtterritorium")]
VB_KAT = [("10", "Nahrungsmittel"), ("15", "Alkohol und Tabak"), ("20", "Kleidung und Schuhe"), ("30", "Möbel und Haushaltsgeräte"), ("35", "Gesundheit"),
          ("40", "Verkehr"), ("50", "Freizeit und Kultur"), ("60", "Hotels, Cafés, Restaurants"), ("65", "Sonstige Waren und Dienste")]
VB_WEALTH = "https://www.abs.gov.au/statistics/economy/national-accounts/australian-national-accounts-finance-and-wealth/latest-release"


def q_iso(p):
    m = re.fullmatch(r"(\d{4})-Q([1-4])", p)
    return "%s-%02d-01" % (m.group(1), (int(m.group(2)) - 1) * 3 + 1) if m else None


def vb_nach(rows, spalte, quartal=False, faktor=1.0, runden=2):
    out = {}
    for x in rows:
        v = x.get("OBS_VALUE")
        if v in (None, ""): continue
        p = x["TIME_PERIOD"]
        d = q_iso(p) if quartal else (p + "-01" if re.fullmatch(r"\d{4}-\d{2}", p) else None)
        if d is None: continue
        out.setdefault(x[spalte], []).append([d, round(float(v) * faktor, runden)])
    for k in out: out[k].sort()
    return out


def vb_stimmung():
    t = get("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,4.1/AUS.M.CCICP.......?startPeriod=1990-01&format=csvfilewithlabels")
    r = [[x["TIME_PERIOD"] + "-01", round(float(x["OBS_VALUE"]), 2)] for x in csv.DictReader(io.StringIO(t)) if x.get("OBS_VALUE")]
    r.sort()
    if len(r) < 24: raise ValueError("OECD CCI leer")
    return {"oecd": r, "quelle": "OECD, Composite Leading Indicators, Composite consumer confidence (CCICP), Australien, Index (Mittel 100)",
            "url": "https://www.oecd.org/en/data/indicators/consumer-confidence-index-cci.html"}


def vb_konsum():
    kats = "TOT+" + "+".join(k for k, _ in VB_KAT)
    sa = vb_nach(abs_csv("ABS,HSI_M,1.6.0/7.%s.CUR.20.AUS.M?startPeriod=2019-01" % kats), "CATEGORY", faktor=1e-3, runden=3)
    o = vb_nach(abs_csv("ABS,HSI_M,1.6.0/7.%s.CUR.10.AUS.M?startPeriod=2024-01" % kats), "CATEGORY", faktor=1e-3, runden=3)
    j = vb_nach(abs_csv("ABS,HSI_M,1.6.0/9.TOT.CUR.10.AUS.M?startPeriod=2019-01"), "CATEGORY", runden=1)
    jk = vb_nach(abs_csv("ABS,HSI_M,1.6.0/9.%s.CUR.10.AUS.M?startPeriod=2025-01" % "+".join(k for k, _ in VB_KAT)), "CATEGORY", runden=1)
    m = vb_nach(abs_csv("ABS,HSI_M,1.6.0/8.TOT.CUR.20.AUS.M?startPeriod=2019-01"), "CATEGORY", runden=1)
    if "TOT" not in sa or "TOT" not in o: raise ValueError("HSI ohne Gesamtwert")
    bis = o["TOT"][-1][0]
    def summe(c, n, ab=0):
        r = o.get(c, [])
        r = r[:len(r) - ab] if ab else r
        return round(sum(v for _, v in r[-n:]), 2) if len(r) >= n else None
    kuchen = {"bis": bis[:7], "stuecke": []}
    for c, n in VB_KAT:
        kuchen["stuecke"].append({"k": c, "n": n, "w": summe(c, 12), "vor": summe(c, 12, 12), "ja": (jk.get(c) or [[None, None]])[-1][1], "reihe": sa.get(c, [])})
    st = vb_nach(abs_csv("ABS,HSI_M,1.6.0/7.TOT.CUR.20.1+2+3+4+5+6+7+8.M?startPeriod=2019-01"), "STATE", faktor=1e-3, runden=3)
    so = vb_nach(abs_csv("ABS,HSI_M,1.6.0/7.TOT.CUR.10.1+2+3+4+5+6+7+8.M?startPeriod=2024-01"), "STATE", faktor=1e-3, runden=3)
    sj = vb_nach(abs_csv("ABS,HSI_M,1.6.0/9.TOT.CUR.10.1+2+3+4+5+6+7+8.M?startPeriod=2024-01"), "STATE", runden=1)
    staaten = {}
    for c, kz, nm in VB_STAATEN:
        if c in st: staaten[kz] = {"n": nm, "reihe": st[c], "jahr": summe_liste(so.get(c), 12), "j": (sj.get(c) or [[None, None]])[-1][1]}
    gj = o["TOT"]
    return {"gesamt": sa["TOT"], "gesamt_monat_pct": m.get("TOT", []), "gesamt_jahr_pct": j.get("TOT", []), "kuchen": kuchen, "staaten": staaten,
            "summe12": summe("TOT", 12), "summe12_vor": summe("TOT", 12, 12), "stand": bis[:7],
            "quelle": "ABS, Monthly Household Spending Indicator (Data API HSI_M, laufende Preise)", "url": "https://www.abs.gov.au/statistics/economy/finance/monthly-household-spending-indicator/latest-release"}


def summe_liste(r, n):
    return round(sum(v for _, v in r[-n:]), 2) if r and len(r) >= n else None


def vb_einkommen():
    w = vb_nach(abs_csv("ABS,WPI,1.2.0/3.THRPEB.7.TOT.10.AUS.Q?startPeriod=1998-Q1"), "INDEX", quartal=True, runden=1)
    wq = vb_nach(abs_csv("ABS,WPI,1.2.0/2.THRPEB.7.TOT.10.AUS.Q?startPeriod=1998-Q1"), "INDEX", quartal=True, runden=1)
    awe = []
    for x in abs_csv("ABS,AWE,1.0.0/3.1.3.7.TOT.10.AUS.S?startPeriod=1990-S1"):
        m = re.fullmatch(r"(\d{4})-S([12])", x["TIME_PERIOD"])
        if m and x.get("OBS_VALUE"): awe.append(["%s-%s-01" % (m.group(1), "05" if m.group(2) == "1" else "11"), round(float(x["OBS_VALUE"]), 1)])
    awe.sort()
    nn = vb_nach(abs_csv("ABS,ANA_AGG,1.0.0/M1.NNDI_PCA.20.AUS.Q?startPeriod=1990-Q1"), "DATA_ITEM", quartal=True, runden=0)
    out = {"wpi_j": w.get("THRPEB", []), "wpi_q": wq.get("THRPEB", []), "awe": awe, "nndi_kopf": nn.get("NNDI_PCA", [])}
    if len(out["wpi_j"]) < 8 or len(awe) < 8: raise ValueError("Lohnreihen zu kurz")
    return out


def vb_vermoegen():
    s = get(VB_WEALTH)
    links = {}
    for tab in ("5232035", "5232036"):
        m = re.search(r'href="([^"]*%s\.xlsx)"' % tab, s)
        if not m: raise ValueError("Link %s nicht gefunden" % tab)
        links[tab] = "https://www.abs.gov.au" + m.group(1)
    def tabelle(tab, spalten):
        rows = xlsx_blatt(get_bytes(links[tab]), "Data1")
        kopf = rows[0]
        idx = {}
        for k, name in spalten.items():
            idx[k] = next(i for i, c in enumerate(kopf) if c and str(c).strip() == name)
        out = {k: [] for k in spalten}
        for r in rows:
            if r and isinstance(r[0], float) and r[0] > 20000:
                d = xl_datum(r[0])
                for k, i in idx.items():
                    if i < len(r) and isinstance(r[i], float): out[k].append([d, round(r[i], 1)])
        return out
    b = tabelle("5232035", {"total": "Total Assets ;", "wohn": "Residential land and dwellings ;", "fin": "Financial assets ;", "super": "Financial assets - Insurance technical reserves - Superannuation ;",
                            "schulden": "Liabilities (including share capital) ;", "netto": "NET WORTH ;"})
    a = tabelle("5232036", {"einkommen": "Gross disposable income ;", "konsum": "Final consumption expenditure ;"})
    if len(b["netto"]) < 20: raise ValueError("Haushaltsbilanz zu kurz")
    # Nettovermoegen im Verhaeltnis zum verfuegbaren Einkommen (letzte 4 Quartale)
    ei = dict((d, v) for d, v in a["einkommen"])
    ds = sorted(ei)
    verh = []
    for i in range(3, len(ds)):
        j4 = sum(ei[d] for d in ds[i - 3:i + 1])
        nw = next((v for d, v in b["netto"] if d == ds[i]), None)
        if nw and j4: verh.append([ds[i], round(nw / j4, 2)])
    out = dict(b); out.update(a); out["verhaeltnis"] = verh
    out["quelle"] = "ABS, Australian National Accounts: Finance and Wealth (Tabelle 35 Household Balance Sheet, Tabelle 36 Analytical Measures of Household Income, Consumption, Saving and Wealth), Mrd. AUD, laufende Preise"
    out["url"] = VB_WEALTH
    return out


def vb_bevoelkerung():
    reg = "AUS+" + "+".join(c for c, _, _ in VB_STAATEN)
    rows = abs_csv("ABS,ERP_COMP_Q,1.0.0/10+1+2+9+6.%s.Q?startPeriod=2000-Q1" % reg)
    komp = {}
    for x in rows:
        if not x.get("OBS_VALUE"): continue
        d = q_iso(x["TIME_PERIOD"])
        komp.setdefault(x["REGION"], {}).setdefault(x["MEASURE"], []).append([d, round(float(x["OBS_VALUE"]) * 10 ** int(x.get("UNIT_MULT") or 0), 0)])
    for r_ in komp.values():
        for m in r_: r_[m].sort()
    wj = vb_nach(abs_csv("ABS,ERP_Q,1.0.0/3.3.TOT.%s.Q?startPeriod=2000-Q1" % reg), "REGION", quartal=True)
    nom = {}
    for x in abs_csv("ABS,NOM_FY,1.0.0/3.TOT.3.%s.A?startPeriod=2004" % reg):
        if x.get("OBS_VALUE"): nom.setdefault(x["REGION"], []).append([x["TIME_PERIOD"], round(float(x["OBS_VALUE"]), 0)])
    for r_ in nom.values(): r_.sort()
    if "AUS" not in komp or "10" not in komp["AUS"]: raise ValueError("Bevoelkerung leer")
    def reihe_(r, m): return [[d, v] for d, v in komp[r].get(m, [])]
    def aend(erp): return [[erp[i][0], round(erp[i][1] - erp[i - 1][1], 0)] for i in range(1, len(erp))]  # Aenderung zum Vorquartal (Messgroesse 13 der ABS hat keine Einheit)
    out = {"aus": {"erp": reihe_("AUS", "10"), "geburten": reihe_("AUS", "1"), "todesfaelle": reihe_("AUS", "2"), "nom": reihe_("AUS", "9"), "aenderung": aend(reihe_("AUS", "10")),
                   "jahr_pct": wj.get("AUS", []), "nom_fy": nom.get("AUS", [])}, "staaten": {}}
    for c, kz, nm in VB_STAATEN:
        if c in komp:
            out["staaten"][kz] = {"n": nm, "erp": reihe_(c, "10"), "geburten": reihe_(c, "1"), "todesfaelle": reihe_(c, "2"), "nom": reihe_(c, "9"), "intern": reihe_(c, "6"),
                                  "jahr_pct": wj.get(c, []), "nom_fy": nom.get(c, [])}
    out["quelle"] = "ABS, National, state and territory population (ERP_COMP_Q, ERP_Q), Net overseas migration (NOM_FY)"
    out["url"] = "https://www.abs.gov.au/statistics/people/population/national-state-and-territory-population/latest-release"
    return out


def verbraucher(alt=None):
    alt = alt or {}
    fehler, out = {}, {}
    for k, f in (("stimmung", vb_stimmung), ("konsum", vb_konsum), ("einkommen", vb_einkommen), ("vermoegen", vb_vermoegen), ("bevoelkerung", vb_bevoelkerung)):
        try: out[k] = f(); print("OK verbraucher", k, flush=True)
        except Exception as e:
            fehler[k] = str(e)[:140]; print("FEHLER verbraucher", k, e, flush=True)
            if alt.get(k) is not None: out[k] = alt[k]
    out["_abruf"] = datetime.date.today().isoformat()
    out["_fehler"] = fehler
    return out


# ---------------- Oberthema 9: Umwelt und Klima ----------------
OWID_ENERGIE = "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"
OWID_CO2 = "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv"
BOM = "https://www.bom.gov.au/web01/ncc/www/cli_chg/timeseries/%s/allmonths/aus/latest.txt"


def owid_zeilen(url):
    t = get(url)
    return [x for x in csv.DictReader(io.StringIO(t)) if x["country"] == "Australia"]


def owid_reihe(rows, spalte, ab=1985, faktor=1.0, runden=2):
    out = []
    for x in rows:
        v = x.get(spalte)
        if v not in (None, "") and int(x["year"]) >= ab: out.append([int(x["year"]), round(float(v) * faktor, runden)])
    out.sort()
    return out


def um_strom(en):
    spalten = [("Kohle", "coal_share_elec"), ("Öl", "oil_share_elec"), ("Gas", "gas_share_elec"), ("Wasserkraft", "hydro_share_elec"), ("Wind", "wind_share_elec"),
               ("Solar", "solar_share_elec"), ("Biomasse", "biofuel_share_elec")]
    reihen = [{"n": n, "r": owid_reihe(en, c)} for n, c in spalten]
    reihen = [r for r in reihen if len(r["r"]) > 5]
    if len(reihen) < 5: raise ValueError("Strommix zu kurz")
    gen = owid_reihe(en, "electricity_generation", 1985, 1.0, 1)
    return {"reihen": reihen, "erzeugung": gen, "quelle": "Our World in Data auf Basis von Ember und Energy Institute (Statistical Review of World Energy), Anteile an der Stromerzeugung",
            "link": "https://ourworldindata.org/electricity-mix"}


def um_bilanz(en):
    def jahrwert(sp, y):
        for x in en:
            if int(x["year"]) == y and x.get(sp) not in (None, ""): return float(x[sp])
        return None
    ys = sorted(int(x["year"]) for x in en if x.get("primary_energy_consumption") not in (None, "") and x.get("coal_production") not in (None, ""))
    if not ys: raise ValueError("Energiebilanz leer")
    y = ys[-1]
    def teil(n, prod, cons):
        p, c = prod or 0.0, cons or 0.0
        return {"n": n, "prod": round(p, 1), "imp": round(max(0.0, c - p), 1), "exp": round(max(0.0, p - c), 1), "einh": "TWh"}
    ern_p = jahrwert("renewables_consumption", y) or 0.0
    br = [teil("Kohle", jahrwert("coal_production", y), jahrwert("coal_consumption", y)), teil("Erdgas", jahrwert("gas_production", y), jahrwert("gas_consumption", y)),
          teil("Erdöl", jahrwert("oil_production", y), jahrwert("oil_consumption", y)), teil("Erneuerbare (Strom aus Wasser, Wind, Sonne, Biomasse)", ern_p, ern_p)]
    prod = sum(x["prod"] for x in br)
    verbr = jahrwert("primary_energy_consumption", y)
    imp = sum(x["imp"] for x in br); exp = sum(x["exp"] for x in br)
    reihe = []
    for x in ys:
        if x < 1990: continue
        pr = sum((jahrwert(c, x) or 0.0) for c in ("coal_production", "gas_production", "oil_production", "renewables_consumption"))
        vb = jahrwert("primary_energy_consumption", x)
        if vb: reihe.append([x, round((vb - pr) / vb * 100, 1)])
    return {"jahr": y, "einheit": "TWh", "gesamt": {"prod": round(prod, 1), "imp": round(imp, 1), "exp": round(exp, 1), "netto": round(imp - exp, 1), "verbrauch": round(verbr, 1),
                                                    "abh": round((verbr - prod) / verbr * 100, 1)},
            "brennstoffe": br, "abh_reihe": reihe, "quelle": "Our World in Data auf Basis des Energy Institute (Statistical Review of World Energy), Produktion und Verbrauch je Energieträger",
            "link": "https://ourworldindata.org/energy"}


def um_co2(co):
    spalten = [("Gesamt", "co2"), ("Kohle", "coal_co2"), ("Öl", "oil_co2"), ("Gas", "gas_co2"), ("Zement", "cement_co2"), ("Abfackeln (Flaring)", "flaring_co2"), ("Sonstige Industrie", "other_industry_co2"),
               ("Mit Landnutzung", "co2_including_luc"), ("Je Einwohner (t)", "co2_per_capita")]
    reihen = {n: owid_reihe(co, c, 1990, 1.0, 2) for n, c in spalten}
    if len(reihen["Gesamt"]) < 10: raise ValueError("CO2 leer")
    return {"reihen": reihen, "quelle": "Global Carbon Project (Fossile CO2-Emissionen) über Our World in Data", "link": "https://ourworldindata.org/co2/country/australia"}


def um_bom(name):
    out = []
    for z in get(BOM % name).splitlines():
        m = re.match(r"\s*(\d{6})\d{6}\s+(-?\d+(?:\.\d+)?)", z)
        if m:
            j, mo = int(m.group(1)[:4]), int(m.group(1)[4:])
            if j >= 1980: out.append(["%04d-%02d-01" % (j, mo), float(m.group(2))])
    if len(out) < 120: raise ValueError("BoM %s zu kurz" % name)
    return out


def umwelt(alt=None):
    alt = alt or {}
    fehler, out = {}, {}
    try:
        en = owid_zeilen(OWID_ENERGIE)
        for k, f in (("strom", um_strom), ("bilanz", um_bilanz)):
            try: out[k] = f(en); print("OK umwelt", k, flush=True)
            except Exception as e:
                fehler[k] = str(e)[:140]; print("FEHLER umwelt", k, e, flush=True)
                if alt.get(k) is not None: out[k] = alt[k]
    except Exception as e:
        fehler["energie"] = str(e)[:140]; print("FEHLER umwelt energie", e, flush=True)
        for k in ("strom", "bilanz"):
            if alt.get(k) is not None: out[k] = alt[k]
    for k, f in (("co2", lambda: um_co2(owid_zeilen(OWID_CO2))), ("temp", lambda: um_bom("tmean")), ("regen", lambda: um_bom("rain"))):
        try: out[k] = f(); print("OK umwelt", k, flush=True)
        except Exception as e:
            fehler[k] = str(e)[:140]; print("FEHLER umwelt", k, e, flush=True)
            if alt.get(k) is not None: out[k] = alt[k]
    if out.get("temp"): out["stand"] = out["temp"][-1][0]
    out["_abruf"] = datetime.date.today().isoformat()
    out["_fehler"] = fehler
    return out


def holen(alt=None):
    fehler = {}
    zb = zentralbank(fehler)
    infl = None
    try: infl = inflation()
    except Exception as e: fehler["inflation"] = str(e)[:140]; print("FEHLER inflation", e, flush=True)
    ha = None
    try: ha = handel((alt or {}).get("handel"))
    except Exception as e: fehler["handel"] = str(e)[:140]; print("FEHLER handel", e, flush=True)
    am = None
    try: am = arbeitsmarkt((alt or {}).get("arbeitsmarkt"))
    except Exception as e: fehler["arbeitsmarkt"] = str(e)[:140]; print("FEHLER arbeitsmarkt", e, flush=True)
    fi = None
    try: fi = finanz((alt or {}).get("finanz"))
    except Exception as e: fehler["finanz"] = str(e)[:140]; print("FEHLER finanz", e, flush=True)
    if fi is None and alt: fi = alt.get("finanz")
    im = None
    try: im = immobilien((alt or {}).get("immobilien"))
    except Exception as e: fehler["immobilien"] = str(e)[:140]; print("FEHLER immobilien", e, flush=True)
    if im is None and alt: im = alt.get("immobilien")
    wi = None
    try: wi = wirtschaft((alt or {}).get("wirtschaft"))
    except Exception as e: fehler["wirtschaft"] = str(e)[:140]; print("FEHLER wirtschaft", e, flush=True)
    if wi is None and alt: wi = alt.get("wirtschaft")
    vb = None
    try: vb = verbraucher((alt or {}).get("verbraucher"))
    except Exception as e: fehler["verbraucher"] = str(e)[:140]; print("FEHLER verbraucher", e, flush=True)
    if vb is None and alt: vb = alt.get("verbraucher")
    um = None
    try: um = umwelt((alt or {}).get("umwelt"))
    except Exception as e: fehler["umwelt"] = str(e)[:140]; print("FEHLER umwelt", e, flush=True)
    if um is None and alt: um = alt.get("umwelt")
    po = None
    try: po = politik((alt or {}).get("politik"))
    except Exception as e: fehler["politik"] = str(e)[:140]; print("FEHLER politik", e, flush=True)
    if po is None and alt: po = alt.get("politik")
    if alt:
        for k, v in (alt.get("zb") or {}).items():
            if zb.get(k) in (None, [], {}): zb[k] = v
    if infl is None and alt: infl = alt.get("inflation")
    if am is None and alt: am = alt.get("arbeitsmarkt")
    if ha is None and alt: ha = alt.get("handel")
    daten = {"zb": zb, "inflation": infl, "arbeitsmarkt": am, "handel": ha, "finanz": fi, "immobilien": im, "wirtschaft": wi, "verbraucher": vb, "umwelt": um, "politik": po, "_abruf": datetime.date.today().isoformat(),
             "_stand": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "_fehler": fehler}
    return daten


def alt_laden():
    try:
        t = open(DATEI, encoding="utf-8").read()
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except Exception:
        return None


if __name__ == "__main__":
    os.makedirs(ZIEL, exist_ok=True)
    d = holen(alt_laden())
    open(DATEI, "w", encoding="utf-8").write("window.AUS_DATEN=" + json.dumps(d, separators=(",", ":"), ensure_ascii=False) + ";\n")
    print("aus.js geschrieben:", DATEI, "Fehler:", d["_fehler"] or "keine")
    if not d["zb"].get("beschluesse"): sys.exit(1)
