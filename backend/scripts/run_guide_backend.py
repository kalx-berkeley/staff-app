"""
Run the backend for KALX Staff Guide recordings, with the clock frozen.

The guide's capture tool (guide/capture/) runs this; nothing else should.
Production code never imports it. The clock starts at ``seed_guide.GUIDE_NOW``
and then runs normally, so every recording shows the same dates and times.

It deletes the SQLite database ``DATABASE_URL`` names, migrates and seeds a
new one (``seed_guide.py``, about a second), then serves it::

    TESTING=1 DATABASE_URL=sqlite:////tmp/guide.db \\
        venv/bin/python scripts/run_guide_backend.py --port 8430

``TESTING=1`` keeps the scheduler off, so no job fires mid-recording, and
skips the ``.env`` file, so the settings come from the environment alone.
"""

import argparse
import os
import sys
from pathlib import Path

import time_machine

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from seed_guide import GUIDE_NOW  # noqa: E402


def main() -> None:
    """
    Make a fresh guide database and serve the backend, at the guide's frozen time.

    :returns: None
    :rtype: None
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--port", type=int, default=8430, help="the port to serve on")
    args = parser.parse_args()
    if os.getenv("TESTING") != "1":
        parser.error("run with TESTING=1, so the scheduler stays off")
    database_url = os.getenv("DATABASE_URL", "")
    if not database_url.startswith("sqlite:///"):
        parser.error("set DATABASE_URL to a scratch SQLite database, which is replaced")

    traveller = time_machine.travel(GUIDE_NOW, tick=True)
    traveller.start()
    os.chdir(BACKEND)
    Path(database_url.removeprefix("sqlite:///")).unlink(missing_ok=True)

    import uvicorn
    from alembic import command
    from fastapi.testclient import TestClient
    from alembic.config import Config

    from app.database import SessionLocal
    from app.main import app
    from seed_guide import act, history, seed

    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    session = SessionLocal()
    try:
        seed(session)
        # What people would do on the site, through its own API
        with TestClient(app) as client:
            act(client, session)
        history(session)
    finally:
        session.close()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
