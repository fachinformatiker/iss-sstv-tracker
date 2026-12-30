import math
import os
import re
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup
from flask import Flask, Response, render_template_string, request
from skyfield.api import Loader, wgs84

app = Flask(__name__)

DEFAULT_LAT = float(os.getenv("LAT", "52.5200"))
DEFAULT_LON = float(os.getenv("LON", "13.4050"))
DEFAULT_MIN_EL = float(os.getenv("MIN_ELEVATION", "15"))
DEFAULT_TZ = os.getenv("TZ", "Europe/Berlin")
C_LIGHT = 299792.458  # km/s

DATA_DIR = "/app/data"
os.makedirs(DATA_DIR, exist_ok=True)
TLE_FILE = os.path.join(DATA_DIR, "iss.tle")
TLE_URL = "https://celestrak.org/NORAD/elements/gp.php?CATNR=25544&FORMAT=TLE"

ARISS_STATUS_URL = "https://www.ariss.org/current-status-of-iss-stations.html"
ARISS_SSTV_URL = "https://www.ariss.org/upcoming-sstv-events.html"

PRESET_LOCATIONS = {
    "berlin": {"name": "Berlin, DE", "lat": 52.5200, "lon": 13.4050, "tz": "Europe/Berlin"},
    "warsaw": {"name": "Warszawa / Warsaw, PL", "lat": 52.2297, "lon": 21.0122, "tz": "Europe/Warsaw"},
    "paphos": {"name": "Paphos, CY", "lat": 34.7754, "lon": 32.4218, "tz": "Asia/Nicosia"},
    "london": {"name": "London, UK", "lat": 51.5072, "lon": -0.1276, "tz": "Europe/London"},
    "newyork": {"name": "New York, US", "lat": 40.7128, "lon": -74.0060, "tz": "America/New_York"},
    "fortstjohn": {"name": "Fort St. John, CA", "lat": 56.2465, "lon": -120.8476, "tz": "America/Dawson_Creek"},
    "alaska": {"name": "Anchorage, Alaska, US", "lat": 61.2181, "lon": -149.9003, "tz": "America/Anchorage"},
    "tokyo": {"name": "Tokyo, JP", "lat": 35.6762, "lon": 139.6503, "tz": "Asia/Tokyo"},
}

REGULAR_SERVICES = [
    {"name": "FM Voice Repeater (Columbus / NA1SS)", "down": "437.800 MHz FM", "up": "145.990 MHz (PL 67 Hz)", "note": "Most common active service"},
    {"name": "APRS Digipeater (Zvezda / RS0ISS)", "down": "145.825 / 437.825 MHz", "up": "145.825 / 437.825 MHz", "note": "1200 Baud Packet, Path: ARISS"},
    {"name": "Ham TV (Columbus)", "down": "2395.00 MHz", "up": "—", "note": "DATV test signal"},
    {"name": "School Contacts (ARISS)", "down": "145.800 MHz FM", "up": "—", "note": "Sporadic, downlink only"},
]

TRANSLATIONS = {
    "de": {
        "title": "ISS Tracker, SSTV & Funkstatus",
        "location": "Standort",
        "min_el": "Min. Elevation",
        "tz": "Zeitzone",
        "ariss_updated": "ARISS-Stand",
        "select_loc": "Ort wählen",
        "use_gps": "Mein GPS nutzen",
        "timeframe": "Zeitraum",
        "tf_72h": "72 Stunden",
        "tf_1w": "1 Woche",
        "tf_2w": "2 Wochen",
        "lang": "Sprache",
        "apply": "Aktualisieren",
        "next_pass": "Nächster Überflug in",
        "pass_live": "Überflug läuft JETZT!",
        "best_passes": "Beste kommende Überflüge",
        "best_hint": "Sortiert nach hoher Elevation & trockenem Wetter",
        "sstv_missions": "SSTV-Missionen",
        "event_detected": "Event erkannt",
        "no_sstv": "Kein SSTV aktiv",
        "no_sstv_desc": "Aktuell kein laufendes/geplantes Event gefunden. Nutze stattdessen die regulären Dienste unten.",
        "freq": "Frequenz",
        "mode": "Modus",
        "services_title_more": "Weitere nutzbare ISS-Frequenzen & Dienste",
        "services_title_curr": "Aktuell nutzbare ISS-Frequenzen & Dienste",
        "th_service": "Dienst / Station",
        "th_down": "Downlink (Empfang)",
        "th_up": "Uplink (Senden)",
        "th_note": "Hinweis",
        "passes_title": "Kommende Überflüge",
        "th_date": "Datum",
        "th_time": "AOS / TCA / LOS",
        "th_el": "El. / Sicht",
        "th_radar": "Pfad",
        "th_doppler": "Doppler (AOS→TCA→LOS)",
        "th_weather": "Wetter vor Ort",
        "th_rating": "Bewertung",
        "th_cal": "Kal.",
        "visible": "Sichtbar",
        "daylight": "Tag",
        "shadow": "Schatten",
        "no_data": "Keine Daten",
        "empty": "Keine Überflüge über diesem Elevationswinkel im gewählten Zeitraum gefunden.",
        "gps_error": "GPS-Standort konnte nicht abgerufen werden.",
        "status_top": "Top",
        "status_good": "Gut",
        "status_low": "Flach",
        "status_wet": "Nass!",
        "ariss_status_link": "ARISS Status-Seite →",
        "ariss_sstv_link": "ARISS SSTV-Seite →",
    },
    "en": {
        "title": "ISS Tracker, SSTV & Radio Status",
        "location": "Location",
        "min_el": "Min. Elevation",
        "tz": "Timezone",
        "ariss_updated": "ARISS Status",
        "select_loc": "Select city",
        "use_gps": "Use my GPS",
        "timeframe": "Timeframe",
        "tf_72h": "72 Hours",
        "tf_1w": "1 Week",
        "tf_2w": "2 Weeks",
        "lang": "Language",
        "apply": "Update",
        "next_pass": "Next pass in",
        "pass_live": "Pass is LIVE right now!",
        "best_passes": "Best Upcoming Passes",
        "best_hint": "Ranked by high elevation & low rain risk",
        "sstv_missions": "SSTV Missions",
        "event_detected": "Event detected",
        "no_sstv": "No active SSTV",
        "no_sstv_desc": "No active or upcoming SSTV event detected right now. Check the regular services below.",
        "freq": "Frequency",
        "mode": "Mode",
        "services_title_more": "Other Usable ISS Frequencies & Services",
        "services_title_curr": "Currently Usable ISS Frequencies & Services",
        "th_service": "Service / Station",
        "th_down": "Downlink (RX)",
        "th_up": "Uplink (TX)",
        "th_note": "Note",
        "passes_title": "Upcoming Passes",
        "th_date": "Date",
        "th_time": "AOS / TCA / LOS",
        "th_el": "El. / Vis.",
        "th_radar": "Path",
        "th_doppler": "Doppler (AOS→TCA→LOS)",
        "th_weather": "Local Weather",
        "th_rating": "Rating",
        "th_cal": "Cal.",
        "visible": "Visible",
        "daylight": "Day",
        "shadow": "Shadow",
        "no_data": "No data",
        "empty": "No passes above this elevation found in the selected timeframe.",
        "gps_error": "Could not retrieve GPS location.",
        "status_top": "Top",
        "status_good": "Good",
        "status_low": "Low",
        "status_wet": "Wet!",
        "ariss_status_link": "ARISS Status Page →",
        "ariss_sstv_link": "ARISS SSTV Page →",
    },
    "pl": {
        "title": "ISS Tracker, SSTV i Status Radia",
        "location": "Lokalizacja",
        "min_el": "Min. elewacja",
        "tz": "Strefa czasowa",
        "ariss_updated": "Stan ARISS",
        "select_loc": "Wybierz miasto",
        "use_gps": "Użyj mojego GPS",
        "timeframe": "Zakres czasu",
        "tf_72h": "72 godziny",
        "tf_1w": "1 tydzień",
        "tf_2w": "2 tygodnie",
        "lang": "Język",
        "apply": "Aktualizuj",
        "next_pass": "Następny przelot za",
        "pass_live": "Przelot trwa TERAZ!",
        "best_passes": "Najlepsze nadchodzące przeloty",
        "best_hint": "Posortowane wg wysokiej elewacji i pogody",
        "sstv_missions": "Misje SSTV",
        "event_detected": "Wykryto wydarzenie",
        "no_sstv": "Brak aktywnego SSTV",
        "no_sstv_desc": "Nie znaleziono aktywnego wydarzenia SSTV. Skorzystaj z regularnych usług poniżej.",
        "freq": "Częstotliwość",
        "mode": "Tryb",
        "services_title_more": "Inne dostępne częstotliwości ISS",
        "services_title_curr": "Aktualnie dostępne częstotliwości ISS",
        "th_service": "Usługa / Stacja",
        "th_down": "Downlink (Odbiór)",
        "th_up": "Uplink (Nadawanie)",
        "th_note": "Uwaga",
        "passes_title": "Nadchodzące przeloty",
        "th_date": "Data",
        "th_time": "AOS / TCA / LOS",
        "th_el": "El. / Wid.",
        "th_radar": "Ścieżka",
        "th_doppler": "Doppler (AOS→TCA→LOS)",
        "th_weather": "Pogoda",
        "th_rating": "Ocena",
        "th_cal": "Kal.",
        "visible": "Widoczna",
        "daylight": "Dzień",
        "shadow": "Cień",
        "no_data": "Brak danych",
        "empty": "Brak przelotów powyżej tej elewacji w wybranym okresie.",
        "gps_error": "Nie udało się pobrać lokalizacji GPS.",
        "status_top": "Top",
        "status_good": "Dobry",
        "status_low": "Niski",
        "status_wet": "Deszcz!",
        "ariss_status_link": "Strona statusu ARISS →",
        "ariss_sstv_link": "Strona SSTV ARISS →",
    },
    "el": {
        "title": "ISS Tracker, SSTV & Κατάσταση Ραδιοφώνου",
        "location": "Τοποθεσία",
        "min_el": "Ελάχ. Ανύψωση",
        "tz": "Ζώνη ώρας",
        "ariss_updated": "Ενημέρωση ARISS",
        "select_loc": "Επιλογή πόλης",
        "use_gps": "Χρήση του GPS μου",
        "timeframe": "Χρονικό διάστημα",
        "tf_72h": "72 Ώρες",
        "tf_1w": "1 Εβδομάδα",
        "tf_2w": "2 Εβδομάδες",
        "lang": "Γλώσσα",
        "apply": "Ενημέρωση",
        "next_pass": "Επόμενο πέρασμα σε",
        "pass_live": "Το πέρασμα είναι ΤΩΡΑ!",
        "best_passes": "Καλύτερα επερχόμενα περάσματα",
        "best_hint": "Κατάταξη βάσει υψηλής ανύψωσης & καιρού",
        "sstv_missions": "Αποστολές SSTV",
        "event_detected": "Εντοπίστηκε εκδήλωση",
        "no_sstv": "Χωρίς ενεργό SSTV",
        "no_sstv_desc": "Δεν βρέθηκε ενεργή ή προγραμματισμένη εκδήλωση SSTV. Δείτε τις κανονικές υπηρεσίες παρακάτω.",
        "freq": "Συχνότητα",
        "mode": "Λειτουργία",
        "services_title_more": "Άλλες διαθέσιμες συχνότητες ISS",
        "services_title_curr": "Διαθέσιμες συχνότητες & υπηρεσίες ISS",
        "th_service": "Υπηρεσία / Σταθμός",
        "th_down": "Downlink (Λήψη)",
        "th_up": "Uplink (Εκπομπή)",
        "th_note": "Σημείωση",
        "passes_title": "Επερχόμενα περάσματα",
        "th_date": "Ημερομηνία",
        "th_time": "AOS / TCA / LOS",
        "th_el": "Αν. / Ορατ.",
        "th_radar": "Πορεία",
        "th_doppler": "Doppler (AOS→TCA→LOS)",
        "th_weather": "Καιρός",
        "th_rating": "Αξιολόγηση",
        "th_cal": "Ημερ.",
        "visible": "Ορατός",
        "daylight": "Μέρα",
        "shadow": "Σκιά",
        "no_data": "Χωρίς δεδομένα",
        "empty": "Δεν βρέθηκαν περάσματα πάνω από αυτή την ανύψωση στο επιλεγμένο διάστημα.",
        "gps_error": "Αδυναμία ανάκτησης τοποθεσίας GPS.",
        "status_top": "Κορυφαίο",
        "status_good": "Καλό",
        "status_low": "Χαμηλό",
        "status_wet": "Βροχή!",
        "ariss_status_link": "Σελίδα κατάστασης ARISS →",
        "ariss_sstv_link": "Σελίδα SSTV ARISS →",
    },
}

load = Loader(DATA_DIR)
ts = load.timescale()

cache = {
    "passes": {},
    "ariss_ts": 0,
    "station_status": {},
    "sstv_info": {},
}


def fetch_content_text(url):
    try:
        headers = {"User-Agent": "ISS-SSTV-Tracker/2.0"}
        r = requests.get(url, timeout=12, headers=headers)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup.select("script, style, nav, header, footer, .wsite-header, .wsite-menu-default, .wsite-nav-cart, .nav, #header, #footer"):
            tag.decompose()
        content = soup.select_one("#wsite-content") or soup.select_one("main") or soup.body
        if not content:
            return ""
        text = content.get_text("\n", strip=True)
        lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]
        return "\n".join(lines)
    except Exception as e:
        print(f"Fehler beim Abruf von {url}: {e}")
        return ""


def get_ariss_status():
    now = time.time()
    if now - cache["ariss_ts"] < 3600 and cache["station_status"]:
        return cache["station_status"], cache["sstv_info"]

    status_text = fetch_content_text(ARISS_STATUS_URL)
    station_status = {
        "columbus": {"label": "NA1SS (Columbus)", "state": "Unknown", "cls": "badge-low", "detail": "No details found"},
        "zvezda": {"label": "RS0ISS (Zvezda)", "state": "Unknown", "cls": "badge-low", "detail": "No details found"},
        "updated": "—",
    }

    if status_text:
        m_upd = re.search(r"Status as of ([A-Za-z0-9, ]+202\d)", status_text)
        if m_upd:
            station_status["updated"] = m_upd.group(1).replace(" ,", ",")

        col_match = re.search(r"(NA1SS[^\n]*.*?)(?=RS0ISS|Ham TV|Voice contacts:|\Z)", status_text, re.DOTALL | re.IGNORECASE)
        if col_match:
            col_str = re.sub(r"\s+", " ", col_match.group(1)).strip()
            station_status["columbus"]["detail"] = col_str[:220] + ("..." if len(col_str) > 220 else "")
            if any(w in col_str.lower() for w in ["power down", "powered off", "turned off", "off air"]):
                station_status["columbus"].update({"state": "OFF / Planned Down", "cls": "badge-bad"})
            elif "voice repeater" in col_str.lower() or "active" in col_str.lower():
                station_status["columbus"].update({"state": "Active (Voice Repeater)", "cls": "badge-good"})
            else:
                station_status["columbus"].update({"state": "Check ARISS", "cls": "badge-mid"})

        zv_match = re.search(r"(RS0ISS[^\n]*.*?)(?=Ham TV|Voice contacts:|Packet|\Z)", status_text, re.DOTALL | re.IGNORECASE)
        if zv_match:
            zv_str = re.sub(r"\s+", " ", zv_match.group(1)).strip()
            station_status["zvezda"]["detail"] = zv_str[:220] + ("..." if len(zv_str) > 220 else "")
            if "troubleshooting" in zv_str.lower():
                station_status["zvezda"].update({"state": "Troubleshooting / Test", "cls": "badge-mid"})
            elif any(w in zv_str.lower() for w in ["power down", "powered off", "turned off"]):
                station_status["zvezda"].update({"state": "OFF / Planned Down", "cls": "badge-bad"})
            elif "active" in zv_str.lower():
                station_status["zvezda"].update({"state": "Active", "cls": "badge-good"})

    sstv_text = fetch_content_text(ARISS_SSTV_URL)
    sstv_info = {
        "active_or_upcoming": False,
        "title": "No SSTV event detected",
        "frequency": "—",
        "base_freq_mhz": 437.800,
        "mode": "—",
        "snippet": "",
    }

    if sstv_text:
        curr_year = str(datetime.now().year)
        next_year = str(datetime.now().year + 1)
        blocks = [b.strip() for b in sstv_text.split("\n") if b.strip()]
        relevant_lines = []
        capturing = False
        for line in blocks:
            if not capturing and (curr_year in line or next_year in line or "expedition" in line.lower()):
                capturing = True
            if capturing:
                relevant_lines.append(line)
                if len(relevant_lines) >= 8:
                    break
        relevant = " ".join(relevant_lines) if relevant_lines else sstv_text[:600]
        if curr_year in relevant or next_year in relevant:
            freq_m = re.search(r"(\d{3}\.\d{2,3})\s*MHz", relevant)
            mode_m = re.search(r"(Robot\s*36|PD\s*120|PD\s*180|Martin\s*M1)", relevant, re.IGNORECASE)
            title_m = re.search(r'(Expedition\s+\d+\s+Series\s+\d+\s+"[^"]+")', relevant)
            sstv_info["active_or_upcoming"] = True
            sstv_info["title"] = title_m.group(1) if title_m else "Planned / Active SSTV Event"
            if freq_m:
                sstv_info["frequency"] = f"{freq_m.group(1)} MHz"
                sstv_info["base_freq_mhz"] = float(freq_m.group(1))
            else:
                sstv_info["frequency"] = "437.550 / 145.800 MHz"
                sstv_info["base_freq_mhz"] = 437.550
            sstv_info["mode"] = mode_m.group(1) if mode_m else "see ARISS"
            sstv_info["snippet"] = relevant[:300] + ("..." if len(relevant) > 300 else "")

    cache["ariss_ts"] = now
    cache["station_status"] = station_status
    cache["sstv_info"] = sstv_info
    return station_status, sstv_info


def update_tle():
    if os.path.exists(TLE_FILE) and (time.time() - os.path.getmtime(TLE_FILE) < 86400):
        return
    try:
        r = requests.get(TLE_URL, timeout=10)
        if r.status_code == 200 and "ISS" in r.text:
            with open(TLE_FILE, "w", encoding="utf-8") as f:
                f.write(r.text.strip() + "\n")
    except Exception as e:
        print(f"Fehler beim TLE-Update: {e}")


def fetch_weather(lat, lon, days):
    forecast_days = min(max(days + 1, 4), 16)
    url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat}&longitude={lon}"
        f"&hourly=temperature_2m,precipitation_probability,precipitation,cloud_cover,wind_speed_10m"
        f"&forecast_days={forecast_days}&timezone=UTC"
    )
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        data = r.json()["hourly"]
        weather_map = {}
        for i, t_str in enumerate(data["time"]):
            weather_map[t_str] = {
                "temp": data["temperature_2m"][i],
                "rain_prob": data["precipitation_probability"][i] if data["precipitation_probability"][i] is not None else 0,
                "rain_mm": data["precipitation"][i] if data["precipitation"][i] is not None else 0,
                "clouds": data["cloud_cover"][i] if data["cloud_cover"][i] is not None else 0,
                "wind": data["wind_speed_10m"][i] if data["wind_speed_10m"][i] is not None else 0,
            }
        return weather_map
    except Exception as e:
        print(f"Fehler beim Wetter-Abruf: {e}")
        return {}


def get_compass(az):
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return dirs[int((az + 22.5) // 45) % 8]


def polar_xy(alt_deg, az_deg, cx=24, cy=24, r=20):
    rad = math.radians(az_deg)
    dist = r * (90.0 - max(0.0, min(90.0, alt_deg))) / 90.0
    x = cx + dist * math.sin(rad)
    y = cy - dist * math.cos(rad)
    return round(x, 1), round(y, 1)


def doppler_freq(base_mhz, range_rate_km_s):
    # range_rate > 0 bedeutet entfernt sich (Frequenz sinkt)
    return round(base_mhz * (1.0 - (range_rate_km_s / C_LIGHT)), 3)


def calculate_passes(lat, lon, tz_name, days, min_el, base_freq_mhz):
    cache_key = f"{round(lat, 2)}_{round(lon, 2)}_{tz_name}_{days}_{min_el}_{base_freq_mhz}"
    now = time.time()
    cached = cache["passes"].get(cache_key)
    if cached and (now - cached["ts"] < 1800):
        return cached["data"]

    update_tle()
    if not os.path.exists(TLE_FILE):
        return []

    try:
        local_tz = ZoneInfo(tz_name)
    except Exception:
        local_tz = ZoneInfo("UTC")

    satellites = load.tle_file(TLE_FILE)
    if not satellites:
        return []
    satellite = satellites[0]
    observer = wgs84.latlon(lat, lon)

    t0 = ts.now()
    t1 = ts.from_datetime(datetime.now(timezone.utc) + timedelta(days=days))
    times, events = satellite.find_events(observer, t0, t1, altitude_degrees=min_el)

    weather_map = fetch_weather(lat, lon, days)
    passes = []
    current = {}

    for ti, event in zip(times, events):
        dt_utc = ti.utc_datetime()
        topo = (satellite - observer).at(ti)
        alt, az, _ = topo.altaz()
#        _, _, range_rate = topo.frame_latlon_and_rates(observer)
        # radiale Geschwindigkeit in km/s via Positions-/Geschwindigkeits-Skalarprodukt
        pos = topo.position.km
        vel = topo.velocity.km_per_s
        r_norm = math.sqrt(sum(c * c for c in pos))
        rr_km_s = sum(p * v for p, v in zip(pos, vel)) / r_norm if r_norm else 0.0

        if event == 0:
            current = {
                "aos_utc": dt_utc,
                "aos_alt": alt.degrees,
                "aos_az": az.degrees,
                "aos_freq": doppler_freq(base_freq_mhz, rr_km_s),
                "max_el": 0.0,
                "max_az": 0.0,
                "tca_utc": dt_utc,
                "tca_freq": base_freq_mhz,
            }
        elif event == 1 and current:
            current["max_el"] = alt.degrees
            current["max_az"] = az.degrees
            current["tca_utc"] = dt_utc
            current["tca_freq"] = doppler_freq(base_freq_mhz, rr_km_s)
        elif event == 2 and current:
            current["los_utc"] = dt_utc
            current["los_alt"] = alt.degrees
            current["los_az"] = az.degrees
            current["los_freq"] = doppler_freq(base_freq_mhz, rr_km_s)

            tca_utc = current["tca_utc"]
            hour_key = tca_utc.strftime("%Y-%m-%dT%H:00")
            weather = weather_map.get(hour_key, {})

            duration_sec = int((current["los_utc"] - current["aos_utc"]).total_seconds())
            mins, secs = divmod(duration_sec, 60)

            rain_prob = weather.get("rain_prob", 0)
            score = current["max_el"] - (rain_prob * 0.45)

            if current["max_el"] >= 45 and rain_prob < 30:
                status_key, badge_class = "status_top", "badge-good"
            elif rain_prob >= 60:
                status_key, badge_class = "status_wet", "badge-bad"
            elif current["max_el"] >= 25:
                status_key, badge_class = "status_good", "badge-mid"
            else:
                status_key, badge_class = "status_low", "badge-low"

            # SVG Polar-Koordinaten
            x1, y1 = polar_xy(current["aos_alt"], current["aos_az"])
            x2, y2 = polar_xy(current["max_el"], current["max_az"])
            x3, y3 = polar_xy(current["los_alt"], current["los_az"])

            # Vereinfachter Tag/Nacht-Hinweis auf Basis lokaler Stunde
            local_hour = tca_utc.astimezone(local_tz).hour
            is_dark = local_hour >= 18 or local_hour <= 6
            vis_key = "visible" if (is_dark and current["max_el"] >= 20) else "daylight"
            vis_icon = "👁️" if vis_key == "visible" else "☀️"

            passes.append({
                "date": tca_utc.astimezone(local_tz).strftime("%d.%m.%Y"),
                "aos": current["aos_utc"].astimezone(local_tz).strftime("%H:%M:%S"),
                "tca": tca_utc.astimezone(local_tz).strftime("%H:%M:%S"),
                "los": current["los_utc"].astimezone(local_tz).strftime("%H:%M:%S"),
                "aos_iso": current["aos_utc"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "los_iso": current["los_utc"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "aos_ics": current["aos_utc"].strftime("%Y%m%dT%H%M%SZ"),
                "los_ics": current["los_utc"].strftime("%Y%m%dT%H%M%SZ"),
                "duration": f"{mins}:{secs:02d}",
                "max_el": round(current["max_el"], 1),
                "path": f"{get_compass(current['aos_az'])}→{get_compass(current['max_az'])}→{get_compass(current['los_az'])}",
                "aos_freq": f"{current['aos_freq']:.3f}",
                "tca_freq": f"{current['tca_freq']:.3f}",
                "los_freq": f"{current['los_freq']:.3f}",
                "svg_path": f"M {x1} {y1} Q {x2} {y2} {x3} {y3}",
                "x1": x1, "y1": y1, "x2": x2, "y2": y2, "x3": x3, "y3": y3,
                "vis_key": vis_key,
                "vis_icon": vis_icon,
                "weather": weather,
                "status_key": status_key,
                "badge_class": badge_class,
                "score": round(score, 1),
            })
            current = {}

    cache["passes"][cache_key] = {"ts": now, "data": passes}
    return passes


HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="{{ lang }}">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ t.title }}</title>
    <style>
        body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #f1f5f9; margin: 0; padding: 20px; }
        .container { max-width: 1220px; margin: 0 auto; }
        header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 16px; border-bottom: 1px solid #334155; padding-bottom: 14px; }
        h1 { margin: 0; font-size: 1.5rem; color: #38bdf8; }
        h2 { margin: 0 0 10px 0; font-size: 1.05rem; color: #e2e8f0; }
        .meta { font-size: 0.85rem; color: #94a3b8; }
        .countdown-bar {
            background: linear-gradient(90deg, #0c4a6e, #1e293b);
            border: 1px solid #0284c7;
            border-radius: 10px;
            padding: 12px 18px;
            margin-bottom: 16px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 10px;
        }
        .countdown-time { font-size: 1.35rem; font-weight: 700; color: #38bdf8; font-variant-numeric: tabular-nums; }
        .controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: end; background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 14px; margin-bottom: 20px; }
        .ctrl-group { display: flex; flex-direction: column; gap: 4px; }
        .ctrl-group label { font-size: 0.76rem; color: #94a3b8; text-transform: uppercase; }
        select, button { background: #0f172a; color: #f1f5f9; border: 1px solid #475569; border-radius: 6px; padding: 8px 12px; font-size: 0.88rem; cursor: pointer; }
        button.primary { background: #0284c7; border-color: #0284c7; font-weight: 600; }
        button.gps { background: #065f46; border-color: #059669; }
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; margin-bottom: 20px; }
        .card { background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 15px; }
        .card.highlight { border-color: #38bdf8; }
        .card p { margin: 6px 0; font-size: 0.86rem; color: #cbd5e1; line-height: 1.4; }
        .card a { color: #38bdf8; text-decoration: none; font-size: 0.84rem; }
        .best-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 22px; }
        .best-item { background: linear-gradient(135deg, #0f2942, #1e293b); border: 1px solid #0284c7; border-radius: 10px; padding: 12px 14px; }
        .table-wrap { overflow-x: auto; margin-bottom: 24px; }
        table { width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 10px; overflow: hidden; box-shadow: 0 4px 20px rgba(0,0,0,0.3); }
        th, td { padding: 10px 11px; text-align: left; border-bottom: 1px solid #334155; font-size: 0.86rem; }
        th { background: #0f172a; color: #94a3b8; font-weight: 600; font-size: 0.76rem; text-transform: uppercase; }
        tr:hover { background: #26354d; }
        .badge { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.75rem; font-weight: 600; }
        .badge-good { background: #065f46; color: #6ee7b7; }
        .badge-mid { background: #1e3a8a; color: #93c5fd; }
        .badge-low { background: #334155; color: #cbd5e1; }
        .badge-bad { background: #7f1d1d; color: #fca5a5; }
        .weather-cell, .doppler-cell { font-size: 0.81rem; line-height: 1.4; }
        .ics-btn { color: #38bdf8; text-decoration: none; font-size: 1.1rem; }
        .empty { text-align: center; padding: 28px; color: #94a3b8; background: #1e293b; border-radius: 10px; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div>
                <h1>🛰️ {{ t.title }}</h1>
                <div class="meta">
                    {{ t.location }}: <strong>{{ loc_label }}</strong> ({{ lat }}°, {{ lon }}°) |
                    {{ t.min_el }}: {{ min_el }}° | {{ t.tz }}: {{ tz }}
                </div>
            </div>
            <div class="meta">{{ t.ariss_updated }}: {{ status.updated }}</div>
        </header>

        {% if passes %}
        <div class="countdown-bar">
            <div>
                <span class="meta">{{ t.next_pass }} ({{ passes[0].date }} · {{ passes[0].max_el }}° · {{ passes[0].path }}):</span>
                <div class="countdown-time" id="countdown">--:--:--</div>
            </div>
            <div class="meta">
                {{ t.freq }}: <strong>{{ passes[0].tca_freq }} MHz</strong> &nbsp;|&nbsp;
                <a href="/ics?start={{ passes[0].aos_ics }}&end={{ passes[0].los_ics }}&summary=ISS%20Pass%20({{ passes[0].max_el }}deg)&desc=TCA:%20{{ passes[0].tca }}%20Freq:%20{{ passes[0].tca_freq }}MHz" style="color:#38bdf8; text-decoration:none;">📅 .ics</a>
            </div>
        </div>
        {% endif %}

        <form class="controls" method="GET" action="/" id="filterForm">
            <div class="ctrl-group">
                <label>{{ t.select_loc }}</label>
                <select name="city" id="citySelect" onchange="clearGps()">
                    {% for key, loc in presets.items() %}
                    <option value="{{ key }}" {% if selected_city == key %}selected{% endif %}>{{ loc.name }}</option>
                    {% endfor %}
                    {% if selected_city == 'gps' %}
                    <option value="gps" selected>📍 GPS ({{ lat }}, {{ lon }})</option>
                    {% endif %}
                </select>
            </div>
            <div class="ctrl-group">
                <label>&nbsp;</label>
                <button type="button" class="gps" onclick="useGPS()">📍 {{ t.use_gps }}</button>
            </div>
            <div class="ctrl-group">
                <label>{{ t.timeframe }}</label>
                <select name="days" onchange="this.form.submit()">
                    <option value="3" {% if days == 3 %}selected{% endif %}>{{ t.tf_72h }}</option>
                    <option value="7" {% if days == 7 %}selected{% endif %}>{{ t.tf_1w }}</option>
                    <option value="14" {% if days == 14 %}selected{% endif %}>{{ t.tf_2w }}</option>
                </select>
            </div>
            <div class="ctrl-group">
                <label>{{ t.lang }}</label>
                <select name="lang" onchange="this.form.submit()">
                    <option value="de" {% if lang == 'de' %}selected{% endif %}>Deutsch (DE)</option>
                    <option value="en" {% if lang == 'en' %}selected{% endif %}>English (EN)</option>
                    <option value="pl" {% if lang == 'pl' %}selected{% endif %}>Polski (PL)</option>
                    <option value="el" {% if lang == 'el' %}selected{% endif %}>Ελληνικά (EL)</option>
                </select>
            </div>
            <input type="hidden" name="lat" id="latInput" value="{{ raw_lat }}">
            <input type="hidden" name="lon" id="lonInput" value="{{ raw_lon }}">
            <input type="hidden" name="tz" id="tzInput" value="{{ raw_tz }}">
            <div class="ctrl-group">
                <label>&nbsp;</label>
                <button type="submit" class="primary">{{ t.apply }}</button>
            </div>
        </form>

        {% if best_passes %}
        <h2>⭐ {{ t.best_passes }} <span class="meta">({{ t.best_hint }})</span></h2>
        <div class="best-grid">
            {% for p in best_passes %}
            <div class="best-item">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <strong>{{ p.date }} {{ p.vis_icon }}</strong>
                    <span class="badge {{ p.badge_class }}">{{ t[p.status_key] }}</span>
                </div>
                <div style="font-size:1.1rem; margin:6px 0; color:#38bdf8;">
                    {{ p.tca }} <span style="font-size:0.84rem; color:#cbd5e1;">({{ p.max_el }}°)</span>
                </div>
                <div class="meta">
                    {{ p.path }} · {{ p.duration }} min<br>
                    {% if p.weather %}🌡️ {{ p.weather.temp }}°C · 🌧️ {{ p.weather.rain_prob }}%{% else %}{{ t.no_data }}{% endif %}
                </div>
            </div>
            {% endfor %}
        </div>
        {% endif %}

        <div class="grid">
            <div class="card">
                <h2>📡 {{ status.columbus.label }}</h2>
                <span class="badge {{ status.columbus.cls }}">{{ status.columbus.state }}</span>
                <p>{{ status.columbus.detail }}</p>
                <a href="https://www.ariss.org/current-status-of-iss-stations.html" target="_blank">{{ t.ariss_status_link }}</a>
            </div>
            <div class="card">
                <h2>📻 {{ status.zvezda.label }}</h2>
                <span class="badge {{ status.zvezda.cls }}">{{ status.zvezda.state }}</span>
                <p>{{ status.zvezda.detail }}</p>
                <a href="https://www.ariss.org/current-status-of-iss-stations.html" target="_blank">{{ t.ariss_status_link }}</a>
            </div>
            <div class="card {{ 'highlight' if sstv.active_or_upcoming else '' }}">
                <h2>🖼️ {{ t.sstv_missions }}</h2>
                {% if sstv.active_or_upcoming %}
                    <span class="badge badge-good">{{ t.event_detected }}</span>
                    <p><strong>{{ sstv.title }}</strong><br>
                    {{ t.freq }}: <strong>{{ sstv.frequency }}</strong> | {{ t.mode }}: <strong>{{ sstv.mode }}</strong></p>
                {% else %}
                    <span class="badge badge-low">{{ t.no_sstv }}</span>
                    <p>{{ t.no_sstv_desc }}</p>
                {% endif %}
                <a href="https://www.ariss.org/upcoming-sstv-events.html" target="_blank">{{ t.ariss_sstv_link }}</a>
            </div>
        </div>

        <h2>📶 {% if sstv.active_or_upcoming %}{{ t.services_title_more }}{% else %}{{ t.services_title_curr }}{% endif %}</h2>
        <div class="table-wrap">
            <table>
                <thead>
                    <tr>
                        <th>{{ t.th_service }}</th>
                        <th>{{ t.th_down }}</th>
                        <th>{{ t.th_up }}</th>
                        <th>{{ t.th_note }}</th>
                    </tr>
                </thead>
                <tbody>
                    {% for s in services %}
                    <tr>
                        <td><strong>{{ s.name }}</strong></td>
                        <td>{{ s.down }}</td>
                        <td>{{ s.up }}</td>
                        <td>{{ s.note }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>

        <h2>🌍 {{ t.passes_title }} ({{ days }}d)</h2>
        {% if passes %}
        <div class="table-wrap">
            <table>
                <thead>
                    <tr>
                        <th>{{ t.th_date }}</th>
                        <th>{{ t.th_time }}</th>
                        <th>{{ t.th_el }}</th>
                        <th>{{ t.th_radar }}</th>
                        <th>{{ t.th_doppler }}</th>
                        <th>{{ t.th_weather }}</th>
                        <th>{{ t.th_rating }}</th>
                        <th>{{ t.th_cal }}</th>
                    </tr>
                </thead>
                <tbody>
                    {% for p in passes %}
                    <tr>
                        <td><strong>{{ p.date }}</strong><br><span class="meta">{{ p.duration }} min</span></td>
                        <td style="font-variant-numeric:tabular-nums;">{{ p.aos }}<br><strong>{{ p.tca }}</strong><br><span class="meta">{{ p.los }}</span></td>
                        <td><strong>{{ p.max_el }}°</strong><br><span class="meta">{{ p.vis_icon }} {{ t[p.vis_key] }}</span></td>
                        <td style="text-align:center;">
                            <svg width="48" height="48" viewBox="0 0 48 48">
                                <circle cx="24" cy="24" r="20" fill="#0f172a" stroke="#475569" stroke-width="1"/>
                                <line x1="24" y1="4" x2="24" y2="44" stroke="#1e293b" stroke-width="1"/>
                                <line x1="4" y1="24" x2="44" y2="24" stroke="#1e293b" stroke-width="1"/>
                                <path d="{{ p.svg_path }}" fill="none" stroke="#38bdf8" stroke-width="2"/>
                                <circle cx="{{ p.x1 }}" cy="{{ p.y1 }}" r="2" fill="#94a3b8"/>
                                <circle cx="{{ p.x3 }}" cy="{{ p.y3 }}" r="2" fill="#f87171"/>
                            </svg><br><span class="meta">{{ p.path }}</span>
                        </td>
                        <td class="doppler-cell">
                            {{ p.aos_freq }} →<br><strong>{{ p.tca_freq }}</strong> →<br>{{ p.los_freq }} MHz
                        </td>
                        <td class="weather-cell">
                            {% if p.weather %}
                                🌡️ {{ p.weather.temp }}°C · 🌧️ {{ p.weather.rain_prob }}%<br>
                                💨 {{ p.weather.wind }} km/h · ☁️ {{ p.weather.clouds }}%
                            {% else %}{{ t.no_data }}{% endif %}
                        </td>
                        <td><span class="badge {{ p.badge_class }}">{{ t[p.status_key] }}</span></td>
                        <td><a class="ics-btn" title="Download .ics" href="/ics?start={{ p.aos_ics }}&end={{ p.los_ics }}&summary=ISS%20Pass%20({{ p.max_el }}deg)&desc=TCA:%20{{ p.tca }}%20Freq:%20{{ p.tca_freq }}MHz">📅</a></td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        {% else %}
        <div class="empty">{{ t.empty }}</div>
        {% endif %}
    </div>

    <script>
        function clearGps() {
            document.getElementById("latInput").value = "";
            document.getElementById("lonInput").value = "";
            document.getElementById("tzInput").value = "";
            document.getElementById("filterForm").submit();
        }
        function useGPS() {
            if (!navigator.geolocation) {
                alert("{{ t.gps_error }}");
                return;
            }
            navigator.geolocation.getCurrentPosition(
                function(pos) {
                    document.getElementById("latInput").value = pos.coords.latitude.toFixed(4);
                    document.getElementById("lonInput").value = pos.coords.longitude.toFixed(4);
                    document.getElementById("tzInput").value = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
                    let sel = document.getElementById("citySelect");
                    sel.value = "gps";
                    document.getElementById("filterForm").submit();
                },
                function() { alert("{{ t.gps_error }}"); }
            );
        }

        {% if passes %}
        const nextAos = new Date("{{ passes[0].aos_iso }}").getTime();
        const nextLos = new Date("{{ passes[0].los_iso }}").getTime();
        function updateCountdown() {
            const now = Date.now();
            const el = document.getElementById("countdown");
            if (!el) return;
            if (now >= nextAos && now <= nextLos) {
                el.textContent = "{{ t.pass_live }}";
                return;
            }
            const diff = Math.max(0, nextAos - now);
            const hrs = Math.floor(diff / 3600000);
            const mins = Math.floor((diff % 3600000) / 60000);
            const secs = Math.floor((diff % 60000) / 1000);
            el.textContent = String(hrs).padStart(2, "0") + ":" + String(mins).padStart(2, "0") + ":" + String(secs).padStart(2, "0");
        }
        updateCountdown();
        setInterval(updateCountdown, 1000);
        {% endif %}
    </script>
</body>
</html>
"""


@app.route("/ics")
def download_ics():
    start = request.args.get("start", "")
    end = request.args.get("end", "")
    summary = request.args.get("summary", "ISS Pass")
    desc = request.args.get("desc", "")
    ics = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//ISS SSTV Tracker//EN\r\n"
        "BEGIN:VEVENT\r\n"
        f"DTSTART:{start}\r\n"
        f"DTEND:{end}\r\n"
        f"SUMMARY:{summary}\r\n"
        f"DESCRIPTION:{desc}\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    return Response(
        ics,
        mimetype="text/calendar",
        headers={"Content-Disposition": "attachment; filename=iss-pass.ics"},
    )


@app.route("/")
def index():
    lang = request.args.get("lang", "de")
    if lang not in TRANSLATIONS:
        lang = "de"
    t = TRANSLATIONS[lang]

    try:
        days = int(request.args.get("days", "3"))
    except ValueError:
        days = 3
    if days not in (3, 7, 14):
        days = 3

    city = request.args.get("city", "berlin")
    raw_lat = request.args.get("lat", "").strip()
    raw_lon = request.args.get("lon", "").strip()
    raw_tz = request.args.get("tz", "").strip()

    if raw_lat and raw_lon:
        try:
            lat = float(raw_lat)
            lon = float(raw_lon)
            tz_name = raw_tz if raw_tz else DEFAULT_TZ
            loc_label = "GPS"
            selected_city = "gps"
        except ValueError:
            loc = PRESET_LOCATIONS["berlin"]
            lat, lon, tz_name, loc_label, selected_city = loc["lat"], loc["lon"], loc["tz"], loc["name"], "berlin"
            raw_lat, raw_lon, raw_tz = "", "", ""
    elif city in PRESET_LOCATIONS:
        loc = PRESET_LOCATIONS[city]
        lat, lon, tz_name, loc_label, selected_city = loc["lat"], loc["lon"], loc["tz"], loc["name"], city
        raw_lat, raw_lon, raw_tz = "", "", ""
    else:
        lat, lon, tz_name, loc_label, selected_city = DEFAULT_LAT, DEFAULT_LON, DEFAULT_TZ, "Berlin, DE", "berlin"
        raw_lat, raw_lon, raw_tz = "", "", ""

    status, sstv = get_ariss_status()
    base_freq = sstv.get("base_freq_mhz", 437.800) if sstv.get("active_or_upcoming") else 437.800
    passes = calculate_passes(lat, lon, tz_name, days, DEFAULT_MIN_EL, base_freq)
    best_passes = sorted(passes, key=lambda x: x["score"], reverse=True)[:4]

    return render_template_string(
        HTML_TEMPLATE,
        passes=passes,
        best_passes=best_passes,
        status=status,
        sstv=sstv,
        services=REGULAR_SERVICES,
        presets=PRESET_LOCATIONS,
        selected_city=selected_city,
        loc_label=loc_label,
        lat=round(lat, 4),
        lon=round(lon, 4),
        raw_lat=raw_lat,
        raw_lon=raw_lon,
        raw_tz=raw_tz,
        min_el=int(DEFAULT_MIN_EL),
        tz=tz_name,
        days=days,
        lang=lang,
        t=t,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
