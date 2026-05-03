"""
Conversation Manager — Multi-turn state machine with auto-reply detection,
intent classification, and hostile handling.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


AUTO_REPLY_PATTERNS = [
    "thank you for contacting",
    "our team will respond shortly",
    "we will get back to you",
    "thank you for reaching out",
    "this is an automated",
    "we are currently unavailable",
    "your message has been received",
    "aapki jaankari ke liye",
    "bahut-bahut shukriya",
    "hamari team tak pahuncha",
    "main ek automated assistant",
]

HOSTILE_PATTERNS = [
    "stop messaging", "not interested", "don't message", "stop sending",
    "useless", "spam", "block", "unsubscribe", "leave me alone",
    "band karo", "mat bhejo", "pareshan mat karo",
]

COMMIT_PATTERNS = [
    r"\byes\b", r"\bha+n?\b", r"\bhaa+\b", r"\bok\b", r"\bokay\b",
    r"let'?s do it", r"go ahead", r"proceed", r"confirm",
    r"sure", r"do it", r"send it", r"draft it", r"chalo",
    r"kar do", r"bhej do", r"theek hai",
]

OFF_TOPIC_PATTERNS = [
    "gst", "tax", "income tax", "filing", "insurance",
    "loan", "credit", "emi", "bank",
]


@dataclass
class ConversationState:
    """Tracks state for a single conversation."""
    conversation_id: str
    merchant_id: str
    customer_id: Optional[str] = None
    trigger_id: Optional[str] = None
    turns: List[dict] = field(default_factory=list)
    auto_reply_count: int = 0
    is_ended: bool = False
    is_suppressed: bool = False
    initiated_at: Optional[str] = None
    last_body_sent: Optional[str] = None

    def add_turn(self, from_role: str, body: str, action: str = "send"):
        self.turns.append({"from": from_role, "body": body, "action": action})
        if from_role == "vera" or from_role == "bot":
            self.last_body_sent = body


class ConversationManager:
    """Manages all active conversations."""

    def __init__(self):
        self._conversations: Dict[str, ConversationState] = {}
        self._suppressed_merchants: set = set()

    def get_or_create(self, conversation_id: str, merchant_id: str,
                      customer_id: str | None = None,
                      trigger_id: str | None = None) -> ConversationState:
        if conversation_id not in self._conversations:
            self._conversations[conversation_id] = ConversationState(
                conversation_id=conversation_id,
                merchant_id=merchant_id,
                customer_id=customer_id,
                trigger_id=trigger_id,
            )
        return self._conversations[conversation_id]

    def get(self, conversation_id: str) -> Optional[ConversationState]:
        return self._conversations.get(conversation_id)

    def is_conversation_ended(self, conversation_id: str) -> bool:
        conv = self._conversations.get(conversation_id)
        return conv.is_ended if conv else False

    def is_merchant_suppressed(self, merchant_id: str) -> bool:
        return merchant_id in self._suppressed_merchants

    def suppress_merchant(self, merchant_id: str):
        self._suppressed_merchants.add(merchant_id)

    def classify_message(self, message: str) -> str:
        """Classify a merchant message into a category."""
        msg_lower = message.lower().strip()

        # Check auto-reply
        for pattern in AUTO_REPLY_PATTERNS:
            if pattern in msg_lower:
                return "auto_reply"

        # Check hostile
        for pattern in HOSTILE_PATTERNS:
            if pattern in msg_lower:
                return "hostile"

        # Check commitment
        for pattern in COMMIT_PATTERNS:
            if re.search(pattern, msg_lower):
                return "commit"

        # Check off-topic
        for pattern in OFF_TOPIC_PATTERNS:
            if pattern in msg_lower:
                return "off_topic"

        # Check if it's a question
        if "?" in message or msg_lower.startswith(("what", "how", "when", "where", "why", "can", "kya", "kaise")):
            return "question"

        return "engaged"

    def process_reply(self, conversation_id: str, merchant_message: str) -> dict:
        """Process a merchant reply and return classification + state info."""
        conv = self._conversations.get(conversation_id)
        if not conv:
            conv = ConversationState(conversation_id=conversation_id, merchant_id="unknown")
            self._conversations[conversation_id] = conv

        classification = self.classify_message(merchant_message)

        if classification == "auto_reply":
            conv.auto_reply_count += 1
        else:
            conv.auto_reply_count = 0  # Reset on real message

        conv.add_turn("merchant", merchant_message)

        # Check for repetition
        is_repeat = conv.last_body_sent and merchant_message.strip() == conv.last_body_sent.strip()

        return {
            "classification": classification,
            "auto_reply_count": conv.auto_reply_count,
            "turn_count": len(conv.turns),
            "is_repeat": is_repeat,
            "conversation": conv,
        }

    def record_bot_action(self, conversation_id: str, action: str, body: str = ""):
        """Record the bot's action in the conversation."""
        conv = self._conversations.get(conversation_id)
        if conv:
            conv.add_turn("vera", body, action)
            if action == "end":
                conv.is_ended = True

    def has_active_conversation(self, merchant_id: str) -> bool:
        """Check if there's an active (non-ended) conversation with a merchant."""
        for conv in self._conversations.values():
            if conv.merchant_id == merchant_id and not conv.is_ended:
                return True
        return False

    def get_sent_suppression_keys(self) -> set:
        """Get all suppression keys that have been used in actions."""
        keys = set()
        for conv in self._conversations.values():
            if hasattr(conv, '_suppression_keys'):
                keys.update(conv._suppression_keys)
        return keys

    def mark_suppression_key_used(self, conversation_id: str, key: str):
        conv = self._conversations.get(conversation_id)
        if conv:
            if not hasattr(conv, '_suppression_keys'):
                conv._suppression_keys = set()
            conv._suppression_keys.add(key)
