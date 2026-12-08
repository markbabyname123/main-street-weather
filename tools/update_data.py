#!/usr/bin/env python3
"""Main Street Weather has no baked data: every visit loads live Open-Meteo forecasts in the browser.
This weekly job only checks that the three Open-Meteo endpoints the page uses still answer in the expected shape,
records the result in data/status.json and lets the workflow redeploy. It never fails the run."""
import json
from datautil import fetch_json, status, warn

CHECKS = {
    "geocoding": "https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&format=json&countryCode=US&name=Marfa",
    "forecast": "https://api.open-meteo.com/v1/forecast?latitude=30.31&longitude=-104.02&current=temperature_2m,weather_code&daily=temperature_2m_max&timezone=auto&forecast_days=1",
    "archive": "https://archive-api.open-meteo.com/v1/archive?latitude=30.31&longitude=-104.02&start_date=2020-01-01&end_date=2020-01-02&daily=temperature_2m_max&timezone=auto",
}
res = {}
for k, u in CHECKS.items():
    try:
        d = fetch_json(u)
        res[k] = "ok" if (d.get("results") or d.get("current") or d.get("daily")) else "unexpected shape"
    except Exception as e:
        res[k] = f"error: {str(e)[:120]}"
bad = {k: v for k, v in res.items() if v != "ok"}
if bad:
    warn("Open-Meteo check: " + json.dumps(bad))
status(result="checked", endpoints=res)
