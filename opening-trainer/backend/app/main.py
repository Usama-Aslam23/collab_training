from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import cors_origins
from .database import init_db
from .database import SessionLocal
from .routers import admin, chat, intelligence, platforms, prep, profile, public
from .seed import seed_from_json_if_empty


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_from_json_if_empty(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Opening Trainer API", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public.router)
app.include_router(chat.router)
app.include_router(profile.router)
app.include_router(intelligence.router)
app.include_router(platforms.router)
app.include_router(admin.router)
app.include_router(prep.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
