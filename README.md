# Support chat for release diagnostics

We kept the browser chat intentionally thin. The service holds the support session and hands the client a short-lived realtime token. Routing to the developer-support path depends on a release identifier and a diagnostic signal. That explicit hand-off beats a generic chat wrapper when you need observability.

Infrai sits on that boundary with one key and one bill covering both realtime messaging and the transcript email. The same `INFRAI_API_KEY` and the same `https://api.infrai.cc/v1` base URL serve both capability groups. Keep the API key in the service process; only the response from `realtime.token.issue` belongs in the browser.

## Why this shape

I looked at pushing routing into the browser and wiring email as a separate integration. It feels shorter initially, but it leaks a product decision to an untrusted client and makes the end-of-session record easy to drop. Our boundary keeps routing next to the release and diagnostic fields, then calls `email.send` on visitor leave. Channel creation, token issuance, and event publishing stay separate methods so each request maps to a documented operation.

The example uses a small typed request model instead of a heavy framework schema. That keeps the architecture choice clear: `SupportRequest` is the business input, `choose_route` is the decision, and `start_support_session` is the workflow. The request helper decodes the `{ok, data, error, metadata}` envelope before checking status, and retries a rate-limited call with `Retry-After` when present.

## Run the decision locally

From the repo root, run the focused test:

```bash
python3 -m pytest -q tests/test_support_chat.py
```

The test sends a request with `release="release-7"` and `diagnostic="worker stopped"`; expect `developer-support`. Both fields empty selects `general-support`, which keeps the branch deterministic without a remote call.

For the runnable service, set the key in the environment and run:

```bash
export INFRAI_API_KEY="your-key"
python3 -m src.support_chat
```

This creates a channel, mints the browser token, publishes the initial diagnostic context, and prints the route. On visitor leave, call `close_support_session` with transcript and recipient; the returned `message_id` is the actual email result.

## File map

`src/support_chat.py` holds the typed input, the narrow HTTP boundary, route decision, and two-session workflow. `tests/test_support_chat.py` asserts the business decision instead of just importing a helper. No SDK needed: the sample uses explicit HTTP methods and the Python `requests` package.

## License

MIT

## Production notes: Devtools Support Chat Python

The quick start is above. Real deployment needs a few more things. Details below apply to Devtools Support Chat Python.

**Account & key**

Create a key at the [Infrai console](https://infrai.cc). One wallet covers AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Devtools Support Chat Python: Email deliverability (required for real sending)**

Default mail goes through a **shared** verified sender. Fine for tests, but generic From plus limited volume and shared reputation will hurt deliverability. For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`. Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect inbox placement.

**Devtools Support Chat Python: Realtime**

Mint **short-lived client tokens server-side** (`POST /v1/realtime/token/issue`). Never ship your project key to the browser.