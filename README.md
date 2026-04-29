# twilio-python

[![Tests](https://github.com/twilio/twilio-python/actions/workflows/test-and-deploy.yml/badge.svg)](https://github.com/twilio/twilio-python/actions/workflows/test-and-deploy.yml)
[![PyPI](https://img.shields.io/pypi/v/twilio.svg)](https://pypi.python.org/pypi/twilio)
[![PyPI](https://img.shields.io/pypi/pyversions/twilio.svg)](https://pypi.python.org/pypi/twilio)

The official Python SDK for the [Twilio API](https://www.twilio.com/docs/api). Send SMS, make calls, build IVRs, generate TwiML, verify phone numbers, and access every Twilio service — all from Python.

## Documentation

The documentation for the Twilio API can be found [here][apidocs].

The Python library documentation can be found [here][libdocs].

## Versions

`twilio-python` uses a modified version of [Semantic Versioning](https://semver.org) for all changes. [See this document](VERSIONS.md) for details.

### Supported Python Versions

- Python 3.7
- Python 3.8
- Python 3.9
- Python 3.10
- Python 3.11
- Python 3.12
- Python 3.13

---

## Installation

```shell
pip3 install twilio
```

If pip install fails on Windows, check the path length of the directory. If it is greater 260 characters then enable [Long Paths](https://docs.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation) or choose other shorter location.

Don't have pip installed? Try installing it:

```shell
curl https://bootstrap.pypa.io/get-pip.py | python
```

Or install from source:

```shell
python3 setup.py install
```

> **Info**
> If you see a Permission Denied error, try running the above commands with `sudo`.

---

## Quick Start

```python
from twilio.rest import Client

client = Client("ACXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX", "your_auth_token")

message = client.messages.create(
    to="+15558675309",
    from_="+15017250604",
    body="Hello from Python!")

print(message.sid)
```

> **Warning**
> Never hardcode credentials in production code. Use environment variables instead — see [API Credentials](#api-credentials) below.

---

## API Credentials

**Account SID and Auth Token** (from [console.twilio.com](https://console.twilio.com)):

```python
from twilio.rest import Client

client = Client("ACXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX", "your_auth_token")
```

**API Key and Secret:**

```python
client = Client(api_key, api_secret, account_sid)
```

**Environment variables** (recommended for production):

```shell
export TWILIO_ACCOUNT_SID=ACXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
export TWILIO_AUTH_TOKEN=your_auth_token
```

```python
from twilio.rest import Client
client = Client()  # reads from environment automatically
```

---

## Core Usage

### Send an SMS

```python
message = client.messages.create(
    to="+15558675309",
    from_="+15017250604",
    body="Hello!")
print(message.sid)
```

### Make a Call

```python
call = client.calls.create(
    to="+15558675309",
    from_="+15017250604",
    url="http://demo.twilio.com/docs/voice.xml")
print(call.sid)
```

### Fetch an Existing Resource

```python
call = client.calls.get("CA42ed11f93dc08b952027ffbc406d0868")
print(call.status)
```

### Iterate Through Records

`list` fetches all records eagerly; `stream` is a lazy iterator that pages on demand.

```python
# Eager — returns a list
messages = client.messages.list(limit=20)

# Lazy — iterates one page at a time
for msg in client.messages.stream(limit=100):
    print(msg.body)
```

---

## Asynchronous Requests

Pass an `AsyncTwilioHttpClient` to use the `_async` variants of every method:

```python
import asyncio
from twilio.http.async_http_client import AsyncTwilioHttpClient
from twilio.rest import Client

async def main():
    http_client = AsyncTwilioHttpClient()
    client = Client("ACXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX", "your_auth_token",
                    http_client=http_client)

    message = await client.messages.create_async(
        to="+15558675309", from_="+15017250604", body="Hello async!")
    print(message.sid)

asyncio.run(main())
```

---

## Retry Handling

### Automatic Rate-Limit Retry (HTTP 429)

The client can automatically back off and retry when Twilio rate-limits a request.
It reads the `Retry-After` header (supports both integer-seconds and HTTP-date formats)
and sleeps for that duration before retrying.

```python
# Retry up to 3 times on HTTP 429
client = Client(account_sid, auth_token, max_retries_on_429=3)
```

After all retries are exhausted the final 429 response is returned as-is.
`RateLimitException` is available if you want to raise it explicitly:

```python
from twilio.base.exceptions import RateLimitException

try:
    client.messages.create(...)
except RateLimitException as e:
    print(f"Rate limited. Retry-After: {e.retry_after}s")
```

### Automatic Transient Error Retry (5xx)

Retry automatically on temporary server errors (500, 502, 503, 504) using
exponential backoff (1s, 2s, 4s, ...):

```python
# Retry up to 3 times on 5xx errors
client = Client(account_sid, auth_token, max_retries_on_error=3)
```

Both retry options can be combined:

```python
client = Client(
    account_sid, auth_token,
    max_retries_on_429=3,
    max_retries_on_error=2,
)
```

For full control, pass a pre-configured HTTP client:

```python
from twilio.http.http_client import TwilioHttpClient

http_client = TwilioHttpClient(
    max_retries_on_429=5,
    max_retries_on_error=3,
    timeout=30,
)
client = Client(account_sid, auth_token, http_client=http_client)
```

---

## Webhook Validation and Parsing

### Validate a Webhook Signature

```python
from twilio.request_validator import RequestValidator

validator = RequestValidator(auth_token)

# Returns True if the request is genuine
is_valid = validator.validate(
    uri="https://example.com/webhook",
    params=request.form,
    signature=request.headers["X-Twilio-Signature"],
)
```

### Typed Webhook Event Models

Parse raw webhook payloads into typed dicts with documented fields:

```python
from twilio.webhooks import WebhookEventType, parse_webhook

# Returns a typed InboundSmsEvent dict
event = parse_webhook(request.form, WebhookEventType.INBOUND_SMS)
print(event["From"])   # "+15551234567"
print(event["Body"])   # "Hello!"
```

Available event types:

| Constant | Use case |
|---|---|
| `WebhookEventType.INBOUND_SMS` | Inbound SMS/MMS to your number |
| `WebhookEventType.SMS_STATUS_CALLBACK` | Outbound message status change |
| `WebhookEventType.VOICE_CALL` | Inbound voice call |
| `WebhookEventType.VOICE_STATUS_CALLBACK` | Call status change |

### One-Step Validate and Parse

Validate the signature and return the typed event in a single call:

```python
from twilio.webhooks import WebhookEventType

event = validator.validate_and_parse(
    uri="https://example.com/webhook",
    params=request.form,
    signature=request.headers["X-Twilio-Signature"],
    event_type=WebhookEventType.INBOUND_SMS,
)
# Raises ValueError if signature is invalid
print(event["Body"])
```

---

## Middleware Hooks

Inject custom logic before every request or after every response — useful for
logging, metrics, correlation IDs, or custom headers — without subclassing.

### Before-Request Hook

The hook receives `(method, uri, params, headers)` and may mutate `headers` in place:

```python
import uuid

def add_request_id(method, uri, params, headers):
    headers["X-Request-ID"] = str(uuid.uuid4())

client.add_before_request_hook(add_request_id)
```

### After-Response Hook

The hook receives the `Response` object:

```python
import logging

logger = logging.getLogger(__name__)

def log_response(response):
    logger.info("Twilio responded with HTTP %d", response.status_code)

client.add_after_response_hook(log_response)
```

Multiple hooks are called in registration order. Hooks are synchronous even
for async requests.

---

## Logging

All request/response details are logged at `DEBUG` level. Client errors (4xx)
log at `WARNING`; server errors (5xx) at `ERROR`.

Enable debug logging to the console:

```python
import logging

logging.basicConfig()
client.http_client.logger.setLevel(logging.DEBUG)
```

Log to a file:

```python
logging.basicConfig(filename="./twilio.log")
client.http_client.logger.setLevel(logging.DEBUG)
```

---

## Handling Exceptions

```python
from twilio.base.exceptions import TwilioRestException, RateLimitException

try:
    client.messages.create(to="+12316851234", from_="+15555555555", body="Hi")
except RateLimitException as e:
    print(f"Rate limited. Suggested wait: {e.retry_after}s")
except TwilioRestException as e:
    print(f"HTTP {e.status}: {e.msg}")
```

---

## Generating TwiML

```python
from twilio.twiml.voice_response import VoiceResponse

r = VoiceResponse()
r.say("Welcome to twilio!")
print(str(r))
```

```xml
<?xml version="1.0" encoding="utf-8"?>
<Response><Say>Welcome to twilio!</Say></Response>
```

---

## Region and Edge

```python
client = Client(region="au1", edge="sydney")
# routes requests to api.sydney.au1.twilio.com
```

Or via environment variables: `TWILIO_REGION`, `TWILIO_EDGE`.

---

## OAuth (Beta)

OAuth 2.0 Client Credentials Flow authentication is available in beta.

- [Public OAuth example](https://github.com/twilio/twilio-python/blob/main/examples/public_oauth.py)
- [Organisation API example](https://github.com/twilio/twilio-python/blob/main/examples/organization_api.py)

---

## Advanced

- [Custom HTTP client](./advanced-examples/custom-http-client.md)
- [Docker image](./Dockerfile) (used for Twilio CI testing)

---

## Getting Help

- [Twilio Support Help Center](https://support.twilio.com)
- [File a support ticket](https://twilio.com/help/contact)
- [Open an issue or pull request](https://github.com/twilio/twilio-python/issues)

[apidocs]: https://www.twilio.com/docs/api
[twiml]: https://www.twilio.com/docs/api/twiml
[libdocs]: https://twilio.github.io/twilio-python
