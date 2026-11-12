"""Consulta de destinos usando fontes públicas e gratuitas.

- Localização: Nominatim (OpenStreetMap)
- Hotéis e pontos turísticos: Overpass (OpenStreetMap)
- Preços de voo, ônibus e hotel: não existe mais uma API gratuita para isso
  (a Amadeus Self-Service foi desativada em julho de 2026). Em vez de mostrar
  dados inventados como reais, o app gera links de comparação já preenchidos.
"""
import os
import time
import unicodedata
from datetime import timedelta
from math import asin, cos, radians, sin, sqrt
from urllib.parse import quote_plus, urlencode

import requests

TIMEOUT = min(max(int(os.getenv("REQUEST_TIMEOUT", "4")), 2), 8)
USER_AGENT = "TravelMonitor/5.0 (projeto educacional; https://github.com/EnzoCoutinh0)"

OVERPASS_URLS = [
    os.getenv("OVERPASS_URL", "https://overpass-api.de/api/interpreter"),
    "https://overpass.private.coffee/api/interpreter",
]
CACHE_TTL = 30 * 60
_overpass_cache: dict = {}
_geocode_cache: dict = {}

# Coordenadas das cidades mais usadas: evitam uma consulta externa a cada pesquisa.
CITY_COORDS = {
    "vitoria": (-20.3155, -40.3128), "vila velha": (-20.3297, -40.2925), "serra": (-20.1286, -40.3076),
    "cariacica": (-20.2639, -40.4169), "guarapari": (-20.6736, -40.4978), "sao paulo": (-23.5505, -46.6333),
    "campinas": (-22.9099, -47.0626), "rio de janeiro": (-22.9068, -43.1729), "belo horizonte": (-19.9167, -43.9345),
    "brasilia": (-15.7939, -47.8828), "curitiba": (-25.4284, -49.2733), "porto alegre": (-30.0346, -51.2177),
    "florianopolis": (-27.5954, -48.5480), "recife": (-8.0476, -34.8770), "salvador": (-12.9777, -38.5016),
    "fortaleza": (-3.7319, -38.5267), "manaus": (-3.1190, -60.0217), "belem": (-1.4558, -48.4902),
    "goiania": (-16.6869, -49.2648), "cuiaba": (-15.6014, -56.0979), "campo grande": (-20.4697, -54.6201),
    "natal": (-5.7945, -35.2110), "joao pessoa": (-7.1195, -34.8450), "maceio": (-9.6658, -35.7350),
    "gramado": (-29.3746, -50.8764), "foz do iguacu": (-25.5163, -54.5854), "bonito": (-21.1261, -56.4836),
    "boa vista": (2.8235, -60.6758),
}


def normalize_text(value) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(value).lower()) if unicodedata.category(c) != "Mn")


def _cache_key(place: str) -> str:
    return " ".join(normalize_text(place).split())


def geocode(place: str):
    """Retorna {"lat", "lon", "display_name"} ou None. Procura primeiro no
    Brasil e, se não achar, no mundo todo (para os destinos internacionais)."""
    place = (place or "").strip()
    if not place:
        return None
    key = _cache_key(place)
    if key in _geocode_cache:
        return _geocode_cache[key]

    city = key.split(",")[0].strip()
    if city in CITY_COORDS:
        lat, lon = CITY_COORDS[city]
        result = {"lat": lat, "lon": lon, "display_name": place}
        _geocode_cache[key] = result
        return result

    for extra in ({"countrycodes": "br"}, {}):
        try:
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": place, "format": "jsonv2", "limit": 1, "accept-language": "pt-BR", **extra},
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT,
            )
            r.raise_for_status()
            data = r.json()
        except (requests.RequestException, ValueError):
            return None
        if data:
            item = data[0]
            try:
                result = {"lat": float(item["lat"]), "lon": float(item["lon"]),
                          "display_name": item.get("display_name", place)}
            except (KeyError, TypeError, ValueError):
                return None
            _geocode_cache[key] = result
            return result
    return None


def haversine(lat1, lon1, lat2, lon2) -> float:
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))


def _overpass_request(url: str, query: str):
    try:
        r = requests.post(url, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT + 4)
        r.raise_for_status()
        elements = r.json().get("elements", [])
        return elements if isinstance(elements, list) else []
    except (requests.RequestException, ValueError, AttributeError):
        return None


def overpass(lat: float, lon: float) -> list:
    """Hotéis, atrações e parques num raio de 8 km (com cache de 30 min)."""
    key = (round(float(lat), 3), round(float(lon), 3))
    cached = _overpass_cache.get(key)
    if cached and time.time() - cached[0] < CACHE_TTL:
        return cached[1]
    query = (
        "[out:json][timeout:10];("
        f'nwr["tourism"~"^(hotel|hostel|guest_house|attraction|museum|gallery|theme_park|zoo|viewpoint|aquarium)$"](around:8000,{lat},{lon});'
        f'nwr["historic"~"^(monument|memorial|castle|ruins|archaeological_site)$"](around:8000,{lat},{lon});'
        f'nwr["leisure"="park"]["name"](around:8000,{lat},{lon});'
        ");out center tags 300;"
    )
    for url in OVERPASS_URLS:  # uma instância por vez, sem sobrecarregar servidores públicos
        result = _overpass_request(url, query)
        if result is not None:
            _overpass_cache[key] = (time.time(), result)
            return result
    return []


TYPE_LABELS = {
    "hotel": "Hotel", "hostel": "Hostel", "guest_house": "Pousada", "attraction": "Atração",
    "museum": "Museu", "gallery": "Galeria", "theme_park": "Parque temático", "zoo": "Zoológico",
    "viewpoint": "Mirante", "aquarium": "Aquário", "monument": "Monumento", "memorial": "Memorial",
    "castle": "Castelo", "ruins": "Ruínas", "archaeological_site": "Sítio arqueológico", "park": "Parque",
}


def normalize_places(elements, lat, lon, limit=30) -> list:
    out, seen = [], set()
    for e in elements:
        tags = e.get("tags") or {}
        name = (tags.get("name") or "").strip()
        if not name or name.casefold() in seen:
            continue
        center = e.get("center") or {}
        plat, plon = e.get("lat", center.get("lat")), e.get("lon", center.get("lon"))
        if plat is None or plon is None:
            continue
        seen.add(name.casefold())
        raw = tags.get("stars")
        try:
            stars = float(str(raw).replace(",", ".")) if raw else None
        except ValueError:
            stars = None
        kind = tags.get("tourism") or tags.get("historic") or tags.get("leisure") or "local"
        out.append({
            "name": name,
            "rating": stars if stars is not None and 0 < stars <= 5 else None,
            "lat": plat, "lon": plon,
            "distance_km": round(haversine(lat, lon, plat, plon), 1),
            "type": TYPE_LABELS.get(kind, kind.replace("_", " ").capitalize()),
            "website": tags.get("website") if str(tags.get("website", "")).startswith(("http://", "https://")) else None,
        })
    return sorted(out, key=lambda x: x["distance_km"])[:limit]


def compare_links(origem: str, destino: str, data_ida, noites: int) -> dict:
    """Links de busca já preenchidos nos sites onde os preços reais estão."""
    checkout = data_ida + timedelta(days=max(1, noites))
    cidade = destino.split(",")[0].strip()
    voo = f"Voos de {origem} para {destino} em {data_ida.isoformat()}"
    return {
        "voos": "https://www.google.com/travel/flights?" + urlencode({"q": voo, "hl": "pt-BR", "curr": "BRL"}),
        "onibus": "https://www.google.com/search?q=" + quote_plus(
            f"passagem de ônibus {origem} para {destino} {data_ida.strftime('%d/%m/%Y')}"),
        "hoteis": "https://www.booking.com/searchresults.pt-br.html?" + urlencode({
            "ss": destino, "checkin": data_ida.isoformat(), "checkout": checkout.isoformat(),
            "group_adults": 2, "no_rooms": 1, "selected_currency": "BRL",
        }),
        "passeios": "https://www.google.com/search?q=" + quote_plus(f"o que fazer em {cidade}"),
    }


def search_trip(origem: str, destino: str, data_ida, noites: int = 1) -> dict:
    dest = geocode(destino)
    if not dest:
        raise ValueError("Não foi possível localizar o destino informado.")
    elements = overpass(dest["lat"], dest["lon"])

    hotel_types = {"hotel", "hostel", "guest_house"}
    hotels = [e for e in elements if (e.get("tags") or {}).get("tourism") in hotel_types]
    sights = [e for e in elements if (e.get("tags") or {}).get("tourism") not in hotel_types]
    hotels = normalize_places(hotels, dest["lat"], dest["lon"], 40)
    sights = normalize_places(sights, dest["lat"], dest["lon"], 50)

    links = compare_links(origem, destino, data_ida, noites)
    return {
        "origin": {"query": origem},
        "destination": dest,
        "hotels": hotels,
        "hotel_message": None if hotels else "O OpenStreetMap não tem hotéis cadastrados perto desse destino.",
        "attractions": sights,
        "activity_message": None if sights else "O OpenStreetMap não tem pontos turísticos cadastrados perto desse destino.",
        "flights": [],
        "flight_message": "Preços de voo mudam a todo momento. Compare no Google Voos com a busca já preenchida.",
        "buses": [],
        "bus_message": "Compare horários e preços de ônibus com a busca já preenchida.",
        "links": links,
        "data_sources": {"demo": False, "osm": bool(elements)},
    }
