
from typing import Literal

from pydantic import BaseModel, Field

from app.core.simulation_config import DEFAULT_SCENARIO


class SimulationStartRequest(BaseModel):

    scenario: str = Field(
        default=DEFAULT_SCENARIO,
        pattern=r"^[a-zA-Z0-9_-]+$"
    )

    gui: bool = False


class ScenarioGenerateRequest(BaseModel):

    scenario: Literal[
        "night",
        "light",
        "normal",
        "rush_hour",
        "heavy"
    ]
