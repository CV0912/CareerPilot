"""Same-origin API. A random browser cookie partitions history and analytics."""

import os
import re
import time
from collections import deque
import secrets
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Form, Request, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from sqlalchemy import (
    Column,
    Integer,
    JSON,
    String,
    Table,
    MetaData,
    create_engine,
    select,
)
from starlette.concurrency import run_in_threadpool

import jobs
from assistant_core import respond, estimate_cost

load_dotenv()
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
hosted = os.getenv("VERCEL") == "1"
os.environ.setdefault("SEMANTIC", "0" if hosted else "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
database_url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
if hosted and not database_url:
    raise RuntimeError("Connect PostgreSQL before deploying CareerPilot.")
if database_url and database_url.startswith(("postgresql://", "postgres://")):
    database_url = "postgresql+psycopg://" + database_url.split("://", 1)[1]
db = create_engine(database_url or "sqlite:///career.db", pool_pre_ping=True)
metadata = MetaData()
turns = Table(
    "turns",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("owner", String(64), index=True),
    Column("chat", String(36)),
    Column("data", JSON),
    Column("rating", String(12)),
)
metadata.create_all(db)
app = FastAPI()
recent_requests = deque()


@app.middleware("http")
async def identity(request: Request, call_next):
    # Bound public model usage per warm worker. Distributed limits belong at the edge.
    if hosted and request.url.path == "/api/chat" and request.method == "POST":
        now = time.monotonic()
        while recent_requests and recent_requests[0] < now - 60:
            recent_requests.popleft()
        if len(recent_requests) >= 20:
            return JSONResponse({"detail": "Please retry in a minute."}, status_code=429)
        recent_requests.append(now)
    cookie = request.cookies.get("pilot", "")
    owner = cookie if re.fullmatch("[a-f0-9]{64}", cookie) else secrets.token_hex(32)
    request.state.owner = owner
    response = await call_next(request)
    if cookie != owner:
        response.set_cookie(
            "pilot",
            owner,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            max_age=2592000,
        )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/history")
def history(request: Request):
    with db.connect() as conn:
        rows = conn.execute(
            select(turns)
            .where(turns.c.owner == request.state.owner)
            .order_by(turns.c.id)
        )
        history_rows = []
        for row in rows:
            # Estimate previously unpriced turns without changing recorded charges.
            for stage in row.data["usage"]:
                if stage.get("cost") is None:
                    stage["cost"] = estimate_cost(
                        stage["incoming"], stage["outgoing"], stage.get("cached", 0)
                    )
            history_rows.append(dict(row.data, id=row.id, chat=row.chat, rating=row.rating))
        return history_rows


@app.post("/api/chat")
async def chat(
    request: Request,
    chat: uuid.UUID = Form(),
    question: str = Form(max_length=1500),
    location: str = Form("", max_length=80),
    resume: UploadFile | None = None,
):
    previous = [t for t in history(request) if t["chat"] == str(chat)]
    profile = previous[-1]["profile"] if previous else {}
    if resume:
        try:
            data = await resume.read(5_000_001)
            if len(data) > 5_000_000:
                raise ValueError
            profile = await run_in_threadpool(jobs.parse_resume, data, resume.filename)
        except Exception:
            raise HTTPException(400, "Choose a readable PDF or DOCX under 5 MB.")
        finally:
            await resume.close()
            data = None
    context = [(t["question"], t["answer"][:500]) for t in previous[-5:]]
    result = await respond(question, context, profile, location, bool(resume))
    with db.begin() as conn:
        conn.execute(
            turns.insert().values(
                owner=request.state.owner, chat=str(chat), data=result
            )
        )
    return {"ok": True}


@app.post("/api/rate/{turn_id}")
def rate(request: Request, turn_id: int, rating: str = Form()):
    if rating not in ("Happy", "Neutral", "Not happy"):
        raise HTTPException(400)
    with db.begin() as conn:
        conn.execute(
            turns.update()
            .where(turns.c.id == turn_id, turns.c.owner == request.state.owner)
            .values(rating=rating)
        )
    return {"ok": True}


if not hosted:
    app.mount("/", StaticFiles(directory="dist", html=True))
