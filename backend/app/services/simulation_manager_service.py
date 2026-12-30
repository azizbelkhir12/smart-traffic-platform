import asyncio
import logging

from app.core.simulation_config import (
    AUTO_RESTART_SIMULATION,
    AUTO_START_GUI,
    DEFAULT_SCENARIO,
    SIMULATION_MONITOR_INTERVAL,
    SIMULATION_RESTART_DELAY,
)

from app.services.simulation_service import (
    simulation_service,
)


logger = logging.getLogger(__name__)


class SimulationManagerService:

    def __init__(self):

        self.task = None

    async def start(self):

        if self.task and not self.task.done():
            return

        simulation_service.start(
            scenario=DEFAULT_SCENARIO,
            gui=AUTO_START_GUI,
        )

        if AUTO_RESTART_SIMULATION:

            self.task = asyncio.create_task(
                self.monitor()
            )

    async def monitor(self):

        while True:

            await asyncio.sleep(
                SIMULATION_MONITOR_INTERVAL
            )

            status = simulation_service.get_status()

            if status["status"] != "completed":
                continue

            logger.info(
                "Simulation completed. Restart scheduled."
            )

            await asyncio.sleep(
                SIMULATION_RESTART_DELAY
            )

            status = simulation_service.get_status()

            if status["status"] != "completed":
                continue

            thread = simulation_service.thread

            if thread and thread.is_alive():
                continue

            try:

                simulation_service.start(
                    scenario=DEFAULT_SCENARIO,
                    gui=AUTO_START_GUI,
                )

                logger.info(
                    "Simulation automatically restarted"
                )

            except Exception:

                logger.exception(
                    "Automatic simulation restart failed"
                )

    async def stop(self):

        if self.task is not None:

            self.task.cancel()

            try:

                await self.task

            except asyncio.CancelledError:
                pass

            self.task = None

        simulation_service.stop()

        thread = simulation_service.thread

        if thread and thread.is_alive():

            await asyncio.to_thread(
                thread.join,
                30,
            )

            if thread.is_alive():

                logger.warning(
                    "SUMO shutdown timed out"
                )


simulation_manager_service = SimulationManagerService()