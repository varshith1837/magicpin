"""
Conversation Handlers — Multi-turn handler for the optional submission component.
Demonstrates auto-reply detection, intent transitions, and graceful exits.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional
from conversation_manager import ConversationManager, ConversationState
from composer import Composer


@dataclass
class ConversationStateExport:
    """Exportable conversation state for the respond() function."""
    conversation_id: str
    merchant_id: str
    customer_id: Optional[str] = None
    trigger_id: Optional[str] = None
    turns: List[dict] = field(default_factory=list)
    auto_reply_count: int = 0
    is_ended: bool = False
    contexts: dict = field(default_factory=dict)


# Module-level instances
_composer = Composer()
_conv_manager = ConversationManager()


def respond(state: dict, merchant_message: str) -> dict:
    """
    Given the conversation so far + the merchant's latest message, produce the reply.

    Args:
        state: dict with keys:
            - conversation_id: str
            - merchant_id: str
            - customer_id: str | None
            - trigger_id: str | None
            - turns: list of {"from": "vera"|"merchant", "body": str}
            - auto_reply_count: int
            - contexts: dict with optional keys "merchant", "category", "trigger", "customer"
        merchant_message: str — the merchant's latest message

    Returns:
        dict with keys: action, body (if send), cta (if send), wait_seconds (if wait), rationale
    """
    conv_id = state.get("conversation_id", "conv_unknown")
    merchant_id = state.get("merchant_id", "unknown")
    customer_id = state.get("customer_id")
    auto_count = state.get("auto_reply_count", 0)
    turns = state.get("turns", [])
    contexts = state.get("contexts", {})

    # Classify the message
    classification = _conv_manager.classify_message(merchant_message)

    # Update auto-reply count
    if classification == "auto_reply":
        auto_count += 1
    else:
        auto_count = 0

    # Get contexts
    merchant = contexts.get("merchant")
    category = contexts.get("category")
    trigger = contexts.get("trigger")
    customer = contexts.get("customer")

    # Compose reply
    result = _composer.reply(
        conversation_history=turns,
        merchant_message=merchant_message,
        merchant=merchant,
        category=category,
        trigger=trigger,
        customer=customer,
        auto_reply_count=auto_count,
    )

    # Add metadata
    result["auto_reply_count"] = auto_count
    result["classification"] = classification

    return result
