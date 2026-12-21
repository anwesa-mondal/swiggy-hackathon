from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.config import settings
from app.integrations.redis import close_redis, get_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Redis is optional during early local development.
    try:
        redis = await get_redis()
        await redis.ping()
        app.state.redis_available = True
    except Exception:
        app.state.redis_available = False

    yield
    await close_redis()


app = FastAPI(title=settings.APP_NAME, version="0.1.0", lifespan=lifespan)

allowed_origins = list(
    dict.fromkeys(
        [
            settings.FRONTEND_ORIGIN,
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["health"])
async def health():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "redis_available": getattr(app.state, "redis_available", False),
    }
