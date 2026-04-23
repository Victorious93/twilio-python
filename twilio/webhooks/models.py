from typing import Optional
from typing import TypedDict


class WebhookEventType:
    """Constants for Twilio webhook event types used with ``parse_webhook``."""

    INBOUND_SMS = "inbound_sms"
    SMS_STATUS_CALLBACK = "sms_status_callback"
    VOICE_CALL = "voice_call"
    VOICE_STATUS_CALLBACK = "voice_status_callback"


class InboundSmsEvent(TypedDict, total=False):
    """Typed model for an inbound SMS webhook payload.

    Twilio sends this to your webhook URL when your number receives a message.
    Required fields: MessageSid, AccountSid, From, To, Body.
    """

    MessageSid: str
    AccountSid: str
    From: str
    To: str
    Body: str
    NumMedia: str
    NumSegments: str
    SmsMessageSid: str
    SmsSid: str
    SmsStatus: str
    FromCity: str
    FromState: str
    FromZip: str
    FromCountry: str
    ToCity: str
    ToState: str
    ToZip: str
    ToCountry: str
    ApiVersion: str
    MediaUrl0: str
    MediaContentType0: str


class SmsStatusCallbackEvent(TypedDict, total=False):
    """Typed model for an SMS status callback webhook payload.

    Twilio sends this when the status of an outbound message changes.
    Required fields: MessageSid, MessageStatus.
    """

    MessageSid: str
    MessageStatus: str  # queued / sending / sent / delivered / undelivered / failed
    AccountSid: str
    From: str
    To: str
    SmsSid: str
    SmsStatus: str  # legacy alias for MessageStatus
    ErrorCode: Optional[str]
    ErrorMessage: Optional[str]
    ApiVersion: str


class VoiceCallEvent(TypedDict, total=False):
    """Typed model for an inbound voice call webhook payload.

    Twilio sends this when your number receives a call.
    Required fields: CallSid, AccountSid, From, To, CallStatus.
    """

    CallSid: str
    AccountSid: str
    From: str
    To: str
    CallStatus: str  # ringing / in-progress / completed / busy / failed / no-answer / canceled
    Direction: str   # inbound / outbound-api / outbound-dial
    ApiVersion: str
    ForwardedFrom: Optional[str]
    CallerName: Optional[str]
    FromCity: str
    FromState: str
    FromZip: str
    FromCountry: str
    ToCity: str
    ToState: str
    ToZip: str
    ToCountry: str


class VoiceStatusCallbackEvent(TypedDict, total=False):
    """Typed model for a voice call status callback webhook payload.

    Twilio sends this when a call's status changes (e.g. completed).
    Required fields: CallSid, AccountSid, CallStatus.
    """

    CallSid: str
    AccountSid: str
    From: str
    To: str
    CallStatus: str
    CallDuration: Optional[str]   # total duration in seconds (present on terminal events)
    Duration: Optional[str]       # legacy alias
    Direction: str
    ApiVersion: str
    Timestamp: Optional[str]
    CallbackSource: Optional[str]
    SequenceNumber: Optional[str]
    Trunk: Optional[str]
