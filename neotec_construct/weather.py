"""Site weather from Open-Meteo (free, no API key). Called when a site diary is created.

Dust concentration comes from the Open-Meteo air-quality service, so dust and sandstorm days
(common on Gulf sites) are recorded without anyone typing them.
"""

from __future__ import annotations

import frappe
import requests
from frappe.utils import flt, getdate

from neotec_construct.utils import common

FORECAST = "https://api.open-meteo.com/v1/forecast"
AIR = "https://air-quality-api.open-meteo.com/v1/air-quality"
TIMEOUT = 6


def _condition(code: int, tmax: float, wind: float, dust: float) -> str:
	if dust >= 1000:
		return "Sandstorm"
	if dust >= 300:
		return "Dust"
	if code in (45, 48):
		return "Fog"
	if 51 <= code <= 67 or 80 <= code <= 82 or code >= 95:
		return "Rain"
	if wind >= 40:
		return "Windy"
	if tmax >= 46:
		return "Extreme Heat"
	if tmax >= 40:
		return "Hot"
	return "Cloudy" if code in (1, 2, 3) else "Clear"


def lookup(lat: float, lon: float, day) -> dict | None:
	day = getdate(day).isoformat()
	params = {"latitude": lat, "longitude": lon, "start_date": day, "end_date": day, "timezone": "auto",
	          "daily": "temperature_2m_max,temperature_2m_min,wind_speed_10m_max,weather_code"}
	r = requests.get(FORECAST, params=params, timeout=TIMEOUT)
	r.raise_for_status()
	d = r.json().get("daily") or {}
	if not d.get("time"):
		return None
	tmax, tmin = flt((d.get("temperature_2m_max") or [0])[0]), flt((d.get("temperature_2m_min") or [0])[0])
	wind, code = flt((d.get("wind_speed_10m_max") or [0])[0]), int((d.get("weather_code") or [0])[0] or 0)
	dust = 0.0
	try:
		a = requests.get(AIR, params={"latitude": lat, "longitude": lon, "start_date": day, "end_date": day,
		                              "hourly": "dust", "timezone": "auto"}, timeout=TIMEOUT)
		if a.ok:
			dust = max([flt(x) for x in (a.json().get("hourly") or {}).get("dust") or [0]] or [0])
	except requests.RequestException:
		pass
	return {"temp_max": tmax, "temp_min": tmin, "wind_kmh": wind, "dust": dust,
	        "weather": _condition(code, tmax, wind, dust)}


def fill_diary_weather(diary):
	row = common.project_row(diary.project, ["latitude", "longitude"])
	lat, lon = row.latitude, row.longitude
	if not (flt(lat) or flt(lon)):
		return
	w = lookup(flt(lat), flt(lon), diary.diary_date)
	if not w:
		return
	diary.temp_max = diary.temp_max or w["temp_max"]
	diary.temp_min = diary.temp_min or w["temp_min"]
	diary.wind_kmh = diary.wind_kmh or w["wind_kmh"]
	diary.weather = diary.weather or w["weather"]
	diary.weather_source = f"Open-Meteo ({w['dust']:.0f} µg/m³ dust)" if w["dust"] else "Open-Meteo"


@frappe.whitelist()
def refresh_for_diary(name: str):
	diary = frappe.get_doc("Construct Site Diary", name)
	diary.check_permission("write")
	if diary.docstatus != 0:
		frappe.throw(frappe._("Only draft diaries can be updated."))
	diary.weather = diary.temp_max = diary.temp_min = diary.wind_kmh = None
	diary.weather_source = None
	fill_diary_weather(diary)
	diary.save()
	return diary.weather
