import datetime
import logging
from email.utils import parsedate_to_datetime
from logging import Logger
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

from twilio.base.exceptions import TwilioException
from twilio.http.request import Request as TwilioRequest
from twilio.http.response import Response as TwilioResponse


def _parse_retry_after(header_value: Optional[str], default: float = 1.0) -> float:
    """Parse a Retry-After header value into seconds.

    Handles both integer-seconds and HTTP-date formats.
    Falls back to ``default`` if the header is absent or unparseable.
    """
    if header_value is None:
        return default
    try:
        return max(0.0, float(header_value))
    except ValueError:
        try:
            dt = parsedate_to_datetime(header_value)
            delta = (dt - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
            return max(0.0, delta)
        except Exception:
            return default


class HttpClient(object):
    def __init__(self, logger: Logger, is_async: bool, timeout: Optional[float] = None):
        """
        Constructor for the abstract HTTP client

        :param logger
        :param is_async: Whether the client supports async request calls.
        :param timeout: Timeout for the requests.
                        Timeout should never be zero (0) or less.
        """
        self.logger = logger
        self.is_async = is_async

        if timeout is not None and timeout <= 0:
            raise ValueError(timeout)
        self.timeout = timeout

        self._test_only_last_request: Optional[TwilioRequest] = None
        self._test_only_last_response: Optional[TwilioResponse] = None

    """
    An abstract class representing an HTTP client.
    """

    def request(
        self,
        method: str,
        uri: str,
        params: Optional[Dict[str, object]] = None,
        data: Optional[Dict[str, object]] = None,
        headers: Optional[Dict[str, str]] = None,
        auth: Optional[Tuple[str, str]] = None,
        timeout: Optional[float] = None,
        allow_redirects: bool = False,
    ) -> TwilioResponse:
        """
        Make an HTTP request.
        """
        raise TwilioException("HttpClient is an abstract class")

    def log_request(self, kwargs: Dict[str, Any]) -> None:
        """Logs the outgoing HTTP request at DEBUG level."""
        self.logger.debug("-- BEGIN Twilio API Request --")

        if kwargs["params"]:
            self.logger.debug(
                "%s Request: %s?%s",
                kwargs["method"],
                kwargs["url"],
                urlencode(kwargs["params"]),
            )
            self.logger.debug("Query Params: %s", kwargs["params"])
        else:
            self.logger.debug("%s Request: %s", kwargs["method"], kwargs["url"])

        if kwargs["headers"]:
            self.logger.debug("Headers:")
            for key, value in kwargs["headers"].items():
                if "authorization" not in key.lower():
                    self.logger.debug("  %s: %s", key, value)

        self.logger.debug("-- END Twilio API Request --")

    def log_response(self, status_code: int, response: Any) -> None:
        """Logs the HTTP response with severity based on status code."""
        if status_code >= 500:
            self.logger.error("Twilio API error response: HTTP %d", status_code)
        elif status_code == 429:
            self.logger.warning(
                "Twilio API rate limit response: HTTP 429"
            )
        elif status_code >= 400:
            self.logger.warning(
                "Twilio API client error response: HTTP %d", status_code
            )
        else:
            self.logger.debug("Twilio API response: HTTP %d", status_code)

        self.logger.debug("Response Headers: %s", response.headers)


class AsyncHttpClient(HttpClient):
    """
    An abstract class representing an asynchronous HTTP client.
    """

    async def request(
        self,
        method: str,
        uri: str,
        params: Optional[Dict[str, object]] = None,
        data: Optional[Dict[str, object]] = None,
        headers: Optional[Dict[str, str]] = None,
        auth: Optional[Tuple[str, str]] = None,
        timeout: Optional[float] = None,
        allow_redirects: bool = False,
    ) -> TwilioResponse:
        """
        Make an asynchronous HTTP request.
        """
        raise TwilioException("AsyncHttpClient is an abstract class")
