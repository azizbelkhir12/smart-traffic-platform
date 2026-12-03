
import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.core.database import engine


router = APIRouter(
    prefix="/database",
    tags=["Database"]
)

logger = logging.getLogger(__name__)


@router.get("/health")
def database_health():

    try:

        with engine.connect() as connection:

            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar()

            postgis_version = connection.execute(
                text("SELECT PostGIS_Version()")
            ).scalar()

        return {
            "status": "connected",
            "database": database_name,
            "postgis": postgis_version
        }

    except Exception:

        logger.exception("Database health check failed")

        raise HTTPException(
            status_code=503,
            detail="Database connection unavailable"
        )
