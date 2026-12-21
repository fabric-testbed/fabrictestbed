"""Minting an agent token through the Credential Manager (POST /tokens/create_agent)."""
import json
import unittest

import requests

from fabrictestbed.external_api.credmgr_client import (CredmgrClient, CredMgrError, CredMgrHTTPError,
                                                       CredMgrValidationError, TokenDTO)


class FakeSession:
    def __init__(self, status=200, body=None):
        self.calls = []
        self.status = status
        self.body = body if body is not None else {
            "data": [{"id_token": "agent.jwt.sig", "token_hash": "h1", "expires_at": "2026-12-22 01:00:00 +0000",
                      "state": "Valid", "created_at": "2026-12-21 21:00:00 +0000", "comment": "LoomAI agent"}],
            "type": "token", "size": 1, "status": 200}

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        r = requests.Response()
        r.status_code = self.status
        r._content = json.dumps(self.body).encode()
        r.headers["Content-Type"] = "application/json"
        return r


def client_with(session) -> CredmgrClient:
    c = CredmgrClient("cm.example.org")
    c.session = FakeSession(status=599)     # must not be used: minting is sent at most once
    c._session_once = session
    return c


class CreateAgentTokenTest(unittest.TestCase):
    def test_request_and_result(self):
        session = FakeSession()
        tok = client_with(session).create_agent_token(id_token="user.jwt", slices=["new", "s-1"],
                                                      lifetime_hours=2, comment="LoomAI agent token")
        method, url, kw = session.calls[0]
        self.assertEqual("POST", method)
        self.assertTrue(url.endswith("/credmgr/tokens/create_agent"))
        self.assertEqual("Bearer user.jwt", kw["headers"]["Authorization"])
        self.assertEqual({"slices": ["new", "s-1"], "lifetime": 2, "comment": "LoomAI agent token"}, kw["json"])
        self.assertEqual(("agent.jwt.sig", "h1"), (tok["id_token"], tok["token_hash"]))

    def test_dto_and_no_comment(self):
        session = FakeSession()
        tok = client_with(session).create_agent_token(id_token="u", slices=["new"], return_fmt="dto")
        self.assertIsInstance(tok, TokenDTO)
        self.assertNotIn("comment", session.calls[0][2]["json"])

    def test_validation(self):
        c = client_with(FakeSession())
        for kwargs in ({"id_token": "", "slices": ["new"]},
                       {"id_token": "u", "slices": []},
                       {"id_token": "u", "slices": "new"},
                       {"id_token": "u", "slices": ["new", ""]},
                       {"id_token": "u", "slices": [f"s{i}" for i in range(101)]},
                       {"id_token": "u", "slices": ["new"], "lifetime_hours": 0},
                       {"id_token": "u", "slices": ["new"], "comment": "short"}):
            with self.assertRaises(CredMgrValidationError, msg=kwargs):
                c.create_agent_token(**kwargs)
        self.assertEqual([], c._session_once.calls)

    def test_refused_and_empty(self):
        with self.assertRaises(CredMgrHTTPError):
            client_with(FakeSession(status=403, body={"errors": [{"details": "no"}]})).create_agent_token(
                id_token="u", slices=["new"])
        with self.assertRaises(CredMgrError):
            client_with(FakeSession(body={"data": []})).create_agent_token(id_token="u", slices=["new"])

    def test_manager_uses_its_token(self):
        from fabrictestbed.fabric_manager_v2 import FabricManagerV2
        mgr = FabricManagerV2.__new__(FabricManagerV2)
        session = FakeSession()
        mgr.credmgr = client_with(session)
        mgr.ensure_valid_id_token = lambda id_token=None: id_token or "stored.jwt"
        tok = mgr.create_agent_token(slices=["new"])
        self.assertEqual("Bearer stored.jwt", session.calls[0][2]["headers"]["Authorization"])
        self.assertEqual("agent.jwt.sig", tok["id_token"])


if __name__ == "__main__":
    unittest.main()
