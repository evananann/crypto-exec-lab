"""Chart computation stays serialized; response delivery does not retain its lock."""

from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from research.bot import (
    bootstrap_diagnostic as bootstrap,
    execution_attribution as execution,
    server,
)


def get(base, path, primary=False):
    request = Request(base + path, headers={"X-Primary-Response": "1"} if primary else {})
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=10) as response:
            return response.status, response.read()
    except HTTPError as error:
        with error:
            return error.code, error.read()


def stubbed(stack, failing=None):
    for name, module in (("execution", execution), ("bootstrap", bootstrap)):
        if name == failing:
            stack.enter_context(
                patch.object(module, "verify", side_effect=ValueError("private-source-path"))
            )
        else:
            stack.enter_context(patch.object(module, "verify", return_value={}))
        stack.enter_context(
            patch.object(module, "render", return_value=("text", "<html>ready</html>"))
        )
    stack.enter_context(patch.object(execution, "chart", return_value="<svg/>"))


class ResponseLifecycleTests(unittest.TestCase):
    def test_completed_success_and_failure_release_chart_lock_before_response_io(self):
        for path, module in (
            ("/execution-attribution.html", "execution"),
            ("/bootstrap-diagnostic", "bootstrap"),
            ("/bootstrap-diagnostic.html", "bootstrap"),
        ):
            for fails in (False, True):
                with (
                    self.subTest(path=path, fails=fails),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    ready, release = Event(), Event()
                    handler = server.handler(Path(directory))
                    original_send = handler.send

                    def delayed_send(self, status, body, mime="application/json"):
                        if self.headers.get("X-Primary-Response") == "1":
                            ready.set()
                            release.wait(10)
                        original_send(self, status, body, mime)

                    handler.send = delayed_send
                    host = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                    listener = Thread(target=host.serve_forever, daemon=True)
                    listener.start()
                    base = f"http://127.0.0.1:{host.server_port}"
                    replies = []
                    with ExitStack() as stack:
                        stubbed(stack, module if fails else None)
                        reader = Thread(target=lambda: replies.append(get(base, path, True)))
                        try:
                            reader.start()
                            self.assertTrue(ready.wait(5))
                            secondary = (
                                "/bootstrap-diagnostic"
                                if module == "execution"
                                else "/execution-attribution.html"
                            )
                            self.assertEqual(get(base, secondary)[0], 200)
                        finally:
                            release.set()
                            reader.join(5)
                            host.shutdown()
                            host.server_close()
                            listener.join(5)
                        self.assertFalse(reader.is_alive())
                        self.assertEqual(
                            replies[0][0], (409 if module == "execution" else 400) if fails else 200
                        )
                        self.assertNotIn(b"private-source-path", replies[0][1])

    def test_actual_cross_route_chart_computation_is_still_exclusive(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            stubbed(stack)
            entered, release = Event(), Event()

            def delayed(_):
                entered.set()
                if not release.wait(5):
                    raise ValueError("test timeout")
                return {}

            stack.enter_context(patch.object(execution, "verify", side_effect=delayed))
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(Path(directory)))
            listener = Thread(target=host.serve_forever, daemon=True)
            listener.start()
            base = f"http://127.0.0.1:{host.server_port}"
            replies = []
            reader = Thread(target=lambda: replies.append(get(base, "/execution-attribution.html")))
            try:
                reader.start()
                self.assertTrue(entered.wait(5))
                status, body = get(base, "/bootstrap-diagnostic")
                self.assertEqual(status, 409)
                self.assertIn(b"already running", body)
            finally:
                release.set()
                reader.join(5)
                host.shutdown()
                host.server_close()
                listener.join(5)
            self.assertFalse(reader.is_alive())
            self.assertEqual(replies[0][0], 200)


if __name__ == "__main__":
    unittest.main()
