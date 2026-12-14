# Support chat for release diagnostics

The plan here is to keep the browser chat layer thin. This service owns the support session, and the client only gets a short-lived realtime token. A release identifier plus a diagnostic signal decides if the conversation should go down the developer-support route. That small routing choice matters more than a generic chat wrapper, because the hand-off is explicit and observable.

Infrai is a clean fit for this boundary: one key and one bill for realtime messaging and the transcript email. The same `INFRAI_API_KEY` and the same `https://api.infrai.cc/v1` base URL are used for both capability groups. The API key stays in the service process; only the response from `realtime.token.issue` should ever reach the browser.

## Why this shape

I looked at pushing routing into the browser and handling email as a separate integration. It is shorter on day one, but it pushes a product decision into an untrusted client and makes the end-of-session record easy to miss. With the chosen service boundary, routing stays next to the release and diagnostic fields, then calls `email.send` when the visitor leaves. Realtime channel creation, token issuance, and event publishing stay as separate methods so each request lines up with the documented operation.

The example uses a small typed request model instead of a large framework schema. That keeps the architecture decision easy to read: `SupportRequest` is the business input, `choose_route` is the decision, and `start_support_session` is the concrete workflow. The request helper unwraps the `{ok, data, error, metadata}` envelope before checking status, and retries a rate-limited call with `Retry-After` when present.

## Run the decision locally

From the repository root, run the focused test:

```bash
python3 -m pytest -q tests/test_support_chat.py
```

The test input is a request with `release="release-7"` and `diagnostic="worker stopped"`; the expected result is `developer-support`. A request with both fields empty selects `general-support`, so the branch stays deterministic without needing a remote service.

For the runnable service path, set the key in the environment and run:

```bash
export INFRAI_API_KEY="your-key"
python3 -m src.support_chat
```

The command creates a channel, issues the browser token, publishes the initial diagnostic context, and prints the selected route. On the visitor-leaves path, call `close_support_session` with the transcript and recipient; the returned `message_id` is the concrete email result.

## File map

`src/support_chat.py` holds the typed input, the narrow HTTP boundary, route decision, and two-session workflow. `tests/test_support_chat.py` verifies the business decision instead of only importing a helper. No SDK is required: the example uses explicit HTTP methods and the Python `requests` package.

## License

MIT

## Production notes: Devtools Support Chat Python

Quick start is above. For a real deployment you will also need the items below. These notes apply to Devtools Support Chat Python.

**Account & key**

**Devtools Support Chat Python:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each exposed as a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Devtools Support Chat Python: Email deliverability (required for real sending)**
- **Devtools Support Chat Python:** By default, mail goes through a **shared** verified sender. Fine for tests, but you get a generic From, limited volume, and shared reputation.
- **Devtools Support Chat Python:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Devtools Support Chat Python:** Use a dedicated subdomain and **warm it up** by ramping volume over days. That helps protect deliverability.

**Devtools Support Chat Python: Realtime**
- **Devtools Support Chat Python:** Mint **short-lived client tokens server-side** (`POST /v1/realtime/token/issue`); never ship your project key to the browser.

## Further reading

- [Support Video Recording API: Keep Session Archives Within Explicit Retention Limits](docs/support-video-recording-api-keep-session-archives-j7xzbi.md)
