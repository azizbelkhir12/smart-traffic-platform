
from fastapi import APIRouter, HTTPException

from app.schemas.simulation import SimulationStartRequest

from app.services.simulation_service import (
    simulation_service
)
import subprocess

from app.schemas.simulation import ScenarioGenerateRequest

from app.services.scenario_generator import scenario_generator

from app.services.live_traffic_snapshot_service import (
    live_traffic_snapshot_service
)

router = APIRouter(
    prefix="/simulation",
    tags=["Simulation"]
)

@router.get("/scenarios")
def get_scenarios():

    return {
        "scenarios": simulation_service.list_scenarios()
    }

@router.post("/start", status_code=202)
def start_simulation(request: SimulationStartRequest):

    try:

        return simulation_service.start(
            scenario=request.scenario,
            gui=request.gui
        )

    except FileNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc)
        )

    except RuntimeError as exc:

        raise HTTPException(
            status_code=409,
            detail=str(exc)
        )

@router.post("/stop")
def stop_simulation():

    return simulation_service.stop()

@router.get("/status")
def get_simulation_status():

    return simulation_service.get_status()

@router.get("/traffic")
def get_simulation_traffic():

    return simulation_service.get_traffic()

@router.get("/network")
def get_simulation_network():

    return simulation_service.get_network()


@router.get("/presets")
def get_scenario_presets():

    return {
        "presets": scenario_generator.get_presets()
    }

@router.get("/live-snapshot/status")
def get_live_snapshot_status():

    return live_traffic_snapshot_service.get_status()


@router.post("/generate", status_code=201)
def generate_scenario(request: ScenarioGenerateRequest):

    try:

        return scenario_generator.generate(
            request.scenario
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc)
        )

    except FileExistsError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc)
        )

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=504,
            detail="Scenario generation timed out"
        )

    except RuntimeError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc)
        )
