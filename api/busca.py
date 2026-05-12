"""
busca.py  —  Lógica de consulta via SQLite (sem pandas).
"""

import math
import os
import sqlite3
import time
from pathlib import Path

import requests

VEL_ONIBUS_KMH   = 30.0
VEL_PEDESTRE_KMH =  3.0

# DB dentro do próprio projeto (compatível local e Render)
_default_db = Path(__file__).parent.parent / "gtfs_sptrans" / "gtfs.db"
DB_PATH = Path(os.environ.get("DB_PATH", str(_default_db)))


# ── Geometria ────────────────────────────────────────────────────────────────

def haversine_metros(lat1, lon1, lat2, lon2) -> float:
    R = 6_371_000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi    = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ── Geocodificação ───────────────────────────────────────────────────────────

def geocodificar(endereco: str) -> dict:
    """Retorna {display_name, lat, lon}. Lança ValueError se não encontrar."""
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": f"{endereco}, São Paulo, SP, Brasil",
              "format": "json", "limit": 1, "countrycodes": "br"}
    headers = {"User-Agent": "businho/1.0 (wiseclaude3@wisehouse.com.br)"}
    resp = requests.get(url, params=params, headers=headers, timeout=10)
    resp.raise_for_status()
    res = resp.json()
    if not res:
        raise ValueError(f"Endereço não encontrado: '{endereco}'")
    return {"display_name": res[0]["display_name"],
            "lat": float(res[0]["lat"]),
            "lon": float(res[0]["lon"])}


# ── Inicialização ────────────────────────────────────────────────────────────

def carregar_dados() -> dict:
    """Verifica o banco SQLite e retorna o caminho. Startup instantâneo."""
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Banco SQLite não encontrado: {DB_PATH}\n"
            "Execute primeiro:  python importar_gtfs.py"
        )
    tamanho_mb = DB_PATH.stat().st_size / 1_048_576
    print(f"[DB] {DB_PATH.name}  ({tamanho_mb:.0f} MB)")
    return {"db_path": str(DB_PATH)}


# ── Consultas ────────────────────────────────────────────────────────────────

def paradas_proximas(lat: float, lon: float, raio: float,
                     conn: sqlite3.Connection) -> list[dict]:
    dlat = raio / 111_000
    dlon = raio / (111_000 * math.cos(math.radians(lat)))
    rows = conn.execute("""
        SELECT stop_id, stop_name, stop_lat, stop_lon
        FROM stops
        WHERE stop_lat BETWEEN ? AND ?
          AND stop_lon BETWEEN ? AND ?
    """, (lat - dlat, lat + dlat, lon - dlon, lon + dlon)).fetchall()

    resultado = []
    for stop_id, stop_name, slat, slon in rows:
        d = haversine_metros(lat, lon, slat, slon)
        if d <= raio:
            resultado.append({"stop_id": stop_id, "stop_name": stop_name,
                               "stop_lat": slat, "stop_lon": slon,
                               "distancia_m": d})
    return sorted(resultado, key=lambda x: x["distancia_m"])


def linhas_em_parada(stop_id: str,
                     conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("""
        SELECT DISTINCT
            r.route_id,
            r.route_short_name,
            r.route_long_name,
            UPPER(TRIM(COALESCE(t.trip_headsign, '—'))) AS sentido
        FROM stop_times st
        JOIN trips  t ON st.trip_id  = t.trip_id
        JOIN routes r ON t.route_id  = r.route_id
        WHERE st.stop_id = ?
        ORDER BY r.route_short_name, sentido
    """, (stop_id,)).fetchall()
    return [{"route_id": r[0], "route_short_name": r[1],
             "route_long_name": r[2], "sentido": r[3]} for r in rows]


def chegada_mais_proxima(route_id: str, sentido: str,
                         lat_dest: float, lon_dest: float,
                         conn: sqlite3.Connection
                         ) -> tuple[str | None, str | None, float | None]:
    rows = conn.execute("""
        SELECT DISTINCT s.stop_id, s.stop_name, s.stop_lat, s.stop_lon
        FROM stop_times st
        JOIN trips  t ON st.trip_id = t.trip_id
        JOIN stops  s ON st.stop_id = s.stop_id
        WHERE t.route_id = ?
          AND UPPER(TRIM(COALESCE(t.trip_headsign, ''))) = ?
    """, (route_id, sentido)).fetchall()

    if not rows:
        return None, None, None
    melhor = min(rows, key=lambda r: haversine_metros(lat_dest, lon_dest, r[2], r[3]))
    dist   = haversine_metros(lat_dest, lon_dest, melhor[2], melhor[3])
    return melhor[0], melhor[1], dist


def distancia_percurso(route_id: str, sentido: str,
                       sid_embarque: str, sid_desembarque: str,
                       conn: sqlite3.Connection,
                       max_tentativas: int = 20) -> float | None:
    trips = conn.execute("""
        SELECT trip_id FROM trips
        WHERE route_id = ?
          AND UPPER(TRIM(COALESCE(trip_headsign, ''))) = ?
        LIMIT ?
    """, (route_id, sentido, max_tentativas)).fetchall()

    for (trip_id,) in trips:
        seq = conn.execute("""
            SELECT st.stop_id, s.stop_lat, s.stop_lon
            FROM stop_times st
            JOIN stops s ON st.stop_id = s.stop_id
            WHERE st.trip_id = ?
            ORDER BY st.stop_sequence
        """, (trip_id,)).fetchall()

        ids = [r[0] for r in seq]
        if sid_embarque not in ids or sid_desembarque not in ids:
            continue
        pe  = ids.index(sid_embarque)
        pde = ids.index(sid_desembarque)
        if pe >= pde:
            continue
        segmento = seq[pe: pde + 1]
        return sum(
            haversine_metros(segmento[i][1], segmento[i][2],
                             segmento[i+1][1], segmento[i+1][2])
            for i in range(len(segmento) - 1)
        )
    return None


def tempo_total_min(dist_bus_m: float, dist_ape_m: float) -> float:
    return (dist_bus_m / 1000 / VEL_ONIBUS_KMH
            + dist_ape_m / 1000 / VEL_PEDESTRE_KMH) * 60


# ── Ponto de entrada para o endpoint ─────────────────────────────────────────

def buscar(partida: str, chegada: str, raio: float, dados: dict) -> dict:
    geo_p = geocodificar(partida)
    time.sleep(1)
    geo_c = geocodificar(chegada)

    conn = sqlite3.connect(dados["db_path"])
    conn.execute("PRAGMA query_only = ON")

    try:
        proximas = paradas_proximas(geo_p["lat"], geo_p["lon"], raio, conn)
        if not proximas:
            return {"partida": geo_p, "chegada": geo_c, "paradas": [],
                    "aviso": f"Nenhuma parada em até {raio:.0f}m da partida."}

        paradas_result = []
        for parada in proximas:
            sid    = parada["stop_id"]
            linhas = linhas_em_parada(sid, conn)
            linhas_result = []
            for l in linhas:
                sid_des, nome_des, dist_ape = chegada_mais_proxima(
                    l["route_id"], l["sentido"],
                    geo_c["lat"], geo_c["lon"], conn
                )
                if sid_des is None:
                    continue
                dist_bus = distancia_percurso(
                    l["route_id"], l["sentido"], sid, sid_des, conn
                )
                if dist_bus is None:
                    continue
                linhas_result.append({
                    "linha":       l["route_short_name"],
                    "descricao":   l["route_long_name"],
                    "sentido":     l["sentido"],
                    "desembarque": nome_des,
                    "dist_ape_m":  round(dist_ape),
                    "percurso_m":  round(dist_bus),
                    "tempo_min":   round(tempo_total_min(dist_bus, dist_ape)),
                })
            if linhas_result:
                paradas_result.append({
                    "stop_id":     sid,
                    "nome":        parada["stop_name"],
                    "distancia_m": round(parada["distancia_m"]),
                    "linhas":      linhas_result,
                })
    finally:
        conn.close()

    return {"partida": geo_p, "chegada": geo_c, "paradas": paradas_result}
