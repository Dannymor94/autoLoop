"""Private extension transport tests: no network or real chats."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from autoloop.api import create_app
from autoloop.chat_routes import ChatRoutes
from autoloop.database import create_database_engine, migrate, sqlite_url
from autoloop.dispatcher import Dispatcher

ORIGIN="http://127.0.0.1:8765"
EXT="a"*32
URL="https://chatgpt.com/c/synthetic-chat-0001"

class DevicePilotTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        url=sqlite_url(Path(self.temp.name)/"test.sqlite")
        migrate(url)
        self.engine=create_database_engine(url)
        self.d=Dispatcher(self.engine)
        self.d.add_project(project_id="A",name="A")
        self.d.add_plan(plan_id="plan",project_id="A",spec_hash="a"*64)
        self.d.add_task(task_id="task",plan_id="plan",title="synthetic",acceptance_spec_hash="b"*64)
        ChatRoutes(self.engine).bind(project_id="A",expected_generation=0,chat_url=URL,reason="INITIAL")
        self.claim=self.d.claim_next(worker_id="browser-gateway",project_id="A",generation=1,idempotency_key="test-claim")
        self.app=create_app(self.engine,owner_password="synthetic-owner-password",secure_cookie=False,
            gateway_pilot=True,route_pilot=True,device_extension_id=EXT)
        self.c=TestClient(self.app,base_url=ORIGIN,client=("127.0.0.1",50000))
        self.assertEqual(self.c.post("/api/login",json={"password":"synthetic-owner-password"}).status_code,200)
        self.owner={"Origin":ORIGIN,"X-CSRF-Token":self.c.get("/api/session").json()["csrf_token"]}

    def tearDown(self):
        self.c.close(); self.engine.dispose(); self.temp.cleanup()

    def issue(self,headers=None,confirmed=True):
        return self.c.post("/api/gateway/device-ticket",headers=self.owner if headers is None else headers,
            json={"request_id":self.claim["request_id"],"confirmed":confirmed})

    def ticket(self):
        r=self.issue();self.assertEqual(r.status_code,200,r.text);return r.json()["ticket"]

    def use(self,operation,ticket,*,chat=URL,confirmed=False,origin="chrome-extension://"+EXT):
        return self.c.post("/api/device/"+operation,headers={"Origin":origin,"Authorization":"Bearer "+ticket},
            json={"chat_url":chat,"confirmed":confirmed})

    def test_scoped_delivery(self):
        t=self.ticket()
        self.assertEqual(self.use("status",t,chat=URL+"-other").status_code,409)
        self.assertEqual(self.use("status",t,origin="https://evil.invalid").status_code,403)
        status=self.use("status",t)
        self.assertEqual(status.status_code,200,status.text)
        self.assertNotIn("instructions",str(status.json()))
        self.assertEqual(self.use("reserve",t).status_code,403)
        r=self.use("reserve",t,confirmed=True)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["payload"]["instructions"],"synthetic")
        self.assertEqual(self.use("reserve",t,confirmed=True).status_code,409)
        self.assertEqual(self.use("status",t).json()["delivery_state"],"RECONCILE_REQUIRED")
        self.assertEqual(self.use("ack",t,confirmed=True).status_code,200)
        self.assertEqual(self.use("status",t).status_code,401)
        self.assertEqual(self.d.get_task("task")["state"],"RUNNING")

    def test_owner_auth_reissue_logout(self):
        self.assertEqual(self.issue(headers={}).status_code,403)
        self.assertEqual(self.issue(confirmed=False).status_code,403)
        t=self.ticket();t2=self.ticket()
        self.assertNotEqual(t,t2)
        self.assertEqual(self.use("status",t).status_code,401)
        self.assertEqual(self.c.post("/api/logout",headers=self.owner).status_code,200)
        self.assertEqual(self.use("status",t2).status_code,401)
        self.assertEqual(self.issue().status_code,401)

    def test_stop_after_ticket(self):
        t=self.ticket()
        self.d.request_stop(task_id="task",idempotency_key="stop-pending")
        self.assertEqual(self.use("reserve",t,confirmed=True).status_code,409)

    def test_expiry_and_restart(self):
        t=self.ticket()
        import time
        now=time.monotonic()
        with patch("autoloop.device_pilot.time.monotonic",return_value=now+301):
            self.assertEqual(self.use("status",t).status_code,401)
        t=self.ticket()
        with TestClient(create_app(self.engine,owner_password="synthetic-owner-password",secure_cookie=False,
                gateway_pilot=True,route_pilot=True,device_extension_id=EXT),
                base_url=ORIGIN,client=("127.0.0.1",50000)) as restarted:
            self.assertEqual(restarted.post("/api/device/status",headers={"Origin":"chrome-extension://"+EXT,
                "Authorization":"Bearer "+t},json={"chat_url":URL}).status_code,401)

    def test_loopback_and_disabled_default(self):
        with TestClient(self.app,base_url=ORIGIN,client=("192.0.2.1",50000)) as remote:
            self.assertEqual(remote.post("/api/device/status",headers={"Origin":"chrome-extension://"+EXT,
                "Authorization":"Bearer "+self.ticket()},json={"chat_url":URL}).status_code,403)
        with TestClient(create_app(self.engine,owner_password="synthetic-owner-password")) as default:
            self.assertEqual(default.post("/api/device/status",json={"chat_url":URL}).status_code,404)
