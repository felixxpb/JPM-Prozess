# -*- coding: utf-8 -*-
"""Prueft vom GitHub-Server aus, welche Kanada-Quellen erreichbar sind. Aendert keine Seiten, schreibt nur ins Log."""
import urllib.request, urllib.error, json, time

UA = {"User-Agent": "Mozilla/5.0"}
GET = [
 ("Valet Leitzins", "https://www.bankofcanada.ca/valet/observations/V39079/json?recent=2"),
 ("Valet CPI-Trim/Median", "https://www.bankofcanada.ca/valet/observations/CPI_TRIM,CPI_MEDIAN/json?recent=2"),
 ("Valet BCPI", "https://www.bankofcanada.ca/valet/observations/M.BCPI,M.ENER/json?recent=2"),
 ("Alberta WCS/WTI", "https://api.economicdata.alberta.ca/data?table=OilPrices&Type=WCS;WTI"),
 ("StatCan Voll-CSV-Link", "https://www150.statcan.gc.ca/t1/wds/rest/getFullTableDownloadCSV/18100004/en"),
 ("StatCan CSV-ZIP", "https://www150.statcan.gc.ca/n1/tbl/csv/18100004-eng.zip"),
 ("Weltbank", "https://api.worldbank.org/v2/country/CAN/indicator/NY.GDP.MKTP.CD?format=json&mrnev=1"),
 ("Wikidata Kanada", "https://www.wikidata.org/wiki/Special:EntityData/Q16.json"),
 ("Parlament XML", "https://www.ourcommons.ca/members/en/search/xml"),
 ("canada.ca Startseite", "https://www.canada.ca/en.html"),
 ("canada.ca Finanzministerium", "https://www.canada.ca/en/department-finance.html"),
 ("canada.ca Finanzen Referenztabellen", "https://www.canada.ca/en/department-finance/services/publications/fiscal-reference-tables.html"),
 ("canada.ca Umwelt Treibhausgase", "https://www.canada.ca/en/environment-climate-change/services/environmental-indicators/greenhouse-gas-emissions.html"),
 ("canada.ca Canada Health Act", "https://www.canada.ca/en/health-canada/services/health-care-system/canada-health-act.html"),
 ("CMHC Startseite", "https://www.cmhc-schl.gc.ca/"),
 ("CMHC Mietmarkt Tabellen", "https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market"),
 ("CMHC HMIP", "https://www03.cmhc-schl.gc.ca/hmip-pimh/en/"),
 ("CER", "https://www.cer-rec.gc.ca/en/data-analysis/"),
 ("OSFI", "https://www.osfi-bsif.gc.ca/en"),
 ("CIHI", "https://www.cihi.ca/en"),
 ("NRCan Energie", "https://natural-resources.canada.ca/energy-sources/fossil-fuels"),
 ("Wetter-API", "https://api.weather.gc.ca/collections?f=json"),
 ("CWFIS Waldbrand", "https://cwfis.cfs.nrcan.gc.ca/datamart"),
 ("Elections Canada", "https://www.elections.ca/"),
 ("Bank of Canada Webseite", "https://www.bankofcanada.ca/core-functions/monetary-policy/key-interest-rate/"),
 ("Wikipedia API", "https://en.wikipedia.org/api/rest_v1/page/summary/Canada"),
]
POST = [
 ("StatCan WDS Vektor (CPI)", "https://www150.statcan.gc.ca/t1/wds/rest/getDataFromVectorsAndLatestNPeriods", [{"vectorId": 41690973, "latestN": 2}]),
 ("StatCan WDS Metadaten (LFS)", "https://www150.statcan.gc.ca/t1/wds/rest/getCubeMetadata", [{"productId": 14100287}]),
]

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
