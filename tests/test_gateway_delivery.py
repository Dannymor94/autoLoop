"""AL-509/511: authenticated transport only, using the canonical SQLite DB."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from autoloop.api import create_app
from autoloop.database import create_database_engine, migrate, sqlite_url
from autoloop.dispatcher import Dispatcher, DispatchRejected
from autoloop.gateway_delivery import GatewayDelivery, WORKER
from autoloop.models import Outbox, RunnerSession
from autoloop.runner_worker import RunnerWorker


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        url = sqlite_url(Path(self.temp.name) / "pilot.sqlite")
        migrate(url)
        self.engine = create_database_engine(url)
        self.d = Dispatcher(self.engine)
        for project in ("A", "B"):
            self.d.add_project(project_id=project, name=project)
            self.d.add_plan(plan_id="plan-"+project, project_id=project, spec_hash="a"*64)
            self.d.add_task(task_id=project, plan_id="plan-"+project, title="Synthetic "+project,
                            instructions="Synthetic instructions "+project, acceptance_spec_hash="b"*64)
        self.claim = self.d.claim_next(worker_id=WORKER, idempotency_key="gateway-test")
        self.other = self.d.claim_next(worker_id="local-runner", idempotency_key="local-test")
        self.gateway = GatewayDelivery(self.engine)
        self.client = TestClient(create_app(self.engine, owner_password="synthetic-test-password", secure_cookie=False, gateway_pilot=True))
        self.path = "/api/gateway/commands/"+self.claim["request_id"]
        self.row = self.gateway.list_commands()[0]
        self.body = {k:self.row[k] for k in ("project_id","attempt_id","fencing_token","payload_digest")}
        self.body["confirmed"] = True

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        self.temp.cleanup()

    def login(self):
        self.assertEqual(self.client.post("/api/login",json={"password":"synthetic-test-password"}).status_code,200)
        return {"Origin":"http://testserver","X-CSRF-Token":self.client.get("/api/session").json()["csrf_token"]}

    def post(self,operation,headers,body=None):
        return self.client.post(self.path+"/"+operation,json=self.body if body is None else body,headers=headers)

    def test_feature_disabled_by_default(self):
        with TestClient(create_app(self.engine,owner_password="synthetic-test-password",secure_cookie=False)) as client:
            self.assertEqual(client.get("/api/gateway/commands").status_code,404)

    def test_auth_csrf_origin_and_confirmation(self):
        self.assertEqual(self.client.get("/api/gateway/commands").status_code,401)
        self.assertEqual(self.post("reserve",{}).status_code,401)
        h=self.login()
        self.assertEqual(self.post("reserve",{}).status_code,403)
        self.assertEqual(self.post("reserve",{"X-CSRF-Token":h["X-CSRF-Token"]}).status_code,403)
        self.assertEqual(self.post("reserve",{**h,"Origin":"https://other.invalid"}).status_code,403)
        self.assertEqual(self.post("reserve",h,{**self.body,"confirmed":False}).status_code,403)
        self.assertEqual(self.post("reserve",h,{**self.body,"confirmed":"true"}).status_code,422)
        self.assertEqual(self.client.get("/api/gateway/commands").headers["cache-control"],"no-store")
        self.assertEqual(self.gateway.list_commands()[0]["delivery_state"],"READY")

    def test_metadata_reserve_ack_and_replay(self):
        h=self.login()
        rows=self.client.get("/api/gateway/commands").json()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["request_id"],self.claim["request_id"])
        self.assertNotIn("instructions",str(rows))
        self.assertEqual(self.post("ack",h).status_code,409)
        result=self.post("reserve",h)
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json()["manual_send_required"])
        self.assertEqual(result.json()["payload"]["instructions"],"Synthetic instructions "+self.row["project_id"])
        self.assertEqual(self.gateway.list_commands()[0]["delivery_state"],"RECONCILE_REQUIRED")
        self.assertEqual(self.post("reserve",h).status_code,409)
        self.assertEqual(self.post("ack",h).status_code,200)
        self.assertTrue(self.post("ack",h).json()["duplicate"])
        self.assertEqual(self.gateway.list_commands()[0]["delivery_state"],"ACKED")
        self.assertEqual(self.d.get_task(self.claim["task_id"])["state"],"RUNNING")
        self.assertEqual(self.d.get_task(self.other["task_id"])["state"],"RUNNING")
        self.assertEqual([x["request_id"] for x in self.d.pending_outbox()], [self.other["request_id"]])

    def test_identity_fence_and_hash_mismatch(self):
        h=self.login()
        for field,value in (("project_id","wrong"),("attempt_id","wrong"),("fencing_token",999),("payload_digest","c"*64)):
            self.assertEqual(self.post("reserve",h,{**self.body,field:value}).status_code,409)
        self.assertEqual(self.post("reserve",h,{**self.body,"fencing_token":True}).status_code,422)
        with Session(self.engine) as session:
            msg=session.scalar(select(Outbox).where(Outbox.request_id==self.claim["request_id"]))
            msg.payload={**msg.payload,"instructions":"tampered"}
            session.commit()
        self.assertEqual(self.post("reserve",h).status_code,409)
        self.assertEqual(self.gateway.list_commands(),[])

    def test_stop_pending_and_stale_fence(self):
        h=self.login()
        self.d.request_stop(task_id=self.claim["task_id"],idempotency_key="stop-gateway-test")
        self.assertEqual(self.post("reserve",h).status_code,409)
        self.assertEqual(self.gateway.list_commands(),[])

    def test_generic_runner_cannot_take_gateway_command(self):
        with self.assertRaisesRegex(DispatchRejected,"GATEWAY_COMMAND_REQUIRES_OWNER_HANDOFF"):
            RunnerWorker(self.engine).deliver_start(request_id=self.claim["request_id"],adapter=Mock(),worktree=Path(self.temp.name))
        with self.assertRaisesRegex(DispatchRejected,"GATEWAY_COMMAND_REQUIRES_OWNER_HANDOFF"):
            self.d.acknowledge_delivery(request_id=self.claim["request_id"],payload_digest=self.row["payload_digest"])
        with Session(self.engine) as session:
            self.assertIsNone(session.get(RunnerSession,self.claim["request_id"]))

    def test_reservation_survives_app_restart(self):
        h=self.login()
        self.assertEqual(self.post("reserve",h).status_code,200)
        with TestClient(create_app(self.engine,owner_password="synthetic-test-password",secure_cookie=False,gateway_pilot=True)) as restarted:
            self.assertEqual(restarted.get("/api/gateway/commands").status_code,401)
            restarted.post("/api/login",json={"password":"synthetic-test-password"})
            csrf=restarted.get("/api/session").json()["csrf_token"]
            self.assertEqual(restarted.get("/api/gateway/commands").json()[0]["delivery_state"],"RECONCILE_REQUIRED")
            self.assertEqual(restarted.post(self.path+"/reserve",json=self.body,headers={"Origin":"http://testserver","X-CSRF-Token":csrf}).status_code,409)

    def test_delivery_ack_cannot_authorize_execution_completion(self):
        row=self.gateway.list_commands()[0]
        args={k:row[k] for k in ("request_id","project_id","attempt_id","fencing_token","payload_digest")}
        self.gateway.reserve(**args)
        self.gateway.ack(**args)
        with self.assertRaisesRegex(DispatchRejected,"BROWSER_EXECUTION_EVIDENCE_NOT_IMPLEMENTED"):
            self.d.runner_completed(task_id=row["task_id"],attempt_id=row["attempt_id"],
                fencing_token=row["fencing_token"],artifact_hash="a"*64)
        self.assertEqual(self.d.get_task(row["task_id"])["state"],"RUNNING")
