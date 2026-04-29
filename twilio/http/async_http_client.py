import asyncio
import logging
import time
from typing import Dict, Optional, Tuple

from aiohttp import BasicAuth, ClientSession
from aiohttp_retry import ExponentialRetry, RetryClient

from twilio.http import AsyncHttpClient, _parse_retry_after
from twilio.http.request import Request as TwilioRequest
from twilio.http.response import Response

_logger = logging.getLogger("twilio.async_http_client")

_TRANSIENT_ERROR_CODES = {500, 502, 503, 504}


class AsyncTwilioHttpClient(AsyncHttpClient):
    """
    General purpose asynchronous HTTP Client for interacting with the Twilio API
    """

    def __init__(
        self,
        pool_connections: bool = True,
        trace_configs=None,
        timeout: Optional[float] = None,
        logger: logging.Logger = _logger,
        proxy_url: Optional[str] = None,
        max_retries: Optional[int] = None,
        max_retries_on_429: Optional[int] = None,
        max_retries_on_error: Optional[int] = None,
    ):
        """
        Constructor for the AsyncTwilioHttpClient

        :param pool_connections: Creates a client session for making requests from.
        :param trace_configs: Configuration used to trace request lifecycle events. See aiohttp library TraceConfig
                              documentation for more info.
        :param timeout: Timeout for the requests (seconds)
        :param logger
        :param proxy_url: Proxy URL
        :param max_retries: Maximum number of retries each request should attempt
            (transport-level, via aiohttp-retry ExponentialRetry)
        :param max_retries_on_429: Maximum number of retries when the API returns
            HTTP 429 Too Many Requests. Sleeps for the Retry-After duration between
            attempts. Defaults to None (no automatic retry on rate limit).
        :param max_retries_on_error: Maximum number of retries when the API returns
            a transient server error (500, 502, 503, 504). Uses exponential backoff
            (1s, 2s, 4s, ...). Defaults to None (no automatic retry on server error).
        """
        super().__init__(logger, True, timeout)
        self.proxy_url = proxy_url
        self.trace_configs = trace_configs
        self.max_retries_on_429 = max_retries_on_429
        self.max_retries_on_error = max_retries_on_error
        self.session = (
            ClientSession(trace_configs=self.trace_configs)
            if pool_connections
            else None
        )
        if max_retries is not None:
            retry_options = ExponentialRetry(attempts=max_retries)
            self.session = RetryClient(
                client_session=self.session, retry_options=retry_options
            )

    async def request(
        self,
        method: str,
        url: str,
        params: Optional[Dict[str, object]] = None,
        data: Optional[Dict[str, object]] = None,
        headers: Optional[Dict[str, str]] = None,
        auth: Optional[Tuple[str, str]] = None,
        timeout: Optional[float] = None,
        allow_redirects: bool = False,
    ) -> Response:
        """
        Make an asynchronous HTTP Request with parameters provided.

        :param method: The HTTP method to use
        :param url: The URL to request
        :param params: Query parameters to append to the URL
        :param data: Parameters to go in the body of the HTTP request
        :param headers: HTTP Headers to send with the request
        :param auth: Basic Auth arguments (username, password entries)
        :param timeout: Socket/Read timeout for the request. Overrides the timeout if set on the client.
        :param allow_redirects: Whether or not to allow redirects
        See the requests documentation for explanation of all these parameters

        :return: An http response
        """
        if timeout is not None and timeout <= 0:
            raise ValueError(timeout)

        basic_auth = None
        if auth is not None:
            basic_auth = BasicAuth(login=auth[0], password=auth[1])

        kwargs = {
            "method": method.upper(),
            "url": url,
            "params": params,
            "data": data,
            "headers": headers,
            "auth": basic_auth,
            "timeout": timeout,
            "allow_redirects": allow_redirects,
        }

        self.log_request(kwargs)
        self._test_only_last_response = None

        temp = False
        session = None
        if self.session:
            session = self.session
        else:
            session = ClientSession()
            temp = True
        self._test_only_last_request = TwilioRequest(**kwargs)

        retries_429 = self.max_retries_on_429 or 0
        retries_error = self.max_retries_on_error or 0
        error_attempt = 0
        elapsed_ms = 0.0
        while True:
            start = time.monotonic()
            response = await session.request(**kwargs)
            elapsed_ms = (time.monotonic() - start) * 1000

            if response.status == 429 and retries_429 > 0:
                retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                self.logger.warning(
                    "Twilio API rate limit hit (HTTP 429) for %s %s. "
                    "Retry-After: %.1fs. Attempts remaining: %d.",
                    method.upper(), url, retry_after, retries_429,
                )
                await asyncio.sleep(retry_after)
                retries_429 -= 1
                continue

            if response.status in _TRANSIENT_ERROR_CODES and retries_error > 0:
                delay = 2 ** error_attempt
                self.logger.warning(
                    "Twilio API transient error (HTTP %d) for %s %s. "
                    "Retrying in %ds. Attempts remaining: %d.",
                    response.status, method.upper(), url, delay, retries_error,
                )
                await asyncio.sleep(delay)
                retries_error -= 1
                error_attempt += 1
                continue

            break

        self.log_response(response.status, response)
        self.logger.debug("Response received in %.1f ms", elapsed_ms)

        self._test_only_last_response = Response(
            response.status, await response.text(), response.headers
        )
        if temp:
            await session.close()
        return self._test_only_last_response

    async def close(self):
        """
        Closes the HTTP client session
        """
        if self.session:
            await self.session.close()

    async def __aenter__(self):
        """
        Async context manager setup
        """
        return self

    async def __aexit__(self, *excinfo):
        """
        Async context manager exit
        """
        if self.session:
            await self.session.close()
