"""
main.py  —  API FastAPI · Businho

Deploy local:
    cd api && uvicorn main:app --host 0.0.0.0 --port 8000

Deploy Render: configurado via render.yaml (porta definida pela var $PORT).
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from busca import carregar_dados, buscar as _buscar

_dados: dict = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    _dados.update(carregar_dados())
    yield
    _dados.clear()

app = FastAPI(
    title="Businho",
    description="Linhas de ônibus entre dois endereços em São Paulo",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)

class BuscarRequest(BaseModel):
    partida: str = Field(..., example="Av. Paulista, 1000")
    chegada: str = Field(..., example="R. Augusta, 500")
    raio:    float = Field(150.0, ge=50, le=500)

@app.post("/api/buscar")
async def buscar(req: BuscarRequest):
    if not _dados:
        raise HTTPException(503, "Servidor ainda inicializando.")
    try:
        return _buscar(req.partida, req.chegada, req.raio, _dados)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(500, f"Erro interno: {e}")

WWW = Path(__file__).parent.parent / "www"
if WWW.exists():
    app.mount("/", StaticFiles(directory=str(WWW), html=True), name="pwa")
