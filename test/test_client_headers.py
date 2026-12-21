"""Every request to the Orchestrator and the Credential Manager says which client sent it.

The services count requests by client (fabrictestbed, LoomAI, ...) and by who asked (a user or an
agent). The default is a User-Agent naming this library; an application adds its own headers for
the whole process or for one block of work.
"""
import asyncio
import threading
import unittest

import requests

from fabrictestbed import __version__
from fabrictestbed.external_api import client_headers as ch
from fabrictestbed.external_api.credmgr_client import CredmgrClient
from fabrictestbed.external_api.orchestrator_client import OrchestratorClient


class FakeSession:
    def __init__(self, status=200, body=b'{"data": []}'):
        self.calls = []
        self.status = status
        self.body = body

    def request(self, method, url, **kwargs):
        self.calls.append(kwargs.get("headers") or {})
        r = requests.Response()
        r.status_code = self.status
        r._content = self.body
        r.headers["Content-Type"] = "application/json"
        return r


class ClientHeadersTest(unittest.TestCase):
    def setUp(self):
        ch.set_client_headers(None)
        self.addCleanup(ch.set_client_headers, None)

    def test_default_is_the_library_user_agent(self):
        self.assertEqual({"User-Agent": f"fabrictestbed/{__version__}"}, ch.get_client_headers())

    def test_process_headers_are_added_and_replaced(self):
        ch.set_client_headers({"X-LoomAI-Version": "0.10.1"})
        self.assertEqual("0.10.1", ch.get_client_headers()["X-LoomAI-Version"])
        ch.set_client_headers({"X-Other": "1"})
        self.assertNotIn("X-LoomAI-Version", ch.get_client_headers())

    def test_context_headers_override_and_end_with_the_block(self):
        ch.set_client_headers({"X-LoomAI-Actor": "user"})
        with ch.client_headers({"X-LoomAI-Actor": "agent"}):
            self.assertEqual("agent", ch.get_client_headers()["X-LoomAI-Actor"])
            with ch.client_headers({"X-Op": "1"}):
                self.assertEqual({"agent", "1"}, {ch.get_client_headers()["X-LoomAI-Actor"],
                                                  ch.get_client_headers()["X-Op"]})
            self.assertNotIn("X-Op", ch.get_client_headers())
        self.assertEqual("user", ch.get_client_headers()["X-LoomAI-Actor"])

    def test_context_headers_stay_in_their_thread(self):
        seen = {}
        inside = threading.Event()
        release = threading.Event()

        def agent():
            with ch.client_headers({"X-LoomAI-Actor": "agent"}):
                inside.set()
                release.wait(5)
                seen["agent"] = ch.get_client_headers().get("X-LoomAI-Actor")

        t = threading.Thread(target=agent)
        t.start()
        inside.wait(5)
        seen["main"] = ch.get_client_headers().get("X-LoomAI-Actor")
        release.set()
        t.join(5)
        self.assertEqual({"agent": "agent", "main": None}, seen)

    def test_context_headers_follow_asyncio_to_thread(self):
        async def run():
            with ch.client_headers({"X-LoomAI-Actor": "agent"}):
                return await asyncio.to_thread(lambda: ch.get_client_headers().get("X-LoomAI-Actor"))
        self.assertEqual("agent", asyncio.run(run()))

    def test_line_breaks_are_refused(self):
        with self.assertRaises(ValueError):
            ch.set_client_headers({"X-Bad": "a\r\nInjected: 1"})
        with self.assertRaises(ValueError):
            with ch.client_headers({"X-Bad": "a\nb"}):
                pass

    def test_orchestrator_requests_carry_the_headers(self):
        client = OrchestratorClient("orchestrator.example.org")
        client.session = FakeSession()
        ch.set_client_headers({"X-LoomAI-Version": "0.10.1"})
        with ch.client_headers({"X-LoomAI-Actor": "agent"}):
            client._req("GET", "/version", token="t")
        sent = client.session.calls[0]
        self.assertEqual(f"fabrictestbed/{__version__}", sent["User-Agent"])
        self.assertEqual("0.10.1", sent["X-LoomAI-Version"])
        self.assertEqual("agent", sent["X-LoomAI-Actor"])
        self.assertEqual("Bearer t", sent["Authorization"])

    def test_credmgr_requests_carry_the_headers(self):
        client = CredmgrClient("cm.example.org")
        client.session = FakeSession()
        ch.set_client_headers({"X-LoomAI-Version": "0.10.1"})
        client._req("GET", "/version", headers={"Authorization": "Bearer t"})
        sent = client.session.calls[0]
        self.assertEqual(f"fabrictestbed/{__version__}", sent["User-Agent"])
        self.assertEqual("0.10.1", sent["X-LoomAI-Version"])
        self.assertEqual("Bearer t", sent["Authorization"])
        self.assertEqual("application/json", sent["Accept"])


if __name__ == "__main__":
    unittest.main()
