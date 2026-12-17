from __future__ import annotations

from typing import Any

from . import api, logic, pages


def start_background(app: Any) -> None:
    import os
    from . import checks, generation, live
    os.makedirs(app.config["LOBBY_FILES_PATH"], exist_ok=True)
    live.start(app)
    checks.start(app.config)
    generation.start_maintenance(app.config)
    from . import logic, runner
    if runner.enabled(app.config):  # snapshot the code now rather than on the first generation
        import threading

        def snapshot() -> None:
            try:
                logic._snapshot_code()
            except Exception:
                logic.logger.exception("Couldn't snapshot the game code")
        threading.Thread(target=snapshot, name="logic-snapshot", daemon=True).start()
