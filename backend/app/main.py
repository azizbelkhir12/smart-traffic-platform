import asyncio
import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.simulation_config import (
    AUTO_START_SIMULATION,
    AUTO_START_GUI,
    DEFAULT_SCENARIO,
)

from app.services.simulation_service import (
    simulation_service,
)

from app.routers.simulation import (
    router as simulation_router,
)

from app.routers.database import (
    router as database_router,
)

from app.routers.traffic import (
    router as traffic_router,
)

from app.routers.vision import (
    router as vision_router,
)

from app.routers.routing import (
    router as routing_router,
)

from app.routers.journey_router import (
    router as journey_router,
)

from app.services.simulation_manager_service import (
    simulation_manager_service,
)


logger = logging.getLogger(__name__)


# Application lifecycle

@asynccontextmanager
async def lifespan(app: FastAPI):

    if AUTO_START_SIMULATION:

        try:

            await simulation_manager_service.start()

        except Exception:

            logger.exception(
                "Automatic SUMO startup failed"
            )

    try:

        yield

    finally:

        await simulation_manager_service.stop()


app = FastAPI(
    title="Smart Traffic Platform API",
    description="Backend API for Smart Traffic Platform",
    version="1.0.0",
    lifespan=lifespan,
)


# CORS configuration

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:4200",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


# Router registration

app.include_router(simulation_router)
app.include_router(database_router)
app.include_router(traffic_router)
app.include_router(vision_router)
app.include_router(routing_router)
app.include_router(journey_router)


# API health check

@app.get("/api/health")
def health_check():

    return {
        "status": "ok",
        "message": "Smart Traffic API is running",
    }