from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.analyze import router as analyze_router
from app.api.connected_accounts import router as connected_accounts_router
from app.api.games import router as games_router
from app.api.opening_book import router as opening_router
from app.api.pawn_structure import router as pawn_structure_router
from app.api.themes import router as themes_router
from app.services.game_insights.tasks import shutdown_game_processing_executor
from app.services.stockfish_pool import init_stockfish_pool, shutdown_stockfish_pool


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_stockfish_pool()
    yield
    shutdown_game_processing_executor()
    shutdown_stockfish_pool()


app = FastAPI(title="Chess App API", lifespan=lifespan)
app.include_router(analyze_router)
app.include_router(games_router)
app.include_router(opening_router)
app.include_router(pawn_structure_router)
app.include_router(themes_router)
app.include_router(connected_accounts_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"message": "Chess App backend is running"}
