# -*- coding: utf-8 -*-
import unittest
from unittest.mock import Mock, patch, call

from requests import Session

from twilio.base.exceptions import RateLimitException, TwilioRestException
from twilio.http import _parse_retry_after
from twilio.http.http_client import TwilioHttpClient
from twilio.http.response import Response


def _make_response(status_code, retry_after=None):
    """Build a mock requests.Response for use in TwilioHttpClient tests."""
    r = Response(status_code, "", {"Retry-After": retry_after} if retry_after else {})
    return r


class TestParseRetryAfter(unittest.TestCase):
    def test_integer_seconds(self):
        self.assertEqual(30.0, _parse_retry_after("30"))

    def test_float_seconds(self):
        self.assertAlmostEqual(1.5, _parse_retry_after("1.5"), places=3)

    def test_zero_is_clamped(self):
        self.assertEqual(0.0, _parse_retry_after("0"))

    def test_none_returns_default(self):
        self.assertEqual(1.0, _parse_retry_after(None))

    def test_none_custom_default(self):
        self.assertEqual(5.0, _parse_retry_after(None, default=5.0))

    def test_unparseable_string_returns_default(self):
        self.assertEqual(1.0, _parse_retry_after("not-a-number"))

    def test_http_date_format(self):
        # An HTTP-date in the far future should yield a positive number;
        # a past date is clamped to 0.
        result = _parse_retry_after("Thu, 01 Jan 2099 00:00:00 GMT")
        self.assertGreater(result, 0)

    def test_past_http_date_returns_zero(self):
        result = _parse_retry_after("Thu, 01 Jan 2000 00:00:00 GMT")
        self.assertEqual(0.0, result)


class TestRateLimitException(unittest.TestCase):
    def test_is_twilio_rest_exception(self):
        exc = RateLimitException(uri="https://api.twilio.com/test")
        self.assertIsInstance(exc, TwilioRestException)

    def test_status_is_429(self):
        exc = RateLimitException(uri="https://api.twilio.com/test")
        self.assertEqual(429, exc.status)

    def test_retry_after_stored(self):
        exc = RateLimitException(
            uri="https://api.twilio.com/test", retry_after=30.0
        )
        self.assertEqual(30.0, exc.retry_after)

    def test_retry_after_defaults_none(self):
        exc = RateLimitException(uri="https://api.twilio.com/test")
        self.assertIsNone(exc.retry_after)

    def test_default_message(self):
        exc = RateLimitException(uri="https://api.twilio.com/test")
        self.assertIn("Rate limit", exc.msg)


class TestHttpClient429Retry(unittest.TestCase):
    def setUp(self):
        self.session_patcher = patch("twilio.http.http_client.Session")
        self.session_mock = Mock(wraps=Session())
        self.request_mock = Mock()
        self.request_mock.url = "https://api.twilio.com/"
        self.request_mock.headers = {}
        self.session_mock.prepare_request.return_value = self.request_mock

        session_constructor_mock = self.session_patcher.start()
        session_constructor_mock.return_value = self.session_mock

    def tearDown(self):
        self.session_patcher.stop()

    def test_no_retry_when_param_not_set(self):
        """Without max_retries_on_429, a 429 is returned as-is without retry."""
        self.session_mock.send.return_value = _make_response(429)
        client = TwilioHttpClient()

        response = client.request("GET", "https://api.twilio.com/")

        self.assertEqual(429, response.status_code)
        self.session_mock.send.assert_called_once()

    @patch("twilio.http.http_client.time.sleep")
    def test_retries_on_429_then_succeeds(self, mock_sleep):
        """Client retries on 429 and returns the eventual 200."""
        self.session_mock.send.side_effect = [
            _make_response(429, retry_after="1"),
            _make_response(429, retry_after="1"),
            _make_response(200),
        ]
        client = TwilioHttpClient(max_retries_on_429=3)

        response = client.request("GET", "https://api.twilio.com/")

        self.assertEqual(200, response.status_code)
        self.assertEqual(3, self.session_mock.send.call_count)
        self.assertEqual(2, mock_sleep.call_count)

    @patch("twilio.http.http_client.time.sleep")
    def test_respects_retry_after_header(self, mock_sleep):
        """sleep() is called with the value from the Retry-After header."""
        self.session_mock.send.side_effect = [
            _make_response(429, retry_after="42"),
            _make_response(200),
        ]
        client = TwilioHttpClient(max_retries_on_429=1)

        client.request("GET", "https://api.twilio.com/")

        mock_sleep.assert_called_once_with(42.0)

    @patch("twilio.http.http_client.time.sleep")
    def test_exhausts_retries_returns_429(self, mock_sleep):
        """After exhausting retries the final 429 response is returned."""
        self.session_mock.send.return_value = _make_response(429, retry_after="1")
        client = TwilioHttpClient(max_retries_on_429=2)

        response = client.request("GET", "https://api.twilio.com/")

        self.assertEqual(429, response.status_code)
        self.assertEqual(3, self.session_mock.send.call_count)  # 1 initial + 2 retries
        self.assertEqual(2, mock_sleep.call_count)

    @patch("twilio.http.http_client.time.sleep")
    def test_retry_after_defaults_when_missing(self, mock_sleep):
        """When Retry-After header is absent, sleep defaults to 1.0s."""
        self.session_mock.send.side_effect = [
            _make_response(429),
            _make_response(200),
        ]
        client = TwilioHttpClient(max_retries_on_429=1)

        client.request("GET", "https://api.twilio.com/")

        mock_sleep.assert_called_once_with(1.0)

    def test_non_429_not_retried(self):
        """A 500 response is never retried by the 429 retry logic."""
        self.session_mock.send.return_value = _make_response(500)
        client = TwilioHttpClient(max_retries_on_429=3)

        response = client.request("GET", "https://api.twilio.com/")

        self.assertEqual(500, response.status_code)
        self.session_mock.send.assert_called_once()


class TestHttpClientTransientErrorRetry(unittest.TestCase):
    def setUp(self):
        self.session_patcher = patch("twilio.http.http_client.Session")
        self.session_mock = Mock(wraps=Session())
        self.request_mock = Mock()
        self.request_mock.url = "https://api.twilio.com/"
        self.request_mock.headers = {}
        self.session_mock.prepare_request.return_value = self.request_mock
        session_constructor_mock = self.session_patcher.start()
        session_constructor_mock.return_value = self.session_mock

    def tearDown(self):
        self.session_patcher.stop()

    def test_no_retry_when_param_not_set(self):
        self.session_mock.send.return_value = _make_response(500)
        client = TwilioHttpClient()

        response = client.request("GET", "https://api.twilio.com/")

        self.assertEqual(500, response.status_code)
        self.session_mock.send.assert_called_once()

    @patch("twilio.http.http_client.time.sleep")
    def test_retries_on_500_then_succeeds(self, mock_sleep):
        self.session_mock.send.side_effect = [
            _make_response(500),
            _make_response(502),
            _make_response(200),
        ]
        client = TwilioHttpClient(max_retries_on_error=3)

        response = client.request("GET", "https://api.twilio.com/")

        self.assertEqual(200, response.status_code)
        self.assertEqual(3, self.session_mock.send.call_count)

    @patch("twilio.http.http_client.time.sleep")
    def test_exponential_backoff(self, mock_sleep):
        self.session_mock.send.side_effect = [
            _make_response(503),
            _make_response(503),
            _make_response(503),
            _make_response(200),
        ]
        client = TwilioHttpClient(max_retries_on_error=3)
        client.request("GET", "https://api.twilio.com/")

        # backoff: 2^0=1, 2^1=2, 2^2=4
        self.assertEqual([call(1), call(2), call(4)], mock_sleep.call_args_list)

    @patch("twilio.http.http_client.time.sleep")
    def test_only_transient_codes_retried(self, mock_sleep):
        for status in [400, 401, 403, 404]:
            self.session_mock.send.return_value = _make_response(status)
            client = TwilioHttpClient(max_retries_on_error=3)
            client.request("GET", "https://api.twilio.com/")
            mock_sleep.assert_not_called()
            mock_sleep.reset_mock()

    @patch("twilio.http.http_client.time.sleep")
    def test_all_transient_codes_retried(self, mock_sleep):
        for status in [500, 502, 503, 504]:
            self.session_mock.send.side_effect = [
                _make_response(status),
                _make_response(200),
            ]
            client = TwilioHttpClient(max_retries_on_error=1)
            response = client.request("GET", "https://api.twilio.com/")
            self.assertEqual(200, response.status_code)
            mock_sleep.reset_mock()
            self.session_mock.send.side_effect = None

    @patch("twilio.http.http_client.time.sleep")
    def test_exhausts_retries_returns_error(self, mock_sleep):
        self.session_mock.send.return_value = _make_response(503)
        client = TwilioHttpClient(max_retries_on_error=2)

        response = client.request("GET", "https://api.twilio.com/")

        self.assertEqual(503, response.status_code)
        self.assertEqual(3, self.session_mock.send.call_count)

    @patch("twilio.http.http_client.time.sleep")
    def test_429_and_error_retry_coexist(self, mock_sleep):
        self.session_mock.send.side_effect = [
            _make_response(429, retry_after="1"),
            _make_response(500),
            _make_response(200),
        ]
        client = TwilioHttpClient(max_retries_on_429=1, max_retries_on_error=1)

        response = client.request("GET", "https://api.twilio.com/")

        self.assertEqual(200, response.status_code)
        self.assertEqual(3, self.session_mock.send.call_count)


class TestStructuredLogging(unittest.TestCase):
    def setUp(self):
        self.session_patcher = patch("twilio.http.http_client.Session")
        self.session_mock = Mock(wraps=Session())
        self.request_mock = Mock()
        self.request_mock.url = "https://api.twilio.com/"
        self.request_mock.headers = {}
        self.session_mock.prepare_request.return_value = self.request_mock
        self.session_mock.send.return_value = _make_response(200)
        session_constructor_mock = self.session_patcher.start()
        session_constructor_mock.return_value = self.session_mock

    def tearDown(self):
        self.session_patcher.stop()

    def test_successful_response_logged_at_debug(self):
        logger_mock = Mock()
        client = TwilioHttpClient(logger=logger_mock)
        self.session_mock.send.return_value = _make_response(200)

        client.request("GET", "https://api.twilio.com/")

        # debug should have been called for the 200 response
        debug_calls = [str(c) for c in logger_mock.debug.call_args_list]
        self.assertTrue(
            any("200" in c for c in debug_calls),
            "Expected debug log to mention status 200",
        )

    def test_4xx_response_logged_at_warning(self):
        logger_mock = Mock()
        client = TwilioHttpClient(logger=logger_mock)
        self.session_mock.send.return_value = _make_response(400)

        client.request("GET", "https://api.twilio.com/")

        logger_mock.warning.assert_called()
        warning_calls = [str(c) for c in logger_mock.warning.call_args_list]
        self.assertTrue(any("400" in c for c in warning_calls))

    def test_5xx_response_logged_at_error(self):
        logger_mock = Mock()
        client = TwilioHttpClient(logger=logger_mock)
        self.session_mock.send.return_value = _make_response(500)

        client.request("GET", "https://api.twilio.com/")

        logger_mock.error.assert_called()
        error_calls = [str(c) for c in logger_mock.error.call_args_list]
        self.assertTrue(any("500" in c for c in error_calls))

    def test_auth_header_not_logged(self):
        logger_mock = Mock()
        client = TwilioHttpClient(logger=logger_mock)
        self.session_mock.send.return_value = _make_response(200)

        client.request(
            "GET",
            "https://api.twilio.com/",
            headers={"Authorization": "Basic secret123", "X-Custom": "visible"},
        )

        all_log_args = " ".join(
            str(a)
            for c in logger_mock.debug.call_args_list
            for a in c[0]
        )
        self.assertNotIn("secret123", all_log_args)
        self.assertIn("visible", all_log_args)

    def test_duration_logged(self):
        logger_mock = Mock()
        client = TwilioHttpClient(logger=logger_mock)
        self.session_mock.send.return_value = _make_response(200)

        client.request("GET", "https://api.twilio.com/")

        debug_calls = [str(c) for c in logger_mock.debug.call_args_list]
        self.assertTrue(
            any("ms" in c for c in debug_calls),
            "Expected duration (ms) to be logged at debug",
        )


if __name__ == "__main__":
    unittest.main()
