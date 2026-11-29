# -*- coding: utf-8 -*-
"""
Laender_Abrufen_AUS.py - Datenabruf fuer die Laenderanalyse Australien (Stand 2026-11-27, Oberthema 3 Zentralbank)

Holt (alles ohne Zugangsschluessel):
  - RBA-Statistiktabellen (CSV): A1 Bilanz, A2 Zinsbeschluesse, F1 Cash Rate taeglich, F2 Renditen,
    F5 Kreditzinsen, F11.1 Wechselkurse, D1 Kreditwachstum
  - RBA-Webseiten: Cash-Rate-Seite (Beschluesse mit Statement/Minutes-Links), Kalender (Sitzungstermine),
    Statement on Monetary Policy (Kurzfassung), Beschluss-Statement (Abstimmung, falls dort angegeben)
  - ABS Data API: Inflation (CPI, Jahresrate, monatlich), Arbeitslosenquote (Labour Force, monatlich)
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
    if alt:
        for k, v in (alt.get("zb") or {}).items():
            if zb.get(k) in (None, [], {}): zb[k] = v
    if infl is None and alt: infl = alt.get("inflation")
    daten = {"zb": zb, "inflation": infl, "_abruf": datetime.date.today().isoformat(),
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
