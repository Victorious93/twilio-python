import os
import logging
import time
from typing import Dict, Optional, Tuple

from requests import Request, Session, hooks
from requests.adapters import HTTPAdapter

from twilio.http import HttpClient, _parse_retry_after
from twilio.http.request import Request as TwilioRequest
from twilio.http.response import Response

_logger = logging.getLogger("twilio.http_client")

_TRANSIENT_ERROR_CODES = {500, 502, 503, 504}


class TwilioHttpClient(HttpClient):
    """
    General purpose HTTP Client for interacting with the Twilio API
    """

    def __init__(
        self,
        pool_connections: bool = True,
        request_hooks: Optional[Dict[str, object]] = None,
        timeout: Optional[float] = None,
        logger: logging.Logger = _logger,
        proxy: Optional[Dict[str, str]] = None,
        max_retries: Optional[int] = None,
        max_retries_on_429: Optional[int] = None,
        max_retries_on_error: Optional[int] = None,
    ):
        """
        Constructor for the TwilioHttpClient

        :param pool_connections
        :param request_hooks
        :param timeout: Timeout for the requests.
                    Timeout should never be zero (0) or less
        :param logger
        :param proxy: Http proxy for the requests session
        :param max_retries: Maximum number of retries each request should attempt
            (transport-level, via requests HTTPAdapter)
        :param max_retries_on_429: Maximum number of retries when the API returns
            HTTP 429 Too Many Requests. Sleeps for the Retry-After duration between
            attempts. Defaults to None (no automatic retry on rate limit).
        :param max_retries_on_error: Maximum number of retries when the API returns
            a transient server error (500, 502, 503, 504). Uses exponential backoff
            (1s, 2s, 4s, ...). Defaults to None (no automatic retry on server error).
        """
        super().__init__(logger, False, timeout)
        self.session = Session() if pool_connections else None
        if self.session and max_retries is not None:
            self.session.mount("https://", HTTPAdapter(max_retries=max_retries))
        elif self.session is not None:
            self.session.mount(
                "https://", HTTPAdapter(pool_maxsize=min(32, os.cpu_count() + 4))
            )
        self.request_hooks = request_hooks or hooks.default_hooks()
        self.proxy = proxy if proxy else {}
        self.max_retries_on_429 = max_retries_on_429
        self.max_retries_on_error = max_retries_on_error

    def request(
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
        Make an HTTP Request with parameters provided.

        :param method: The HTTP method to use
        :param url: The URL to request
        :param params: Query parameters to append to the URL
        :param data: Parameters to go in the body of the HTTP request
        :param headers: HTTP Headers to send with the request
        :param auth: Basic Auth arguments
        :param timeout: Socket/Read timeout for the request
        :param allow_redirects: Whether to allow redirects
        See the requests documentation for explanation of all these parameters

        :return: An HTTP response
        """
        if timeout is None:
            timeout = self.timeout
        elif timeout <= 0:
            raise ValueError(timeout)

        kwargs = {
            "method": method.upper(),
            "url": url,
            "params": params,
            "headers": headers,
            "auth": auth,
            "hooks": self.request_hooks,
        }
        if headers and headers.get("Content-Type") == "application/json":
            kwargs["json"] = data
        elif headers and headers.get("Content-Type") == "application/scim+json":
            kwargs["json"] = data
        else:
            kwargs["data"] = data
        self.log_request(kwargs)
        self._test_only_last_response = None
        session = self.session or Session()
        request = Request(**kwargs)
        self._test_only_last_request = TwilioRequest(**kwargs)
        prepped_request = session.prepare_request(request)
        settings = session.merge_environment_settings(
            prepped_request.url, self.proxy, None, None, None
        )

        retries_429 = self.max_retries_on_429 or 0
        retries_error = self.max_retries_on_error or 0
        error_attempt = 0
        while True:
            start = time.monotonic()
            response = session.send(
                prepped_request,
                allow_redirects=allow_redirects,
                timeout=timeout,
                **settings,
            )
            elapsed_ms = (time.monotonic() - start) * 1000

            if response.status_code == 429 and retries_429 > 0:
                retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                self.logger.warning(
                    "Twilio API rate limit hit (HTTP 429) for %s %s. "
                    "Retry-After: %.1fs. Attempts remaining: %d.",
                    method.upper(), url, retry_after, retries_429,
                )
                time.sleep(retry_after)
                retries_429 -= 1
                continue

            if response.status_code in _TRANSIENT_ERROR_CODES and retries_error > 0:
                delay = 2 ** error_attempt
                self.logger.warning(
                    "Twilio API transient error (HTTP %d) for %s %s. "
                    "Retrying in %ds. Attempts remaining: %d.",
                    response.status_code, method.upper(), url, delay, retries_error,
                )
                time.sleep(delay)
                retries_error -= 1
                error_attempt += 1
                continue

            break

        self.log_response(response.status_code, response)
        self.logger.debug("Response received in %.1f ms", elapsed_ms)

        self._test_only_last_response = Response(
            int(response.status_code), response.text, response.headers
        )

        return self._test_only_last_response
