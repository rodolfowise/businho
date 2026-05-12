#!/usr/bin/env python3
"""
importar_gtfs.py  —  Gera o banco SQLite a partir dos arquivos CSV do GTFS.
Execute UMA VEZ localmente antes de commitar o gtfs.db no repositório.

Uso:
    cd businho
    python importar_gtfs.py

Variáveis de ambiente (opcionais):
    GTFS_CSV_DIR  — pasta com os arquivos .txt  (padrão: ../ponto de onibus/gtfs_sptrans/)
    DB_PATH       — caminho de saída do .db      (padrão: ./gtfs_sptrans/gtfs.db)
"""

import csv
import os
import sqlite3
import time
from pathlib import Path

_csv_default = Path(__file__).parent.parent / "ponto de onibus" / "gtfs_sptrans"
GTFS_CSV_DIR = Path(os.environ.get("GTFS_CSV_DIR", str(_csv_default)))

_db_default  = Path(__file__).parent / "gtfs_sptrans" / "gtfs.db"
DB_PATH      = Path(os.environ.get("DB_PATH", str(_db_default)))

SCHEMA = """
CREATE TABLE stops (
    stop_id   TEXT PRIMARY KEY,
    stop_name TEXT,
    stop_lat  REAL,
    stop_lon  REAL
);
CREATE TABLE routes (
    route_id         TEXT PRIMARY KEY,
    route_short_name TEXT,
    route_long_name  TEXT
);
CREATE TABLE trips (
    trip_id       TEXT PRIMARY KEY,
    route_id      TEXT,
    trip_headsign TEXT,
    direction_id  TEXT
);
CREATE TABLE stop_times (
    trip_id       TEXT,
    stop_id       TEXT,
    stop_sequence INTEGER,
    PRIMARY KEY (trip_id, stop_sequence)
);
"""

INDICES = """
CREATE INDEX idx_stops_lat   ON stops(stop_lat);
CREATE INDEX idx_stops_lon   ON stops(stop_lon);
CREATE INDEX idx_trips_route ON trips(route_id, trip_headsign);
CREATE INDEX idx_st_stop_id  ON stop_times(stop_id);
CREATE INDEX idx_st_trip_id  ON stop_times(trip_id);
"""

BATCH = 50_000

def importar_csv(conn, arquivo, tabela, colunas):
    caminho = GTFS_CSV_DIR / arquivo
    if not caminho.exists():
        print(f"  [AVISO] {arquivo} não encontrado — pulando.")
        return 0
    ph  = ", ".join("?" * len(colunas))
    sql = f"INSERT OR IGNORE INTO {tabela} VALUES ({ph})"
    t0  = time.time()
    n   = 0
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        lote = []
        for row in csv.DictReader(f):
            lote.append(tuple(row.get(c, "") for c in colunas))
            if len(lote) >= BATCH:
                conn.executemany(sql, lote); conn.commit()
                n += len(lote); lote = []
                print(f"\r  {arquivo}: {n:,}…", end="", flush=True)
        if lote:
            conn.executemany(sql, lote); conn.commit(); n += len(lote)
    print(f"\r  {arquivo}: {n:,} linhas  ({time.time()-t0:.1f}s)")
    return n

def main():
    print(f"CSV     : {GTFS_CSV_DIR}")
    print(f"Saída   : {DB_PATH}\n")
    if not GTFS_CSV_DIR.exists():
        print("ERRO: pasta de CSVs não encontrada.")
        raise SystemExit(1)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        if input(f"'{DB_PATH.name}' já existe. Recriar? [s/N] ").strip().lower() != "s":
            return
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous  = NORMAL")
    conn.execute("PRAGMA temp_store   = MEMORY")
    conn.executescript(SCHEMA)
    t0 = time.time()
    importar_csv(conn, "stops.txt",      "stops",      ["stop_id","stop_name","stop_lat","stop_lon"])
    importar_csv(conn, "routes.txt",     "routes",     ["route_id","route_short_name","route_long_name"])
    importar_csv(conn, "trips.txt",      "trips",      ["trip_id","route_id","trip_headsign","direction_id"])
    importar_csv(conn, "stop_times.txt", "stop_times", ["trip_id","stop_id","stop_sequence"])
    print("\nCriando índices…", end=" ", flush=True)
    conn.executescript(INDICES)
    conn.close()
    print(f"OK\n\nConcluído em {time.time()-t0:.0f}s")
    print(f"Banco: {DB_PATH}  ({DB_PATH.stat().st_size/1_048_576:.0f} MB)")

if __name__ == "__main__":
    main()
