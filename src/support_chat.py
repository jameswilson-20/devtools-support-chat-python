"""Small support-chat service boundary for a developer-tools product."""

from __future__ import annotations

from dataclasses import dataclass
import os
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import requests


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class SupportRequest:
    visitor_id: str
    question: str
    release: str
    diagnostic: str


class InfraiClient:
    def __init__(self, key: str | None = None, session: requests.Session | None = None):
        import requests

        self.key = key or os.environ["INFRAI_API_KEY"]
        self.base_url = "https://api.infrai.cc/v1"
        self.session = session or requests.Session()
        self._requests = requests

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        for attempt in range(3):
            response = self.session.request(
                method=method,
                url=f"{self.base_url}{path}",
                headers={"Authorization": f"Bearer {self.key}"},
                json=body,
                timeout=10,
            )
            envelope = response.json()
            if envelope.get("ok"):
                return envelope["data"]
            error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
            if response.status_code == 429 and attempt < 2:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 2**attempt
                time.sleep(delay)
                continue
            if response.status_code < 500:
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, response.status_code)
            raise self._requests.HTTPError(f"Infrai transport failure: {response.status_code}")
        raise self._requests.HTTPError("Infrai request retry limit reached")

    def create_channel(self, channel: str) -> dict[str, Any]:
        return self.request("POST", "/realtime/channel/create", {"channel": channel})

    def issue_token(self, client_id: str, channel: str) -> dict[str, Any]:
        return self.request("POST", "/realtime/token/issue", {"client_id": client_id, "channels": [channel], "capabilities": ["publish"], "ttl_seconds": 3600})

    def publish(self, channel: str, event: str, data: dict[str, Any], account_id: str) -> dict[str, Any]:
        return self.request("POST", "/realtime/publish", {"channel": channel, "event": event, "data": data, "account_id": account_id})

    def send_transcript(self, recipient: str, transcript: str) -> dict[str, Any]:
        return self.request("POST", "/email/send", {"to": recipient, "subject": "Support chat transcript", "body": transcript})


def choose_route(request: SupportRequest) -> str:
    """Keep release-specific diagnostics with an engineer, otherwise use support."""
    if request.release and request.diagnostic:
        return "developer-support"
    return "general-support"


def start_support_session(client: InfraiClient, request: SupportRequest) -> dict[str, Any]:
    channel = f"support-{request.visitor_id}"
    client.create_channel(channel)
    token = client.issue_token(request.visitor_id, channel)
    route = choose_route(request)
    client.publish(channel, "support.started", {"question": request.question, "release": request.release, "route": route}, request.visitor_id)
    return {"channel": channel, "token": token, "route": route}


def close_support_session(client: InfraiClient, request: SupportRequest, transcript: str, recipient: str) -> str:
    result = client.send_transcript(recipient, transcript)
    return result["message_id"]


def main() -> None:
    request = SupportRequest("visitor-42", "Why did this release fail?", "2026.10.25", "publish returned no deployment")
    client = InfraiClient()
    session = start_support_session(client, request)
    print(f"channel={session['channel']} route={session['route']}")
    print("The browser receives session['token'] from this service; the API key stays server-side.")


if __name__ == "__main__":
    main()
