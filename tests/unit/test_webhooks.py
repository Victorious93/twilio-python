# -*- coding: utf-8 -*-
import unittest
from unittest.mock import patch

from twilio.webhooks import (
    InboundSmsEvent,
    SmsStatusCallbackEvent,
    VoiceCallEvent,
    VoiceStatusCallbackEvent,
    WebhookEventType,
    parse_webhook,
)
from twilio.request_validator import RequestValidator


class TestWebhookEventType(unittest.TestCase):
    def test_constants_defined(self):
        self.assertEqual("inbound_sms", WebhookEventType.INBOUND_SMS)
        self.assertEqual("sms_status_callback", WebhookEventType.SMS_STATUS_CALLBACK)
        self.assertEqual("voice_call", WebhookEventType.VOICE_CALL)
        self.assertEqual("voice_status_callback", WebhookEventType.VOICE_STATUS_CALLBACK)


class TestParseWebhookInboundSms(unittest.TestCase):
    def _valid_payload(self, **overrides):
        base = {
            "MessageSid": "SM123",
            "AccountSid": "AC123",
            "From": "+15551234567",
            "To": "+15559876543",
            "Body": "Hello!",
        }
        base.update(overrides)
        return base

    def test_parse_minimal_payload(self):
        result = parse_webhook(self._valid_payload(), WebhookEventType.INBOUND_SMS)
        self.assertEqual("SM123", result["MessageSid"])
        self.assertEqual("+15551234567", result["From"])
        self.assertEqual("Hello!", result["Body"])

    def test_parse_full_payload(self):
        payload = self._valid_payload(
            NumMedia="0",
            FromCity="San Francisco",
            FromState="CA",
            FromCountry="US",
        )
        result = parse_webhook(payload, WebhookEventType.INBOUND_SMS)
        self.assertEqual("0", result["NumMedia"])
        self.assertEqual("San Francisco", result["FromCity"])

    def test_parse_raises_on_missing_required_field(self):
        payload = self._valid_payload()
        del payload["MessageSid"]
        with self.assertRaises(KeyError) as ctx:
            parse_webhook(payload, WebhookEventType.INBOUND_SMS)
        self.assertIn("MessageSid", str(ctx.exception))

    def test_returns_dict(self):
        result = parse_webhook(self._valid_payload(), WebhookEventType.INBOUND_SMS)
        self.assertIsInstance(result, dict)


class TestParseWebhookSmsStatusCallback(unittest.TestCase):
    def _valid_payload(self, **overrides):
        base = {
            "MessageSid": "SM123",
            "MessageStatus": "delivered",
        }
        base.update(overrides)
        return base

    def test_parse_minimal(self):
        result = parse_webhook(self._valid_payload(), WebhookEventType.SMS_STATUS_CALLBACK)
        self.assertEqual("SM123", result["MessageSid"])
        self.assertEqual("delivered", result["MessageStatus"])

    def test_parse_with_error_code(self):
        payload = self._valid_payload(ErrorCode="30008", ErrorMessage="Unknown error")
        result = parse_webhook(payload, WebhookEventType.SMS_STATUS_CALLBACK)
        self.assertEqual("30008", result["ErrorCode"])

    def test_missing_required_raises(self):
        with self.assertRaises(KeyError):
            parse_webhook({"MessageSid": "SM123"}, WebhookEventType.SMS_STATUS_CALLBACK)


class TestParseWebhookVoiceCall(unittest.TestCase):
    def _valid_payload(self, **overrides):
        base = {
            "CallSid": "CA123",
            "AccountSid": "AC123",
            "From": "+15551234567",
            "To": "+15559876543",
            "CallStatus": "ringing",
        }
        base.update(overrides)
        return base

    def test_parse_minimal(self):
        result = parse_webhook(self._valid_payload(), WebhookEventType.VOICE_CALL)
        self.assertEqual("CA123", result["CallSid"])
        self.assertEqual("ringing", result["CallStatus"])

    def test_parse_with_direction(self):
        payload = self._valid_payload(Direction="inbound")
        result = parse_webhook(payload, WebhookEventType.VOICE_CALL)
        self.assertEqual("inbound", result["Direction"])

    def test_missing_required_raises(self):
        payload = self._valid_payload()
        del payload["CallSid"]
        with self.assertRaises(KeyError):
            parse_webhook(payload, WebhookEventType.VOICE_CALL)


class TestParseWebhookVoiceStatusCallback(unittest.TestCase):
    def _valid_payload(self, **overrides):
        base = {
            "CallSid": "CA123",
            "AccountSid": "AC123",
            "CallStatus": "completed",
        }
        base.update(overrides)
        return base

    def test_parse_minimal(self):
        result = parse_webhook(self._valid_payload(), WebhookEventType.VOICE_STATUS_CALLBACK)
        self.assertEqual("CA123", result["CallSid"])
        self.assertEqual("completed", result["CallStatus"])

    def test_parse_with_duration(self):
        payload = self._valid_payload(CallDuration="45")
        result = parse_webhook(payload, WebhookEventType.VOICE_STATUS_CALLBACK)
        self.assertEqual("45", result["CallDuration"])


class TestParseWebhookErrors(unittest.TestCase):
    def test_unknown_event_type_raises_value_error(self):
        with self.assertRaises(ValueError) as ctx:
            parse_webhook({"MessageSid": "SM123"}, "unknown_type")
        self.assertIn("unknown_type", str(ctx.exception))

    def test_error_message_suggests_using_constant(self):
        with self.assertRaises(ValueError) as ctx:
            parse_webhook({}, "bad_event")
        self.assertIn("WebhookEventType", str(ctx.exception))


class TestValidateAndParse(unittest.TestCase):
    def setUp(self):
        self.token = "test_auth_token"
        self.validator = RequestValidator(self.token)

    def test_validate_and_parse_raises_on_invalid_signature(self):
        with self.assertRaises(ValueError) as ctx:
            self.validator.validate_and_parse(
                uri="https://example.com/webhook",
                params={
                    "MessageSid": "SM123",
                    "AccountSid": "AC123",
                    "From": "+1",
                    "To": "+2",
                    "Body": "hi",
                },
                signature="bad_signature",
                event_type=WebhookEventType.INBOUND_SMS,
            )
        self.assertIn("validation failed", str(ctx.exception).lower())

    def test_validate_and_parse_success(self):
        """With a valid signature, validate_and_parse returns the parsed event."""
        params = {
            "MessageSid": "SM123",
            "AccountSid": "AC123",
            "From": "+15551234567",
            "To": "+15559876543",
            "Body": "Hello!",
        }
        uri = "https://example.com/webhook"

        # Patch validate() to return True so we can test the parsing path
        with patch.object(self.validator, "validate", return_value=True):
            result = self.validator.validate_and_parse(
                uri=uri,
                params=params,
                signature="any",
                event_type=WebhookEventType.INBOUND_SMS,
            )

        self.assertEqual("SM123", result["MessageSid"])
        self.assertEqual("Hello!", result["Body"])

    def test_validate_and_parse_unknown_event_type(self):
        with patch.object(self.validator, "validate", return_value=True):
            with self.assertRaises(ValueError):
                self.validator.validate_and_parse(
                    uri="https://example.com/webhook",
                    params={"MessageSid": "SM123"},
                    signature="any",
                    event_type="not_a_real_event",
                )


if __name__ == "__main__":
    unittest.main()
