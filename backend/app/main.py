from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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


app = FastAPI(
    title="Smart Traffic Platform API",
    description="Backend API for Smart Traffic Platform",
    version="1.0.0",
)


# CORS configuration

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_methods=["GET", "POST"],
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