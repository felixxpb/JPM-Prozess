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
def meta(i, mx=25):
    d = api("getMetaInfo", statsDataId=i)["GET_META_INFO"]
    print("Status", d["RESULT"]["STATUS"], d["RESULT"].get("ERROR_MSG"))
    t = d["METADATA_INF"]["TABLE_INF"]; print("Tabelle:", json.dumps(t.get("TITLE"), ensure_ascii=False)[:150], "Zeitraum:", t.get("SURVEY_DATE"), t.get("OVERALL_TOTAL_NUMBER"))
    co = d["METADATA_INF"]["CLASS_INF"]["CLASS_OBJ"]
    if isinstance(co, dict): co = [co]
    for c in co:
        cl = c["CLASS"]
        if isinstance(cl, dict): cl = [cl]
        print("--", c["@id"], c["@name"], len(cl))
        for x in cl[:mx]: print("   ", x["@code"], x["@name"], x.get("@unit", ""), x.get("@level", ""))
for a in sys.argv[1:]:
    print("=====", a)
    if a.startswith("meta:"):
        try: meta(a[5:])
        except Exception as e: print("FEHLER", str(e).replace(K, "***")[:200])
        continue
    try: liste(**dict(kv.split("=", 1) for kv in a.split("&")))
    except Exception as e: print("FEHLER", str(e).replace(K, "***")[:200])
