from __future__ import annotations

from typing import Any

from . import api, pages


def start_background(app: Any) -> None:
    import os
    from . import checks, generation, live
    os.makedirs(app.config["LOBBY_FILES_PATH"], exist_ok=True)
    live.start(app)
    checks.start(app.config)
    generation.start_maintenance(app.config)
