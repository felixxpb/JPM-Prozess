# -*- coding: utf-8 -*-
"""
Laender_Abrufen_AUS.py - Datenabruf fuer die Laenderanalyse Australien (Stand 2026-11-27, Oberthema 3 Zentralbank, 6 Inflation, 7 Arbeitsmarkt)

Holt (alles ohne Zugangsschluessel):
  - RBA-Statistiktabellen (CSV): A1 Bilanz, A2 Zinsbeschluesse, F1 Cash Rate taeglich, F2 Renditen,
    F5 Kreditzinsen, F11.1 Wechselkurse, D1 Kreditwachstum
  - RBA-Webseiten: Cash-Rate-Seite (Beschluesse mit Statement/Minutes-Links), Kalender (Sitzungstermine),
    Statement on Monetary Policy (Kurzfassung), Beschluss-Statement (Abstimmung, falls dort angegeben)
  - ABS Data API: Inflation (CPI, Jahresrate, monatlich), Arbeitslosenquote (Labour Force, monatlich)
  - ABS Arbeitsmarkt (Oberthema 7): Labour Force, Job Vacancies, WPI, Migration, Produktivitaet (Data API) und
    die Excel-Tabellen IAO1/IAO2 (Branche nach Geschlecht und Alter; nur neu geladen, wenn eine neue Ausgabe erscheint)
  - BIS: Verschuldung der privaten Haushalte
WICHTIG: Die RBA-Webseite sperrt Skripte vom PC aus (403), laesst aber den GitHub-Server durch.
Dieses Skript ist daher nur auf dem Server voll testbar. Jeder Teil ist einzeln abgesichert: faellt eine
Quelle aus, bleibt der letzte gute Stand stehen. Die Struktur der RBA-Dateien wird ins Protokoll geschrieben.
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


def holen(alt=None):
    fehler = {}
    zb = zentralbank(fehler)
    infl = None
    try: infl = inflation()
    except Exception as e: fehler["inflation"] = str(e)[:140]; print("FEHLER inflation", e, flush=True)
    am = None
    try: am = arbeitsmarkt((alt or {}).get("arbeitsmarkt"))
    except Exception as e: fehler["arbeitsmarkt"] = str(e)[:140]; print("FEHLER arbeitsmarkt", e, flush=True)
    if alt:
        for k, v in (alt.get("zb") or {}).items():
            if zb.get(k) in (None, [], {}): zb[k] = v
    if infl is None and alt: infl = alt.get("inflation")
    if am is None and alt: am = alt.get("arbeitsmarkt")
    daten = {"zb": zb, "inflation": infl, "arbeitsmarkt": am, "_abruf": datetime.date.today().isoformat(),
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
