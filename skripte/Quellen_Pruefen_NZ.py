# -*- coding: utf-8 -*-
"""Prueft vom GitHub-Server aus, welche Neuseeland-Quellen erreichbar sind. Aendert keine Seiten, schreibt nur ins Log."""
import urllib.request, urllib.error, json, time

UA = {"User-Agent": "Mozilla/5.0"}
GET = [
 ("RBNZ Startseite", "https://www.rbnz.govt.nz/"),
 ("RBNZ OCR", "https://www.rbnz.govt.nz/monetary-policy/about-monetary-policy/the-official-cash-rate"),
 ("RBNZ Statistik", "https://www.rbnz.govt.nz/statistics"),
 ("RBNZ Zinsen B2", "https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/wholesale-interest-rates"),
 ("RBNZ B2 XLSX", "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/b/b2/hb2-daily.xlsx"),
 ("Stats NZ Startseite", "https://www.stats.govt.nz/"),
 ("Stats NZ CSV-Downloads", "https://www.stats.govt.nz/large-datasets/csv-files-for-download/"),
 ("Stats NZ ADE Portal", "https://explore.data.stats.govt.nz/"),
 ("Stats NZ API Struktur", "https://api.data.stats.govt.nz/rest/dataflow/STATSNZ/all/latest"),
 ("Stats NZ API Daten (ohne Key)", "https://api.data.stats.govt.nz/rest/data/STATSNZ,CPI_001/all?lastNObservations=1"),
 ("Treasury", "https://www.treasury.govt.nz/"),
 ("Treasury Zahlen", "https://www.treasury.govt.nz/publications/budget/budget-2026"),
 ("MBIE", "https://www.mbie.govt.nz/"),
 ("MBIE Energiestatistik", "https://www.mbie.govt.nz/building-and-energy/energy-and-natural-resources/energy-statistics-and-modelling/energy-statistics/"),
 ("MfE Emissionen", "https://environment.govt.nz/facts-and-science/climate-change/"),
 ("Health NZ", "https://www.tewhatuora.govt.nz/"),
 ("Zoll", "https://www.customs.govt.nz/"),
 ("MFAT", "https://www.mfat.govt.nz/"),
 ("MFAT Handelsabkommen", "https://www.mfat.govt.nz/en/trade/free-trade-agreements/"),
 ("Wahlkommission", "https://elections.nz/"),
 ("Parlament", "https://www.parliament.nz/en/mps-and-electorates/members-of-parliament/"),
 ("legislation.govt.nz", "https://www.legislation.govt.nz/"),
 ("GDT Ergebnisse", "https://www.globaldairytrade.info/en/product-results/"),
 ("GDT Startseite", "https://www.globaldairytrade.info/"),
 ("Weltbank", "https://api.worldbank.org/v2/country/NZL/indicator/NY.GDP.MKTP.CD?format=json&mrnev=1"),
 ("OECD SDMX", "https://sdmx.oecd.org/public/rest/dataflow/all"),
 ("Wikidata NZ", "https://www.wikidata.org/wiki/Special:EntityData/Q664.json"),
 ("Wikipedia API", "https://en.wikipedia.org/api/rest_v1/page/summary/New_Zealand"),
 ("NIWA/Wetter", "https://niwa.co.nz/"),
 ("Transpower", "https://www.transpower.co.nz/"),
 ("EMI Strommarkt", "https://www.emi.ea.govt.nz/"),
 ("Fonterra", "https://www.fonterra.com/nz/en.html"),
 ("Interest.co.nz", "https://www.interest.co.nz/"),
]
POST = []

def zeige(name, f):
    t = time.time()
    try:
        status, n = f()
        print("%-40s %s  %d Bytes  %.1fs" % (name, status, n, time.time() - t))
    except urllib.error.HTTPError as e:
        print("%-40s FEHLER %s" % (name, e.code))
    except Exception as e:
        print("%-40s FEHLER %s" % (name, str(e)[:80]))

def get(url):
    def f():
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
            return r.status, len(r.read())
    return f

def post(url, body):
    def f():
        h = dict(UA); h["Content-Type"] = "application/json"
        with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=h), timeout=40) as r:
            return r.status, len(r.read())
    return f

for n, u in GET: zeige(n, get(u))
for n, u, b in POST: zeige(n, post(u, b))
