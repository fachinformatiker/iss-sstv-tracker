# 🛰️ ISS SSTV Tracker & Radio Status

A lightweight, Dockerized web dashboard for tracking International Space Station (ISS) passes, local weather forecasts, live ARISS station status, and upcoming SSTV events.

🌐 **Live Demo:** https://iss.016969.xyz

## ✨ Features
- **Pass Predictions:** Calculates upcoming ISS passes using live CelesTrak TLE data (`72 hours`, `1 week`, or `2 weeks`).
- **Live Countdown:** Real-time JavaScript countdown banner to the next upcoming pass.
- **Doppler Shift Correction:** Calculates radial velocity to display shifted receive frequencies at AOS, TCA, and LOS.
- **SVG Polar Radar:** Compact sky-path visualization for each pass directly in the table.
- **Local Weather Integration:** Hourly weather forecasts (temperature, rain probability, wind, cloud cover) via Open-Meteo (no API key required).
- **Best Passes Ranking:** Automatically highlights the top upcoming passes based on high elevation and low rain risk.
- **ARISS Live Status & SSTV Check:** Scrapes the official ARISS station status (`NA1SS` / `RS0ISS`) and upcoming SSTV events, with fallback display of regular ISS radio services.
- **Calendar Export (`.ics`):** One-click `.ics` download for every pass.
- **Locations & GPS:** Preset cities (Berlin, Warsaw, Paphos, London, New York, Fort St. John, Anchorage, Tokyo) plus browser GPS geolocation.
- **Multi-Language UI:** Supports German (DE), English (EN), Polish (PL), and Greek (EL).
- **Production-Ready:** Served with Gunicorn inside a slim Python 3.12 Docker container (multi-arch: `amd64` & `arm64`).

## 🚀 Quick Start (Docker Hub)

### Option 1: Docker Run (Fastest)
```bash
docker run -d \
  --name iss-sstv-tracker \
  --restart unless-stopped \
  -p 5000:5000 \
  -e LAT=52.5200 \
  -e LON=13.4050 \
  -e MIN_ELEVATION=15 \
  -e TZ=Europe/Berlin \
  -v $(pwd)/data:/app/data \
  <YOUR-DOCKERHUB-USERNAME>/iss-sstv-tracker:latest
```

### Option 2: Docker Compose
Save this as `docker-compose.yml` and run `docker compose up -d`:

```yaml
services:
  iss-tracker:
    image: <YOUR-DOCKERHUB-USERNAME>/iss-sstv-tracker:latest
    container_name: iss-sstv-tracker
    restart: unless-stopped
    ports:
      - "5000:5000"
    environment:
      - LAT=52.5200
      - LON=13.4050
      - MIN_ELEVATION=15
      - TZ=Europe/Berlin
    volumes:
      - ./data:/app/data
```

### Option 3: Build from Source
```bash
git clone [https://github.com/](https://github.com/)<DEIN-USERNAME>/iss-sstv-tracker.git
cd iss-sstv-tracker
docker compose up -d --build
```

The dashboard will be available at `http://localhost:5000`.

> **Note on GPS:** Modern browsers require HTTPS (or `localhost`) for the Geolocation API to work.

## ⚙️ Environment Variables

You can customize defaults in `docker-compose.yml` or via `-e` flags:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `LAT` | `52.5200` | Default observer latitude |
| `LON` | `13.4050` | Default observer longitude |
| `MIN_ELEVATION` | `15` | Minimum pass elevation in degrees |
| `TZ` | `Europe/Berlin` | Default timezone |

## 📄 Data Sources
- Orbital elements (TLE): [CelesTrak](https://celestrak.org/)
- Weather forecast: [Open-Meteo](https://open-meteo.com/)
- Radio & SSTV status: [ARISS](https://www.ariss.org/)

## 📜 License
This project is licensed under the MIT License – see the [LICENSE](LICENSE) file for details.
