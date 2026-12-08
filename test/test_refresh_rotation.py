"""A failed refresh must not cost the user their refresh token.

The Credential Manager exchanges the single-use refresh token before it
issues the FABRIC token. If that second step fails (e.g. the project is not
active) the token that was sent is spent, and the replacement comes back in
the X-Refresh-Token response header.
"""
import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

import requests

from fabrictestbed.external_api.credmgr_client import CredmgrClient, CredMgrHTTPError


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


def response(status, body, headers=None):
    r = requests.Response()
    r.status_code = status
    r._content = json.dumps(body).encode()
    r.headers.update(headers or {})
    return r


REFUSED = {"errors": [{"details": "Project X is not active!"}], "size": 1, "type": "error"}


class RefreshRotationTest(unittest.TestCase):
    def client(self, resp):
        c = CredmgrClient("cm.invalid", retries=0)
        c.session = FakeSession(resp)
        return c

    def refresh(self, client, file_path=None):
        return client.refresh(refresh_token="OLD", project_id="p1", file_path=file_path)

    def test_replacement_token_is_saved_and_the_rest_of_the_file_kept(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "tokens.json"
            path.write_text(json.dumps({"id_token": "ID", "refresh_token": "OLD", "created_at": "t"}))
            client = self.client(response(403, REFUSED, {"X-Refresh-Token": "NEW"}))
            with self.assertRaises(CredMgrHTTPError) as ctx:
                self.refresh(client, path)
            self.assertEqual(ctx.exception.status_code, 403)
            self.assertEqual(ctx.exception.refresh_token, "NEW")
            self.assertEqual(json.loads(path.read_text()),
                             {"id_token": "ID", "refresh_token": "NEW", "created_at": "t"})

    def test_replacement_token_is_saved_when_there_is_no_file_yet(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "sub" / "tokens.json"
            with self.assertRaises(CredMgrHTTPError):
                self.refresh(self.client(response(500, REFUSED, {"X-Refresh-Token": "NEW"})), path)
            self.assertEqual(json.loads(path.read_text()), {"refresh_token": "NEW"})

    def test_unreadable_token_file_is_replaced_not_fatal(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "tokens.json"
            path.write_text("{truncated")
            with self.assertRaises(CredMgrHTTPError):
                self.refresh(self.client(response(403, REFUSED, {"X-Refresh-Token": "NEW"})), path)
            self.assertEqual(json.loads(path.read_text()), {"refresh_token": "NEW"})

    def test_without_the_header_the_file_is_untouched(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "tokens.json"
            original = json.dumps({"id_token": "ID", "refresh_token": "OLD"})
            path.write_text(original)
            with self.assertRaises(CredMgrHTTPError) as ctx:
                self.refresh(self.client(response(401, REFUSED)), path)
            self.assertIsNone(ctx.exception.refresh_token)
            self.assertEqual(path.read_text(), original)

    def test_replacement_token_is_not_in_the_error_text(self):
        with self.assertRaises(CredMgrHTTPError) as ctx:
            self.refresh(self.client(response(403, REFUSED, {"X-Refresh-Token": "NEW-SECRET"})))
        self.assertEqual(ctx.exception.refresh_token, "NEW-SECRET")
        self.assertNotIn("NEW-SECRET", str(ctx.exception))
        self.assertNotIn("NEW-SECRET", repr(ctx.exception))

    def test_success_is_unchanged(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "tokens.json"
            data = {"id_token": "ID2", "refresh_token": "NEW", "created_at": "c", "expires_at": "e"}
            tokens = self.refresh(self.client(response(200, {"data": [data]})), path)
            self.assertEqual(tokens[0]["refresh_token"], "NEW")
            self.assertEqual(json.loads(path.read_text())["id_token"], "ID2")


class ManagerKeepsRotatedTokenTest(unittest.TestCase):
    def test_manager_continues_with_the_replacement(self):
        from fabrictestbed.fabric_manager_v2 import FabricManagerV2, FabricManagerException

        mgr = FabricManagerV2.__new__(FabricManagerV2)
        mgr._tokens = {"refresh_token": "OLD"}
        mgr.project_id, mgr.project_name, mgr.scope = "p1", None, "all"
        mgr.no_write, mgr.token_location = True, None

        class Credmgr:
            def refresh(self, **kwargs):
                raise CredMgrHTTPError(403, "HTTP request failed", json.dumps(REFUSED), refresh_token="NEW")

        mgr.credmgr = Credmgr()
        with self.assertRaises(FabricManagerException) as ctx:
            mgr.refresh_tokens()
        self.assertEqual(mgr._tokens["refresh_token"], "NEW")
        self.assertNotIn("NEW", str(ctx.exception).replace("NEW-", ""))
        self.assertIsInstance(ctx.exception.__cause__, CredMgrHTTPError)


if __name__ == "__main__":
    unittest.main()
