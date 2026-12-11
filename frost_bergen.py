import urllib.request
import urllib.parse
import json
import base64
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Miljøvariabelen FROST_CLIENT_ID brukes hvis den finnes
CLIENT_ID = os.environ.get("FROST_CLIENT_ID", "Sett inn ID her")
STASJONER = {"SN50500", "SN50540", "SN50539"}
CACHE = {}  # stasjon -> (tidspunkt, resultat)

def hent_stasjon(station_id):
    elements = "air_temperature,wind_speed,max(wind_speed_of_gust PT1H),relative_humidity,sum(precipitation_amount PT1H)"
    params = urllib.parse.urlencode({
        "sources": station_id,
        "referencetime": "latest",
        "elements": elements
    })
    domain = ".".join(["frost", "met", "no"])
    url = f"https://{domain}/observations/v0.jsonld?{params}"

    auth_str = base64.b64encode(f"{CLIENT_ID}:".encode("utf-8")).decode("utf-8")
    req = urllib.request.Request(url, headers={
        "Authorization": f"Basic {auth_str}",
        "User-Agent": "MinBergenVaerApp/1.0"
    })

    with urllib.request.urlopen(req, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))
        # Frost kan fordele elementene på flere tidspunkt: ta nyeste verdi av hver
        rader = sorted(data["data"], key=lambda r: r["referenceTime"], reverse=True)
        obs = {}
        for rad in rader:
            for item in rad["observations"]:
                obs.setdefault(item["elementId"], item["value"])
        return {
            "time": rader[0]["referenceTime"],
            "temp": obs.get("air_temperature"),
            "wind": obs.get("wind_speed"),
            "gust": obs.get("max(wind_speed_of_gust PT1H)"),
            "rain": obs.get("sum(precipitation_amount PT1H)"),
            "humidity": obs.get("relative_humidity")
        }

class FrostHandler(BaseHTTPRequestHandler):
    def svar(self, status, innhold):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(innhold).encode("utf-8"))

    def do_GET(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        station = query.get("station", ["SN50500"])[0]
        if station not in STASJONER:
            return self.svar(400, {"error": "Ukjent stasjon"})
        tid, resultat = CACHE.get(station, (0, None))
        try:
            if time.time() - tid > 300:
                resultat = hent_stasjon(station)
                CACHE[station] = (time.time(), resultat)
            self.svar(200, resultat)
        except Exception as e:
            print("Feil:", e)
            self.svar(502, {"error": str(e)})

if __name__ == "__main__":
    # Skytjenester som Render setter PORT og krever 0.0.0.0
    port = int(os.environ.get("PORT", 5000))
    host = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"
    print(f"Frost-server kjører på port {port}. La dette vinduet stå åpent.")
    ThreadingHTTPServer((host, port), FrostHandler).serve_forever()
