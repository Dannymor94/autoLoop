"""Unified pilot uses real SQLite and synthetic subprocesses."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
sys.path.insert(0,str(ROOT/"src"))
from local_pilot import seed
from autoloop.dispatcher import Dispatcher
from autoloop.api import create_app
from fastapi.testclient import TestClient

class LocalPilotTests(unittest.TestCase):
    def test_seed_and_owner_ui(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine=seed(Path(tmp))
            try:
                states={t["task_id"]:t["state"] for t in Dispatcher(engine).list_tasks()}
                self.assertEqual(states,{"offline-codex":"VERIFYING","offline-claude":"VERIFYING","browser-1":"READY"})
                with TestClient(create_app(engine,owner_password="temporary-pilot-test",secure_cookie=False,
                     gateway_pilot=True,route_pilot=True)) as c:
                    self.assertEqual(c.get("/ui/").status_code,200)
                    self.assertEqual(c.get("/api/tasks").status_code,401)
                    self.assertEqual(c.post("/api/login",json={"password":"temporary-pilot-test"}).status_code,200)
                    self.assertEqual(len(c.get("/api/tasks").json()),3)
            finally:engine.dispose()
