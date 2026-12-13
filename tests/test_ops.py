import json
import os
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from ops import model, policy, store
from ops.graph import risk, run
from ops.main import Decision, app, sample
from ops.matching import parse, reconcile

A = "account,reference,currency,date,amount\nOPS,REF-112,USD,2026-01-02,1500.00\n"
B = A.replace("1500.00", "1500.01")


class Rules(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, {"REDIS_URL": "", "OPENAI_API_KEY": ""})
        )

    def test_mcp(self):
        options, source = policy.checks(["Date", "Amount"])
        self.assertTrue(source.startswith("MCP"))
        self.assertEqual(len(options["Amount"]), 2)

    def test_redis(self):
        if not os.getenv("TEST_REDIS_URL"):
            self.skipTest("Requires Redis integration service")
        with patch.dict(os.environ, {"REDIS_URL": os.environ["TEST_REDIS_URL"]}):
            policy.checks(["Ledger only"])
            self.assertIn("Redis", policy.checks(["Ledger only"])[1])

    @patch("ops.policy.lookup", side_effect=OSError("unavailable"))
    def test_mcp_outage(self, mock):
        options, source = policy.checks(["Date"])
        self.assertIn("fallback", source)
        self.assertEqual(len(options["Date"]), 2)

    @patch("ops.policy.checks")
    @patch("ops.model.ask")
    def test_clean_skips(self, ask, checks):
        s = run(A, A, True)
        self.assertEqual(s["counts"], {})
        checks.assert_not_called()
        ask.assert_not_called()

    def test_bad_rows(self):
        for text in [
            A.replace("REF", "@REF"),
            A.replace("USD", "JPY"),
            A.replace("1500.00", "1.001"),
            A.replace("01-02", "02-30"),
            A + "bad",
            "",
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text, "input")

    def test_amount(self):
        report = reconcile(parse(A, "b"), parse(B, "l"))
        self.assertEqual(report["cases"][0]["delta"], "-0.01")

    def test_separate_keys(self):
        for value in (A.replace("USD", "GBP"), A.replace("OPS", "ABC")):
            self.assertEqual(
                len(reconcile(parse(A, "b"), parse(value, "l"))["cases"]), 2
            )

    def test_risk_boundary(self):
        for delta, level in (("1999.99", "P2"), ("-2000.00", "P1")):
            self.assertEqual(
                risk({"report": {"cases": [{"reason": "Amount", "delta": delta}]}})[
                    "risks"
                ],
                {level: 1},
            )

    def test_equal_duplicate(self):
        rows = parse(A + A.splitlines(True)[1], "input")
        self.assertEqual(reconcile(rows, rows)["cases"][0]["reason"], "Repeated key")

    @patch("ops.model.ask")
    @patch("ops.policy.lookup", side_effect=OSError())
    def test_local(self, lookup, ask):
        s = run(*sample())
        ask.assert_not_called()
        self.assertEqual(s["risks"], {"P1": 2, "P2": 2, "P3": 1})
        self.assertEqual(
            [x["delta"] for x in s["report"]["controls"]], ["-1750.00", "-43.50"]
        )
        self.assertEqual(len(s["trace"]), 9)
        for side in ("bank", "ledger"):
            nums = [r["line"] for c in s["report"]["cases"] for r in c[side]]
            self.assertEqual(
                sorted(nums), list(range(2, s["report"][side + "_rows"] + 2))
            )

    @patch("ops.model.ask", return_value={"Amount": True})
    def test_invalid_selection(self, ask):
        self.assertIsNone(model.choose({"Amount": ["a", "b"]}, {"Amount": 1}))

    @patch("ops.policy.lookup", side_effect=OSError())
    @patch("ops.model.httpx.post")
    def test_ai(self, post, lookup):
        def response(data):
            return httpx.Response(
                200,
                request=httpx.Request("POST", "https://example.org"),
                json={
                    "status": "completed",
                    "output": [
                        {
                            "type": "message",
                            "content": [
                                {"type": "output_text", "text": json.dumps(data)}
                            ],
                        }
                    ],
                },
            )

        post.side_effect = [
            response({"Amount": 1}),
            response({"draft": "Review difference."}),
        ]
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fake", "OPENAI_MODEL": "test"}):
            s = run(A, B, True)
        self.assertEqual(s["draft"], "Review difference.")
        self.assertIn("partial", s["report"]["cases"][0]["check"])
        for call in post.call_args_list:
            payload = call.kwargs["json"]
            self.assertFalse(payload["store"])
            for secret in ["REF-112", "1500.00", "OPS", "fake"]:
                self.assertNotIn(secret, str(payload))

    @patch("ops.model.httpx.post", side_effect=httpx.TimeoutException("timeout"))
    def test_ai_failure(self, post):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fake", "OPENAI_MODEL": "test"}):
            self.assertIsNone(model.summarize({}, {}))


class API(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = cls.enterClassContext(tempfile.TemporaryDirectory())
        url = os.getenv("TEST_DATABASE_URL", "")
        if url:
            import psycopg
            from psycopg.conninfo import make_conninfo

            schema = "ops_" + uuid.uuid4().hex
            with psycopg.connect(url) as db:
                db.execute("CREATE SCHEMA " + schema)

            def cleanup():
                with psycopg.connect(url) as db:
                    db.execute("DROP SCHEMA " + schema + " CASCADE")

            cls.addClassCleanup(cleanup)
            selected = make_conninfo(url, options="-c search_path=" + schema)
        else:
            selected = ""
        cls.enterClassContext(
            patch.dict(
                os.environ,
                {
                    "OPS_DB": tmp + "/ops.db",
                    "DATABASE_URL": selected,
                    "REDIS_URL": os.getenv("TEST_REDIS_URL", ""),
                },
            )
        )
        cls.client = cls.enterClassContext(
            TestClient(app, base_url="http://127.0.0.1:8005")
        )

    def setUp(self):
        r = self.client.post(
            "/api/runs", json={"actor": "Anna Nowak", "bank": A, "ledger": A}
        )
        self.assertEqual(r.status_code, 200)
        self.key = r.json()["id"]
        self.path = "/api/runs/" + self.key

    def review(self, action, version=1, actor="Maya Chen", note="Reviewed evidence"):
        return self.client.post(
            self.path + "/review",
            json={"version": version, "actor": actor, "action": action, "note": note},
        )

    def test_demo(self):
        r = self.client.get("/api/runs/demo").json()
        self.assertEqual(len(r["report"]["cases"]), 12)
        self.assertNotIn("fallback", str(r["trace"]))

    def test_maker(self):
        self.assertEqual(self.review("Approve", actor="Anna Nowak").status_code, 403)

    def test_resubmit(self):
        self.assertEqual(self.review("Return").json()["state"], "Returned")
        self.assertEqual(self.review("Resubmit", 2).status_code, 403)
        self.assertEqual(
            self.review("Resubmit", 2, "Anna Nowak").json()["state"], "Pending"
        )
        r = self.review("Approve", 3).json()
        self.assertEqual(len(r["history"]), 4)
        self.assertEqual(r["state"], "Approved")

    def test_final(self):
        self.review("Approve")
        self.assertEqual(self.review("Return", 2).status_code, 409)

    def test_stale(self):
        self.review("Return")
        self.assertEqual(self.review("Approve").status_code, 409)

    def test_race(self):
        def vote(actor):
            from fastapi import HTTPException

            try:
                store.decide(
                    self.key,
                    Decision(
                        actor=actor, version=1, action="Approve", note="Review complete"
                    ),
                )
            except HTTPException as e:
                return e.status_code
            return 200

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(
                sorted(pool.map(vote, ["Maya Chen", "Leon Park"])), [200, 409]
            )
        self.assertEqual(len(store.read(self.key)["history"]), 2)

    def test_note(self):
        self.assertEqual(self.review("Approve", note="    ").status_code, 422)

    def test_partial(self):
        self.assertEqual(
            self.client.post(
                "/api/runs", json={"actor": "Maya Chen", "bank": A}
            ).status_code,
            400,
        )

    def test_invalid(self):
        self.assertEqual(
            self.client.post(
                "/api/runs", json={"actor": "Maya Chen", "bank": A, "ledger": "oops"}
            ).status_code,
            400,
        )

    def test_origin(self):
        self.assertEqual(
            self.client.get(self.path, headers={"Origin": "http://other"}).status_code,
            403,
        )

    def test_missing(self):
        self.assertEqual(self.client.get("/api/runs/404").status_code, 404)

    def test_no_implicit_consent(self):
        self.assertEqual(
            self.client.post(
                "/api/runs", json={"actor": "Maya Chen", "cloud": "yes"}
            ).status_code,
            422,
        )
