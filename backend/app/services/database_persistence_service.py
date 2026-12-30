import logging
from queue import Queue, Full
from threading import Thread

from app.core.simulation_config import DATABASE_QUEUE_SIZE
from app.repositories.traffic_repository import traffic_repository

logger = logging.getLogger(__name__)


class DatabasePersistenceService:
    def __init__(self, run_id, segment_mapping):
        self.run_id = run_id
        self.segment_mapping = segment_mapping
        self.queue = Queue(maxsize=DATABASE_QUEUE_SIZE)
        self.errors = []
        self.thread = Thread(target=self._run, daemon=False)
        self.thread.start()

    def check(self):
        if self.errors:
            raise RuntimeError(self.errors[0])

    def submit(self, simulation_time, observations):
        self.check()
        try:
            self.queue.put_nowait((simulation_time, observations))
        except Full:
            raise RuntimeError("Database persistence queue full; run aborted")
        print(f"[DATABASE] Queued: {simulation_time:.0f}s", flush=True)

    def _run(self):
        while True:
            job = self.queue.get()
            try:
                if job is None:
                    return
                timestamp, observations = job
                inserted = traffic_repository.save_observations(
                    self.run_id, observations, self.segment_mapping
                )
                print(f"[DATABASE] Time: {timestamp:.0f}s | Inserted: {inserted}", flush=True)
            except Exception as exc:
                self.errors.append(f"Database persistence failed at {timestamp}s: {exc}")
                logger.exception("Historical snapshot persistence failed")
            finally:
                self.queue.task_done()

    def close(self):
        self.queue.put(None)
        self.thread.join()
        self.check()
