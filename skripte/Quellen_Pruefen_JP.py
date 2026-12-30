# -*- coding: utf-8 -*-
"""Quellen_Pruefen_JP.py - Servertest Japan: ruft die Quellen auf und schreibt nur eine Statusliste ins Log (aendert keine Daten)."""
import urllib.request, urllib.error, time
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "*/*", "Accept-Language": "en,ja;q=0.8"}
Q = [
 ("BoJ Startseite", "https://www.boj.or.jp/en/"),
 ("BoJ Zeitreihensuche", "https://www.stat-search.boj.or.jp/index_en.html"),
 ("BoJ Beschluesse (Monetary Policy Meetings)", "https://www.boj.or.jp/en/mopo/mpmdeci/index.htm"),
 ("BoJ Download-Beispiel (Zeitreihen-CSV)", "https://www.stat-search.boj.or.jp/ssi/cgi-bin/famecgi2?cgi=$nme_a000_en&lstSelection=FM01"),
 ("e-Stat Startseite", "https://www.e-stat.go.jp/en"),
 ("e-Stat API-Seite", "https://www.e-stat.go.jp/en/stat-search/api"),
 ("e-Stat API ohne appId (erwartet Fehlermeldung)", "https://api.e-stat.go.jp/rest/3.0/app/json/getStatsList?appId=&lang=E"),
 ("Statistikamt", "https://www.stat.go.jp/english/"),
 ("Statistikamt CPI", "https://www.stat.go.jp/english/data/cpi/index.html"),
 ("Finanzministerium Handel", "https://www.mof.go.jp/english/policy/international_policy/reference/balance_of_payments/"),
 ("Zoll Handelsstatistik", "https://www.customs.go.jp/toukei/info/index_e.htm"),
 ("ESRI Kabinettsamt", "https://www.esri.cao.go.jp/en/sna/data/sokuhou/files/toukei_top_e.html"),
 ("JMA Wetteramt", "https://www.jma.go.jp/jma/indexe.html"),
 ("Gesundheitsministerium MHLW", "https://www.mhlw.go.jp/english/"),
 ("MHLW Statistik", "https://www.mhlw.go.jp/english/database/db-hw/index.html"),
 ("METI", "https://www.meti.go.jp/english/"),
 ("Energieagentur ENECHO", "https://www.enecho.meti.go.jp/en/"),
 ("Verkehrsministerium MLIT", "https://www.mlit.go.jp/en/"),
 ("Bodenpreise MLIT Land Price", "https://www.land.mlit.go.jp/webland_english/"),
 ("Boerse JPX", "https://www.jpx.co.jp/english/"),
 ("OECD Gesundheit Japan (Betten)", "https://sdmx.oecd.org/public/rest/data/OECD.ELS.HD,DSD_HEALTH_REAC_HOSP@DF_HOSP_BEDS,1.0/JPN.A.HOBED.......?lastNObservations=3&format=csvfilewithlabels"),
 ("Weltbank Japan BIP", "https://api.worldbank.org/v2/country/JPN/indicator/NY.GDP.MKTP.CD?format=json&per_page=3"),
 ("Our World in Data Energie", "https://ourworldindata.org/grapher/primary-energy-source-bar.csv?country=JPN"),
 ("WRI Kraftwerke (GitHub)", "https://raw.githubusercontent.com/wri/global-power-plant-database/master/README.md"),
 ("Wikipedia", "https://en.wikipedia.org/api/rest_v1/page/summary/Japan"),
 ("Wikidata", "https://www.wikidata.org/wiki/Special:EntityData/Q17.json"),
 ("Parlament Repraesentantenhaus", "https://www.shugiin.go.jp/internet/index.nsf/html/index_e.htm"),
 ("Wahlen Innenministerium", "https://www.soumu.go.jp/english/"),
]
def pruefen(n, u):
    t = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40)
        b = r.read(2000)
        return "%s %s %.1fs %s" % (r.status, r.headers.get("Content-Type", "?").split(";")[0], time.time() - t, b[:60].decode("utf-8", "replace").replace("\n", " "))
    except urllib.error.HTTPError as e:
        return "HTTP %s" % e.code
    except Exception as e:
        return "FEHLER %s" % str(e)[:80]
for n, u in Q:
    print("%-48s %s" % (n, pruefen(n, u)), flush=True)

# e-Stat mit appId (Secret ESTAT_APP_ID, wird nie ausgegeben)
import os, json
k = os.environ.get("ESTAT_APP_ID", "")
print("ESTAT_APP_ID gesetzt:", bool(k), "Laenge:", len(k))
if k:
    for n, u in [("e-Stat Statistikliste CPI", "https://api.e-stat.go.jp/rest/3.0/app/json/getStatsList?appId=%s&lang=E&searchWord=consumer%%20price%%20index&limit=3"),
                 ("e-Stat Statistikliste Labour Force", "https://api.e-stat.go.jp/rest/3.0/app/json/getStatsList?appId=%s&lang=E&searchWord=labour%%20force%%20survey&limit=3")]:
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(u % k, headers=UA), timeout=40).read().decode("utf-8"))
            r = d.get("GET_STATS_LIST", {})
            print("%-40s Status %s %s Treffer: %s" % (n, r.get("RESULT", {}).get("STATUS"), r.get("RESULT", {}).get("ERROR_MSG"), r.get("DATALIST_INF", {}).get("NUMBER")))
        except Exception as e:
            print(n, "FEHLER", str(e).replace(k, "***")[:100])
