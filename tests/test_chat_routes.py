"""AL-504B/509B: synthetic private routes and transport boundary."""
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from autoloop.api import create_app
from autoloop.chat_routes import ChatRoutes
from autoloop.context import ContextTracker
from autoloop.database import create_database_engine, migrate, sqlite_url
from autoloop.dispatcher import Dispatcher, DispatchRejected
from autoloop.gateway_delivery import GatewayDelivery
from autoloop.models import Outbox

URL_A = "https://chatgpt.com/c/synthetic-chat-0001"
URL_B = "https://chatgpt.com/g/g-p-synthetic/c/synthetic-chat-0002"
URL_C = "https://chatgpt.com/c/synthetic-chat-0003"

class ChatRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        url = sqlite_url(Path(self.temp.name) / "routes.sqlite")
        migrate(url)
        self.engine = create_database_engine(url)
        self.d = Dispatcher(self.engine)
        self.routes = ChatRoutes(self.engine)
        self.gateway = GatewayDelivery(self.engine, route_pilot=True)
        for p in ("A","B"):
            self.d.add_project(project_id=p,name=p)
            self.d.add_plan(plan_id="plan-"+p,project_id=p,spec_hash="a"*64)
            self.d.add_task(task_id=p,plan_id="plan-"+p,title="Synthetic "+p,acceptance_spec_hash="b"*64)
        self.app = create_app(self.engine,owner_password="synthetic-test-password",secure_cookie=False,gateway_pilot=True,route_pilot=True)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        self.temp.cleanup()

    def bind(self, project="A", url=URL_A, **kw):
        return self.routes.bind(project_id=project,chat_url=url,**({"expected_generation":0,"reason":"INITIAL"}|kw))

    def test_exact_urls_and_history(self):
        for url in (URL_A+"?query=1",URL_A+"/",URL_A+"#fragment","https://chatgpt.com.evil.invalid/c/synthetic-chat-0001","http://chatgpt.com/c/synthetic-chat-0001","https://chatgpt.com/","https://chatgpt.com/share/synthetic-chat-0001"):
            with self.assertRaisesRegex(DispatchRejected,"INVALID_CHAT_URL"):
                self.bind(url=url)
        self.assertEqual(self.bind()["generation"],1)
        self.assertEqual(ChatRoutes(self.engine).list()[0]["chat_url"],URL_A)
        with self.assertRaisesRegex(DispatchRejected,"CHAT_ALREADY_USED"):
            self.bind(project="B",url="https://chatgpt.com/g/g-p-fake/c/synthetic-chat-0001")
        self.assertEqual(self.bind(project="B",url=URL_B)["generation"],1)
        with self.assertRaisesRegex(DispatchRejected,"STALE_GENERATION"):
            self.bind(url=URL_C)

    def test_quota_is_not_context_rotation(self):
        self.bind()
        for reason in ("SUBSCRIPTION_LIMIT","RATE_LIMIT","MODEL_LIMIT"):
            with self.assertRaisesRegex(DispatchRejected,"UNSUPPORTED_ROTATION_REASON"):
                self.bind(url=URL_C,expected_generation=1,reason=reason)
        with self.assertRaisesRegex(DispatchRejected,"CHECKPOINT_REQUIRED"):
            self.bind(url=URL_C,expected_generation=1,reason="CONTEXT_LIMIT")

    def test_checkpoint_rotation_after_confirmed_stop(self):
        self.bind()
        claim = self.d.claim_next(worker_id="local",project_id="A",idempotency_key="local-1")
        checkpoint = ContextTracker(self.engine).checkpoint(task_id="A",attempt_id=claim["attempt_id"],checkpoint_id="cp-1",
            head_sha="a"*40,base_sha="b"*40,summary="Synthetic progress",next_safe_action="Review",open_questions=[])
        kwargs={"url":URL_C,"expected_generation":1,"reason":"CONTEXT_LIMIT","checkpoint_hash":checkpoint["checkpoint_hash"]}
        with self.assertRaisesRegex(DispatchRejected,"PROJECT_NOT_QUIESCENT"):
            self.bind(**kwargs)
        stop=self.d.request_stop(task_id="A",idempotency_key="stop-1")
        self.d.confirm_stop(request_id=stop["request_id"],task_id="A",attempt_id=claim["attempt_id"],
            fencing_token=claim["fencing_token"],checkpoint_hash=checkpoint["checkpoint_hash"])
        rotated = self.bind(**kwargs)
        self.assertEqual(rotated["generation"],2)
        self.assertFalse(rotated["handoff_confirmed"])
        with self.assertRaisesRegex(DispatchRejected,"CHAT_HANDOFF_NOT_CONFIRMED"):
            self.d.resume_owner_stop(task_id="A",idempotency_key="resume-early")
        handoff = ChatRoutes(self.engine).checkpoint_for_handoff("A",2)
        self.assertEqual(handoff["checkpoint"]["summary"],"Synthetic progress")
        with self.assertRaisesRegex(DispatchRejected,"CHECKPOINT_MISMATCH"):
            self.routes.confirm_handoff("A",2,"f"*64)
        with self.assertRaisesRegex(DispatchRejected,"CHAT_HANDOFF_NOT_CONFIRMED"):
            self.d.claim_next(worker_id="browser-gateway",project_id="A",generation=2,idempotency_key="early-2")
        self.assertTrue(self.routes.confirm_handoff("A",2,checkpoint["checkpoint_hash"])["handoff_confirmed"])
        self.assertTrue(self.routes.confirm_handoff("A",2,checkpoint["checkpoint_hash"])["handoff_confirmed"])
        with self.assertRaisesRegex(DispatchRejected,"STALE_OR_MISSING_CHAT_GENERATION"):
            self.d.claim_next(worker_id="browser-gateway",project_id="A",generation=1,idempotency_key="stale-1")
        self.assertEqual(self.d.get_task("A")["state"],"BLOCKED")

    def test_project_scoped_fenced_claim_and_ack(self):
        self.bind()
        self.bind(project="B",url=URL_B)
        c=self.d.claim_next(worker_id="browser-gateway",project_id="B",generation=1,idempotency_key="scope-1")
        self.assertEqual(c["task_id"],"B")
        self.assertEqual(c,self.d.claim_next(worker_id="browser-gateway",project_id="B",generation=1,idempotency_key="scope-1"))
        with self.assertRaisesRegex(DispatchRejected,"IDEMPOTENCY_CONFLICT"):
            self.d.claim_next(worker_id="browser-gateway",project_id="A",generation=1,idempotency_key="scope-1")
        with self.assertRaisesRegex(DispatchRejected,"PROJECT_BUSY"):
            self.d.claim_next(worker_id="browser-gateway",project_id="B",generation=1,idempotency_key="scope-2")
        row=self.gateway.list_commands()[0]
        self.assertEqual(row["chat_url"],URL_B)
        kw={k:row[k] for k in ("request_id","project_id","attempt_id","fencing_token","payload_digest","generation")}
        with self.assertRaisesRegex(DispatchRejected,"STALE_OR_MISSING_CHAT_GENERATION"):
            self.gateway.reserve(**(kw|{"generation":2}))
        self.assertEqual(self.gateway.reserve(**kw)["payload"]["generation"],1)
        with self.assertRaisesRegex(DispatchRejected,"GATEWAY_DELIVERY_RECONCILE_REQUIRED"):
            GatewayDelivery(self.engine,route_pilot=True).reserve(**kw)
        self.assertEqual(self.gateway.ack(**kw)["delivery_state"],"ACKED")
        self.assertTrue(self.gateway.ack(**kw)["duplicate"])
        self.assertEqual(self.d.get_task("A")["state"],"READY")
        self.assertEqual(self.d.get_task("B")["state"],"RUNNING")

    def test_unbound_claim_and_legacy_receipt_not_exposed(self):
        with self.assertRaisesRegex(DispatchRejected,"STALE_OR_MISSING_CHAT_GENERATION"):
            self.d.claim_next(worker_id="browser-gateway",project_id="A",generation=1,idempotency_key="missing")
        self.d.claim_next(worker_id="browser-gateway",idempotency_key="legacy")
        self.assertEqual(self.gateway.list_commands(),[])

    def test_owner_api_requires_auth_origin_and_confirmation(self):
        path="/api/gateway/routes/A"
        body={"expected_generation":0,"chat_url":URL_A,"reason":"INITIAL","confirmed":True}
        self.assertEqual(self.client.get("/api/gateway/routes").status_code,401)
        self.assertEqual(self.client.post(path,json=body).status_code,401)
        self.assertEqual(self.client.post("/api/login",json={"password":"synthetic-test-password"}).status_code,200)
        csrf=self.client.get("/api/session").json()["csrf_token"]
        h={"Origin":"http://testserver","X-CSRF-Token":csrf}
        self.assertEqual(self.client.post(path,json=body,headers={"X-CSRF-Token":csrf}).status_code,403)
        self.assertEqual(self.client.post(path,json=body|{"confirmed":False},headers=h).status_code,403)
        self.assertEqual(self.client.post(path,json=body,headers=h).status_code,200)
        self.assertEqual(self.client.get("/api/gateway/routes").headers["cache-control"],"no-store")
        self.assertEqual(self.client.post("/api/gateway/projects/A/claim",json={"generation":1,"confirmed":True,"idempotency_key":"api-claim-1"},headers=h).status_code,200)
        rows=self.client.get("/api/gateway/commands").json()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["generation"],1)
        self.assertNotIn("instructions",str(rows))
        self.assertEqual(self.client.get("/ui/").status_code,200)
