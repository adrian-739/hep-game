# HEP Game (Online Prototype)

This repository now includes an online-accessible prototype for the HEP (History, Examination, Plan) game.

## Run locally

```bash
python3 app.py
```

Then open `http://localhost:8000`.

## What is implemented

- Minimal relational schema in SQLite.
- Seeded de-identified sample cases.
- Review workflow endpoint (`POST /api/reviews`) to publish cases.
- Telemetry endpoint (`POST /api/telemetry`) for learner interactions.
- Adaptive recommendations (`GET /api/recommendations/{learner_id}`).
- Similar case retrieval (`GET /api/similar/{case_id}`).
- Explainable scoring (`GET /api/explain-score/{case_id}` with `action` query params).
- Basic FHIR-style mapping (`GET /api/fhir/case/{case_id}`).

## API examples

```bash
curl http://localhost:8000/api/cases
curl http://localhost:8000/api/cases/1
curl "http://localhost:8000/api/explain-score/1?action=early_ecg_requested&action=aspirin_initiated"
curl http://localhost:8000/api/similar/1
curl http://localhost:8000/api/fhir/case/2
```

## Deploy online

Use any platform that can run `python3 app.py` (Render, Railway, Fly.io, VPS).

- Start command: `python3 app.py`
- Port: `8000`
- Bind: `0.0.0.0` (already configured)

> Note: this prototype uses local SQLite (`hep_game.db`). For production, replace with PostgreSQL and managed backups.
