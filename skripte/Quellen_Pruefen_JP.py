# -*- coding: utf-8 -*-
"""Quellen_Pruefen_JP.py - Hilfsskript Japan: Entdecken von e-Stat-Tabellen (nur Log, aendert keine Daten)."""
import os, json, sys, urllib.request, urllib.parse
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
K = os.environ.get("ESTAT_APP_ID", "")
def api(pfad, **p):
    p.update(appId=K, lang="E")
    u = "https://api.e-stat.go.jp/rest/3.0/app/json/" + pfad + "?" + urllib.parse.urlencode(p)
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode("utf-8"))
def liste(**p):
    d = api("getStatsList", **p)["GET_STATS_LIST"]
    print("Status", d["RESULT"]["STATUS"], d["RESULT"].get("ERROR_MSG"), "Treffer", d.get("DATALIST_INF", {}).get("NUMBER"))
    t = d.get("DATALIST_INF", {}).get("TABLE_INF", [])
    if isinstance(t, dict): t = [t]
    for x in t:
        tit = x.get("TITLE"); tit = tit.get("$") if isinstance(tit, dict) else tit
        print(x["@id"], "|", x.get("STATISTICS_NAME"), "|", tit, "|", x.get("SURVEY_DATE"), "|", x.get("UPDATED_DATE"), "|", x.get("CYCLE"))
for a in sys.argv[1:]:
    print("=====", a)
    try: liste(**dict(kv.split("=", 1) for kv in a.split("&")))
    except Exception as e: print("FEHLER", str(e).replace(K, "***")[:200])
