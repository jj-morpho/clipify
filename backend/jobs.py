import threading
import traceback

jobs: dict[str, dict] = {}
_lock = threading.Lock()


def update(job_id: str, **fields):
    with _lock:
        jobs[job_id].update(fields)


def run_job(job_id: str, stage: str, fn, *args, **kwargs):
    update(job_id, state=f"{stage}:running", error=None)
    try:
        fn(job_id, *args, **kwargs)
        update(job_id, state=f"{stage}:done")
    except Exception as e:
        update(job_id, state=f"{stage}:error", error=f"{e}\n{traceback.format_exc()}")
