from typing import Any, Dict

from twilio.webhooks.models import (
    InboundSmsEvent,
    SmsStatusCallbackEvent,
    VoiceCallEvent,
    VoiceStatusCallbackEvent,
    WebhookEventType,
)

_EVENT_TYPE_MAP = {
    WebhookEventType.INBOUND_SMS: InboundSmsEvent,
    WebhookEventType.SMS_STATUS_CALLBACK: SmsStatusCallbackEvent,
    WebhookEventType.VOICE_CALL: VoiceCallEvent,
    WebhookEventType.VOICE_STATUS_CALLBACK: VoiceStatusCallbackEvent,
}

_REQUIRED_FIELDS: Dict[str, set] = {
    WebhookEventType.INBOUND_SMS: {"MessageSid", "AccountSid", "From", "To", "Body"},
    WebhookEventType.SMS_STATUS_CALLBACK: {"MessageSid", "MessageStatus"},
    WebhookEventType.VOICE_CALL: {"CallSid", "AccountSid", "From", "To", "CallStatus"},
    WebhookEventType.VOICE_STATUS_CALLBACK: {"CallSid", "AccountSid", "CallStatus"},
}


def parse_webhook(request_form: Dict[str, Any], event_type: str) -> Dict[str, Any]:
    """Parse a raw Twilio webhook payload into a typed dict.

    :param request_form: Raw form data from the HTTP request
        (e.g. ``request.form`` for Flask, ``request.POST`` for Django).
    :param event_type: One of the :class:`WebhookEventType` constants.
    :returns: A typed dict matching the event model for the given event_type.
    :raises ValueError: If event_type is not recognised.
    :raises KeyError: If a required field is missing from request_form.
    """
    if event_type not in _EVENT_TYPE_MAP:
        raise ValueError(
            "Unknown event_type {!r}. Use a WebhookEventType constant.".format(
                event_type
            )
        )

    required = _REQUIRED_FIELDS.get(event_type, set())
    missing = required - set(request_form.keys())
    if missing:
        raise KeyError(
            "Webhook payload missing required fields: {}".format(sorted(missing))
        )

    model_cls = _EVENT_TYPE_MAP[event_type]
    return model_cls(**{k: v for k, v in request_form.items()})
