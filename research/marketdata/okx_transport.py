"""Finite public WebSocket handshakes and strictly routed upgrade controls.

No alternate endpoint, proxy, credential or retry of HTTP authorization denials.
Only whitelisted response metadata are retained; never exception strings,
response bodies, cookies or request headers.
"""

import json
import time

from research.marketdata import phase_recalibration as old

POLICY = dict(
    attempts=3,
    timeout_seconds=3,
    backoff_seconds=[1, 2],
    maximum_retry_after_seconds=10,
    retryable_http=[429, 500, 502, 503, 504],
    upgrade_code="64008",
    maximum_unplanned_reconnects=2,
)


def upgrade(raw):
    value = old.l2.decode(raw)
    if type(value) is not dict or value.get("event") != "notice":
        return False
    old.check(set(value) <= {"event", "code", "msg", "connId"})
    old.check(value.get("code") == "64008" and type(value.get("msg")) is str)
    old.check(0 < len(value["msg"]) <= 512)
    if "connId" in value:
        old.native.identifier(value["connId"])
    return True


def retry_after(headers):
    if type(headers) is not dict:
        return None
    for key, value in headers.items():
        if type(key) is str and key.lower() == "retry-after":
            if type(value) is str and value.isascii() and value.isdigit() and len(value) <= 6:
                return int(value)
            return -1
    return None


def connect(factory, journal, *, phase, deadline_ns=None, now=time.monotonic_ns, wait=time.sleep):
    from websocket import WebSocketBadStatusException, WebSocketTimeoutException

    for attempt in range(POLICY["attempts"]):
        started = now()
        if deadline_ns is not None and started >= deadline_ns:
            return None
        timeout = POLICY["timeout_seconds"]
        if deadline_ns is not None:
            timeout = min(timeout, (deadline_ns - started) / 1e9)
        socket = None
        row = dict(
            kind="handshake",
            phase=phase,
            attempt=attempt,
            started_ns=started,
            finished_ns=None,
            status="FAILED",
            error_class=None,
            http_status=None,
            retry_after_seconds=None,
            delay_seconds=0.0,
            retry=False,
            subscription_sent_ns=None,
        )
        try:
            socket = factory(old.LIMITS["endpoint"], timeout=timeout)
            if deadline_ns is not None and now() >= deadline_ns:
                raise TimeoutError("Window deadline expired before subscription")
            socket.send(json.dumps(old.shadow.source.PROFILE["feeds"][0]["subscribe"][0]))
            socket._cel_subscription_sent_ns = now()
            row["subscription_sent_ns"] = socket._cel_subscription_sent_ns
            socket.settimeout(0.002)
            row["status"] = "CONNECTED"
        except Exception as error:
            row["error_class"] = type(error).__name__
            if socket is not None:
                try:
                    socket.close(timeout=0.2)
                except Exception:
                    pass
            socket = None
            status = getattr(error, "status_code", None)
            row["http_status"] = status if type(status) is int and 100 <= status <= 599 else None
            ra = retry_after(getattr(error, "resp_headers", None))
            row["retry_after_seconds"] = ra if ra is not None and ra >= 0 else None
            row["retry_after_supported"] = ra != -1
            retryable = (
                isinstance(error, WebSocketBadStatusException)
                and status in POLICY["retryable_http"]
            ) or isinstance(error, (WebSocketTimeoutException, TimeoutError, ConnectionError))
            if ra == -1:
                retryable = False
            if retryable and attempt + 1 < POLICY["attempts"]:
                delay = POLICY["backoff_seconds"][attempt]
                if ra is not None:
                    if ra > POLICY["maximum_retry_after_seconds"]:
                        retryable = False
                    else:
                        delay = max(delay, ra)
                if retryable and (deadline_ns is None or now() + int(delay * 1e9) < deadline_ns):
                    row.update(retry=True, delay_seconds=float(delay))
        row["finished_ns"] = now()
        old.check(row["started_ns"] <= row["finished_ns"])
        journal.write(row)
        if socket is not None:
            return socket
        if not row["retry"]:
            return None
        wait(row["delay_seconds"])
    return None
