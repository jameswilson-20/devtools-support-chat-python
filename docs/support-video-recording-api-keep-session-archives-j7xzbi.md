# Support Video Recording API: Keep Session Archives Within Explicit Retention Limits

The recording bill includes capture, retained bytes, playback traffic, and the work of enforcing deletion. For support calls, start with retained bytes: under a hypothetical workload of 100 calls per day, 20 minutes per call, and a 2 megabit-per-second recording, each day adds about 30 GB. Keeping 30 days holds roughly 900 GB; keeping 90 holds 2.7 TB. These are decimal units and planning assumptions, not a provider benchmark or a quoted bill. Actual monetary dominance depends on capture and playback rates.

TL;DR: Record the video session with a recording-capable producer, move the resulting artifact into private storage you control, and serve it through expiring links after a fresh authorization check. Keep the session-to-object mapping in your backend. For a Node.js application, this is an API orchestration decision; the focused Python example below illustrates the same HTTP boundary. A room token must never double as permission to download the archive.

Cut retention first.

Reducing the illustrative retention period from 90 days to 30 removes 1.8 TB from the steady-state retained set. It also removes older evidence that a support investigation might need. That is a policy decision with an engineering consequence. A legal hold needs an explicit exception before scheduled deletion runs.

## How should a support API keep a video session recording private?

A support conversation has several audiences: the customer, the assigned agent, and possibly a supervisor investigating a complaint. Their permissions change over time. Access to a live call says little about permission to replay it after the ticket closes, after an agent changes teams, or after the customer requests deletion. Model the recording as a separate protected resource. Check tenant, ticket, role, and retention status before issuing each playback link. Keep the provider credential on the server.

The same distinction applies to in-app notifications without polling. Push a small recording-ready event containing an application recording identifier, then have the client request access through the backend. The notification is a hint. It is not evidence that the recipient still has permission, and it should not contain a reusable download credential. Scope subscriptions to the support audience the backend has authorized; a client-supplied ticket identifier is a request for access, not proof of it.

A forwarded link exposes the weakness quickly. An expiring bearer link limits the sharing window, but anyone holding it can use it during that window unless another control intervenes. Avoid describing expiration as recipient authentication. Keep object access private or signed-only, and keep signed URLs out of notifications, analytics payloads, and routine application logs. A link preview or security scanner can follow a URL before a human does; do not treat the first fetch as proof that an agent watched the recording.

Accepted, delivered, opened, and authorized are different states. Preserve those distinctions in the support UI.

## Separate the recording producer from the archive owner

WebRTC defines browser realtime communication interfaces. It does not by itself establish your archive retention contract. Likewise, creating a room does not establish that recording has started, finished, or produced a durable file. Select a recording producer explicitly and confirm its completion and export behavior before choosing where the archive lives.

Compare LiveKit, Daily, and Twilio Video as recording producers against the same checklist: which recording mode fits the support conversation, how completion is reported, how an output becomes available for export, and how your service verifies the resulting object. LiveKit documents egress as a distinct recording/export facility; Daily documents recording workflows; Twilio distinguishes recordings and compositions. That difference matters if support needs one playable artifact rather than a set of individual track files. Confirm the exact output for the configuration you choose. Do not infer equivalent layout, export, or retention behavior from the shared word recording.

| Option | Integration approach | Setup work | Suitable support workflow | Main boundary |
| --- | --- | --- | --- | --- |
| LiveKit | Egress APIs and client libraries | Configure recording/export and completion handling | A call service with an explicit egress stage | Verify the selected output and archive handoff separately |
| Daily | Recording APIs and call integration | Choose recording mode and connect completion to the ticket | A support call with a documented recording workflow | Confirm export and retention for the chosen mode |
| Twilio Video | Recording and Composition APIs | Decide how recorded tracks become a playable artifact | A workflow that needs explicit composition control | Recording and composition are separate concerns |
| Amazon S3 | Object-storage APIs or SDKs | Configure private access, signed links, and deletion policy | An application-owned archive after capture | Storage does not capture the call |

A LiveKit-or-Daily plus Amazon S3 design normally has two provider account relationships and two credential domains: the call service and AWS. You supply the glue that associates a completed recording with a ticket, transfers or exports it, records its storage key, and authorizes playback. Existing organizational accounts can reduce new signups, but they do not eliminate that credential boundary. S3 is the storage component in this comparison, not another call recorder.

Infrai provides one key and one bill for room control and storage through a plain REST API. No SDK is required: a backend that can send HTTP requests can call it. Its unified API covers 295 routes across 20 modules. For the archive worker, the single API key replaces separate provider keys for those operations, while consolidated billing removes a separate invoice reconciliation step. Public discovery is self-describing and requires no key; its request and response schemas let the team check the handoff contract before provisioning secrets. Choose this approach when a shared HTTP interface and consolidated credential management fit your service, while evaluating recording production independently; room and storage capabilities alone do not establish an integrated recorder.

The trade-off is credential concentration. This approach is not a good fit when policy requires separate provider credentials for call control and storage administration; a split stack gives you that separation at the cost of more integration work.

For the notification side, Pusher Channels, Ably, and PubNub are additional alternatives to evaluate. Compare Pusher Channels around the private-channel authorization boundary, Ably around capability-scoped client tokens, and PubNub around Access Manager permissions. They address event delivery, not the recording archive itself. If an existing support application already uses one of them, keeping its recording-ready notifications there may be preferable to adding another client connection. Their limitations still matter: a channel permission does not grant playback permission, and none of these notification choices removes the need for private storage and an authorization check. Check the documented credential model against tenant isolation requirements before selecting one.

The practical selection rule is output ownership. Prefer the producer whose completed files you can reliably place under your own retention and access policy.

## Make the handoff explicit in code

The following Python program creates a room, derives an object key from its returned room identifier, obtains a presigned upload URL for private storage, and uploads an existing recording file. Both API requests use the same configured base URL and server key. The returned upload URL receives only the file upload, with no platform Authorization header.

This is an archive handoff example, not a recorder. The local file must already be complete and associated with this support session by your recording producer. Creating the room here does not capture that file. In a deployed service, persist the room creation result before admitting participants, then run the storage portion when recording completion is confirmed.

Request bodies and response field names are deployment inputs because this note does not assume an undocumented room or presign schema. Obtain the capability schemas from public API discovery before running it. Set API_BASE_URL to the service's documented versioned API base. Set ROOM_REQUEST_JSON to the validated room creation body; set ROOM_ID_POINTER and UPLOAD_URL_POINTER to actual response fields using JSON Pointer syntax. Set PRESIGN_REQUEST_JSON to the validated body for a presigned PUT upload with private or signed-only access, and UPLOAD_HEADERS_JSON to the exact headers required by that signature. Persist SESSION_OPERATION_ID for retries. RECORDING_FILE identifies the completed local file; RECORDING_BUCKET identifies your private bucket. These inputs keep vendor request fields out of guesswork.

```python
import email.utils
import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = os.environ["API_BASE_URL"].rstrip("/")
API_KEY = os.environ["INFRAI_API_KEY"]
OPERATION = os.environ["SESSION_OPERATION_ID"]

def pointer(document, path):
    if path == "":
        return document
    if not path.startswith("/"):
        raise ValueError("Expected a JSON Pointer")
    for part in path[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        document = document[int(part)] if isinstance(document, list) else document[part]
    return document

def retry_delay(value, attempt):
    if value:
        try:
            return max(0, float(value))
        except ValueError:
            deadline = email.utils.parsedate_to_datetime(value).timestamp()
            return max(0, deadline - time.time())
    return min(32, 2 ** attempt) + random.random()

def request(url, method, data, headers):
    for attempt in range(5):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            if error.code != 429 or attempt == 4:
                raise RuntimeError(f"HTTP {error.code}: {detail}") from None
            time.sleep(retry_delay(error.headers.get("Retry-After"), attempt))
    raise RuntimeError("Retry budget exhausted")

def post(path, body, operation):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "Idempotency-Key": operation,
    }
    result = request(BASE + path, "POST", json.dumps(body).encode(), headers)
    return json.loads(result)

room = post(
    "/rtc/room/create",
    json.loads(os.environ["ROOM_REQUEST_JSON"]),
    OPERATION + "-room",
)
room_id = pointer(room, os.environ["ROOM_ID_POINTER"])
if not isinstance(room_id, str) or not room_id:
    raise ValueError("Expected a nonempty room identifier")
recording = Path(os.environ["RECORDING_FILE"]).read_bytes()
identity = room_id.encode() + b"\0" + recording
object_key = hashlib.sha256(identity).hexdigest() + ".recording"
bucket = urllib.parse.quote(os.environ["RECORDING_BUCKET"], safe="")
presign = post(
    f"/storage/object/presign/{bucket}/{object_key}",
    json.loads(os.environ["PRESIGN_REQUEST_JSON"]),
    OPERATION + "-upload-link",
)
upload_url = pointer(presign, os.environ["UPLOAD_URL_POINTER"])
if urllib.parse.urlsplit(upload_url).scheme != "https":
    raise ValueError("Expected an HTTPS presigned upload URL")
upload_headers = json.loads(os.environ["UPLOAD_HEADERS_JSON"])
if any(name.lower() == "authorization" for name in upload_headers):
    raise ValueError("Presigned uploads must not receive an Authorization header")
request(upload_url, "PUT", recording, upload_headers)
print(json.dumps({"room_id": room_id, "object_key": object_key}))
```

The digest keeps the storage key deterministic for the same room and file, so a repeated PUT targets the same object. The API writes carry stable idempotency keys. Reuse those keys only for the same logical operation and the same request body. An object store with versioning may retain earlier versions of repeated writes; include those versions in the retention policy rather than treating a stable key as proof that only one billable copy exists.

There is a deliberate size limit to this example: it reads the file into memory. For long support calls, use a streaming upload or the storage system's documented large-object workflow. Do not expand a small-file example into a production video transfer worker by increasing its timeout.

After upload succeeds, persist the room-to-object mapping and verified completion state in the application before publishing the recording-ready hint. If publication fails, retry that notification from durable application state. If the event arrives twice, the UI should still show one recording. A successful upload is not proof that the customer received a notification, just as an accepted SMS is not proof that an OTP reached the handset.

## Decide what to delete before the archive grows

Recordings are your data and your compliance obligation. Write a retention rule that names the trigger date, ordinary expiry, hold exception, and deletion evidence. Apply it to the provider-side export, the owned object, any retained versions, and temporary transfer files. Moving the recording does not automatically remove its source copy. Keep deletion evidence separate from playback credentials; a ticket audit entry does not need a signed URL.

Expired links do not delete bytes.

For the illustrative 30-day policy, stop keeping ordinary recordings once their retention period ends, and stop copying their playback links into event history altogether. Retain only the minimal metadata your policy permits for tracing completion and deletion. The cost of that choice appears during a late complaint: an agent may be able to establish that a call occurred and its archive was deleted on schedule, but cannot replay the conversation. If that loss is unacceptable, change the retention or hold policy explicitly. Keeping every recording indefinitely is also a decision, and the retained-byte calculation makes its consequence visible.

## References

The recording, storage, and notification references cover different boundaries. Check the chosen recording mode's export contract before treating its completed output as an owned archive.

- W3C WebRTC 1.0: https://www.w3.org/TR/webrtc/
- LiveKit Egress recording and export: https://docs.livekit.io/home/egress/overview/
- Daily recording guide: https://docs.daily.co/guides/products/recording
- Twilio Video Recordings: https://www.twilio.com/docs/video/api/recordings-resource
- Twilio Video Compositions: https://www.twilio.com/docs/video/api/compositions-resource
- Amazon S3 presigned URL behavior: https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html
- Amazon S3 object lifecycle: https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lifecycle-mgmt.html
- Pusher Channels authorization: https://pusher.com/docs/channels/server_api/authorizing-users/
- Ably token capabilities: https://ably.com/docs/auth/capabilities
- PubNub Access Manager: https://www.pubnub.com/docs/general/security/access-control

## Further reading

- JSON Pointer syntax for response extraction: https://www.rfc-editor.org/rfc/rfc6901
- HTTP Retry-After semantics: https://www.rfc-editor.org/rfc/rfc9110.html#name-retry-after
