#!/usr/bin/env python3
"""Main Street Weather has no baked forecast data: every visit loads live National Weather Service forecasts in the browser.
This weekly job only checks that the NWS endpoints and the bundled lookup files (U.S. Census place/ZIP lists, NOAA 1991-2020
climate normals) still answer in the expected shape, records the result in data/status.json and lets the workflow redeploy.
It never fails the run."""
import json, os
from datautil import fetch_json, status, warn, ROOT

UA = {"User-Agent": "(main-street-weather.pages.dev, daniel@drvstaffing.com)", "Accept": "application/geo+json"}
res = {}
try:
    pt = fetch_json("https://api.weather.gov/points/30.3107,-104.0255", headers=UA)["properties"]
    res["points"] = "ok" if pt.get("forecast") else "unexpected shape"
    fc = fetch_json(pt["forecast"], headers=UA)
    res["forecast"] = "ok" if fc["properties"].get("periods") else "unexpected shape"
    hr = fetch_json(pt["forecastHourly"], headers=UA)
    res["hourly"] = "ok" if hr["properties"].get("periods") else "unexpected shape"
    st = fetch_json(pt["observationStations"], headers=UA)
    sid = st["features"][0]["properties"]["stationIdentifier"]
    ob = fetch_json(f"https://api.weather.gov/stations/{sid}/observations/latest", headers=UA)
    res["observations"] = "ok" if "properties" in ob else "unexpected shape"
except Exception as e:
    res["nws"] = f"error: {str(e)[:120]}"
for name, minimum in (("places", 30000), ("zips", 30000), ("normals", 5000)):
    try:
        n = len(json.load(open(os.path.join(ROOT, "geo", name + ".json"), encoding="utf-8")))
        res[name] = "ok" if n >= minimum else f"only {n} rows"
    except Exception as e:
        res[name] = f"error: {str(e)[:120]}"
bad = {k: v for k, v in res.items() if v != "ok"}
if bad:
    warn("Source check: " + json.dumps(bad))
status(result="checked", endpoints=res)
