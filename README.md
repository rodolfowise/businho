# Businho

PWA + API FastAPI para consultar linhas de ônibus entre dois endereços em São Paulo.
Hospedado no Render · dados GTFS SPTrans · geocodificação via Nominatim.

---

## Estrutura

```
businho/
├── api/
│   ├── main.py
│   ├── busca.py
│   └── requirements.txt
├── www/               ← PWA (servido pelo FastAPI)
├── gtfs_sptrans/
│   └── gtfs.db        ← banco SQLite commitado no repositório
├── importar_gtfs.py   ← roda localmente para (re)gerar o .db
├── render.yaml        ← configuração de deploy
├── .gitignore
└── README.md
```

---

## Setup local (primeira vez)

### 1. Gerar o banco SQLite

```
cd businho
python importar_gtfs.py
```

Lê os CSVs de `../ponto de onibus/gtfs_sptrans/` e gera `gtfs_sptrans/gtfs.db`.

### 2. Instalar dependências

```
pip install -r api/requirements.txt
```

### 3. Subir o servidor

```
cd api
uvicorn main:app --host 0.0.0.0 --port 8000
```

Acesse em `http://localhost:8000`.

---

## Deploy no Render

### 1. Criar o repositório GitHub

```bash
cd businho
git init
git add .
git commit -m "first commit"
git branch -M main
git remote add origin https://github.com/<seu-usuario>/businho.git
git push -u origin main
```

> O `.db` é commitado porque tem menos de 100 MB.
> Os arquivos `.txt` do GTFS são ignorados pelo `.gitignore`.

### 2. Criar o serviço no Render

1. Acesse [render.com](https://render.com) e faça login com o GitHub
2. Clique em **New → Web Service**
3. Selecione o repositório **businho**
4. O Render detecta o `render.yaml` automaticamente — confirme as configurações:
   - **Build Command:** `pip install -r api/requirements.txt`
   - **Start Command:** `cd api && uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Plan:** Free
5. Clique em **Create Web Service**

O deploy leva 2–3 minutos. Ao final você recebe uma URL pública como:

    https://businho.onrender.com

### 3. Atualizar o deploy

Qualquer `git push` para `main` dispara um novo deploy automaticamente.

---

## Notas

- **Free tier do Render:** a instância "dorme" após 15 min sem uso e leva ~30 s
  para acordar na primeira requisição. Aceitável para um piloto.
- **Geocodificação:** usa Nominatim (OpenStreetMap) — gratuito, sem chave de API,
  limitado a 1 req/s. Adequado para volume baixo.
- **Velocidades assumidas:** ônibus 30 km/h · pedestre 3 km/h.
