# -*- coding: utf-8 -*-
import unittest
from unittest.mock import MagicMock, Mock, patch

from twilio.base.client_base import ClientBase
from twilio.http.response import Response


def _make_client(**kwargs):
    """Create a ClientBase with a mocked http_client."""
    client = ClientBase(
        username="ACtest",
        password="authtoken",
        **kwargs,
    )
    mock_http = Mock()
    mock_http.is_async = False
    mock_response = Response(200, '{"sid": "SM123"}', {})
    mock_http.request.return_value = mock_response
    client.http_client = mock_http
    return client, mock_http, mock_response


class TestClientBeforeRequestHooks(unittest.TestCase):
    def test_hook_called_on_request(self):
        client, mock_http, _ = _make_client()
        calls = []
        client.add_before_request_hook(lambda m, u, p, h: calls.append((m, u)))

        client.request("GET", "https://api.twilio.com/test")

        self.assertEqual(1, len(calls))
        self.assertEqual("GET", calls[0][0])
        self.assertIn("api.twilio.com", calls[0][1])

    def test_hook_can_mutate_headers(self):
        client, mock_http, _ = _make_client()

        def inject_header(method, uri, params, headers):
            headers["X-Custom-Header"] = "injected"

        client.add_before_request_hook(inject_header)
        client.request("GET", "https://api.twilio.com/test")

        _, call_kwargs = mock_http.request.call_args
        self.assertEqual("injected", call_kwargs["headers"]["X-Custom-Header"])

    def test_multiple_before_hooks_called_in_order(self):
        client, _, _ = _make_client()
        order = []
        client.add_before_request_hook(lambda m, u, p, h: order.append(1))
        client.add_before_request_hook(lambda m, u, p, h: order.append(2))

        client.request("GET", "https://api.twilio.com/test")

        self.assertEqual([1, 2], order)

    def test_no_hooks_by_default(self):
        client, _, _ = _make_client()
        self.assertEqual([], client.before_request_hooks)
        self.assertEqual([], client.after_response_hooks)


class TestClientAfterResponseHooks(unittest.TestCase):
    def test_hook_called_with_response(self):
        client, _, mock_response = _make_client()
        received = []
        client.add_after_response_hook(lambda r: received.append(r))

        client.request("GET", "https://api.twilio.com/test")

        self.assertEqual(1, len(received))
        self.assertIs(mock_response, received[0])

    def test_multiple_after_hooks_called_in_order(self):
        client, _, _ = _make_client()
        order = []
        client.add_after_response_hook(lambda r: order.append("a"))
        client.add_after_response_hook(lambda r: order.append("b"))

        client.request("GET", "https://api.twilio.com/test")

        self.assertEqual(["a", "b"], order)

    def test_after_hook_not_called_on_exception(self):
        client, mock_http, _ = _make_client()
        mock_http.request.side_effect = Exception("network failure")
        after_calls = []
        client.add_after_response_hook(lambda r: after_calls.append(r))

        with self.assertRaises(Exception):
            client.request("GET", "https://api.twilio.com/test")

        self.assertEqual([], after_calls)

    def test_add_hook_returns_none(self):
        client, _, _ = _make_client()
        result = client.add_before_request_hook(lambda m, u, p, h: None)
        self.assertIsNone(result)
        result = client.add_after_response_hook(lambda r: None)
        self.assertIsNone(result)


class TestClientHooksWithMaxRetriesOn429(unittest.TestCase):
    def test_max_retries_on_429_passed_to_default_http_client(self):
        """max_retries_on_429 is forwarded to TwilioHttpClient when no http_client given."""
        with patch("twilio.base.client_base.TwilioHttpClient") as mock_cls:
            mock_cls.return_value = Mock()
            mock_cls.return_value.is_async = False
            ClientBase(username="AC123", password="token", max_retries_on_429=3)
            mock_cls.assert_called_once_with(
                max_retries_on_429=3, max_retries_on_error=None
            )

    def test_max_retries_on_429_not_applied_when_http_client_provided(self):
        """When a custom http_client is provided, max_retries_on_429 is ignored."""
        custom_http = Mock()
        custom_http.is_async = False
        client = ClientBase(
            username="AC123",
            password="token",
            http_client=custom_http,
            max_retries_on_429=5,
        )
        # The custom client is used as-is
        self.assertIs(custom_http, client.http_client)


if __name__ == "__main__":
    unittest.main()
