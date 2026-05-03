"""
Vera 2.0 — magicpin AI Challenge Bot
FastAPI server exposing the 5 required endpoints for the judge harness.
"""
from __future__ import annotations
import os, time, uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

from context_store import ContextStore
from composer import Composer
from conversation_manager import ConversationManager

app = FastAPI(title="Vera 2.0 — magicpin AI Challenge Bot", version="1.0.0")
START_TIME = time.time()

# Global state
store = ContextStore()
composer = Composer()
conv_manager = ConversationManager()

# Track used suppression keys to avoid re-sending
_used_suppression_keys: set = set()


# ─── Pydantic Models ───────────────────────────────────────

class ContextPush(BaseModel):
    scope: str
    context_id: str
    version: int
    payload: Dict[str, Any]
    delivered_at: str

class TickRequest(BaseModel):
    now: str
    available_triggers: List[str] = []

class ReplyRequest(BaseModel):
    conversation_id: str
    merchant_id: Optional[str] = None
    customer_id: Optional[str] = None
    from_role: str
    message: str
    received_at: str
    turn_number: int


# ─── GET /v1/healthz ───────────────────────────────────────

@app.get("/v1/healthz")
async def healthz():
    return {
        "status": "ok",
        "uptime_seconds": int(time.time() - START_TIME),
        "contexts_loaded": store.counts(),
    }


# ─── GET /v1/metadata ──────────────────────────────────────

@app.get("/v1/metadata")
async def metadata():
    return {
        "team_name": os.getenv("TEAM_NAME", "Vera2"),
        "team_members": ["Varshith"],
        "model": f"{composer.llm.provider}/{composer.llm.model or 'default'}",
        "approach": "4-context LLM composer with trigger-kind routing, auto-reply detection, intent transitions, and rule-based fallback",
        "contact_email": "varshith@example.com",
        "version": "1.0.0",
        "submitted_at": datetime.utcnow().isoformat() + "Z",
    }


# ─── POST /v1/context ──────────────────────────────────────

@app.post("/v1/context")
async def push_context(body: ContextPush):
    valid_scopes = {"category", "merchant", "customer", "trigger"}
    if body.scope not in valid_scopes:
        return {"accepted": False, "reason": "invalid_scope",
                "details": f"scope must be one of {valid_scopes}"}

    accepted, reason, current_ver = store.push(
        body.scope, body.context_id, body.version, body.payload
    )

    if not accepted:
        return {"accepted": False, "reason": reason, "current_version": current_ver}

    return {
        "accepted": True,
        "ack_id": f"ack_{body.context_id}_v{body.version}",
        "stored_at": datetime.utcnow().isoformat() + "Z",
    }


# ─── POST /v1/tick ──────────────────────────────────────────

@app.post("/v1/tick")
async def tick(body: TickRequest):
    actions = []

    for trigger_id in body.available_triggers:
        trigger = store.get_trigger(trigger_id)
        if not trigger:
            continue

        # Get merchant context
        merchant_id = trigger.get("merchant_id")
        if not merchant_id:
            continue
        merchant = store.get("merchant", merchant_id)
        if not merchant:
            continue

        # Check suppression
        suppression_key = trigger.get("suppression_key", "")
        if suppression_key in _used_suppression_keys:
            continue

        # Check if merchant is suppressed (opted out)
        if conv_manager.is_merchant_suppressed(merchant_id):
            continue

        # Get category context
        cat_slug = merchant.get("category_slug", "")
        category = store.get("category", cat_slug)
        if not category:
            continue

        # Get customer context if customer-scoped
        customer = None
        customer_id = trigger.get("customer_id")
        if customer_id:
            customer = store.get("customer", customer_id)

        # Compose message
        try:
            result = composer.compose(category, merchant, trigger, customer)
        except Exception as e:
            print(f"[Tick] Compose error for {trigger_id}: {e}")
            continue

        if not result or not result.get("body"):
            continue

        # Create conversation
        conv_id = f"conv_{merchant_id}_{trigger_id}"
        conv = conv_manager.get_or_create(conv_id, merchant_id, customer_id, trigger_id)
        conv.initiated_at = body.now
        conv_manager.record_bot_action(conv_id, "send", result["body"])

        # Mark suppression key as used
        _used_suppression_keys.add(suppression_key)
        conv_manager.mark_suppression_key_used(conv_id, suppression_key)

        actions.append({
            "conversation_id": conv_id,
            "merchant_id": merchant_id,
            "customer_id": customer_id,
            "send_as": result.get("send_as", "vera"),
            "trigger_id": trigger_id,
            "template_name": result.get("template_name", f"vera_{trigger.get('kind', 'generic')}_v1"),
            "template_params": result.get("template_params", []),
            "body": result["body"],
            "cta": result.get("cta", "open_ended"),
            "suppression_key": suppression_key,
            "rationale": result.get("rationale", ""),
        })

    return {"actions": actions}


# ─── POST /v1/reply ─────────────────────────────────────────

@app.post("/v1/reply")
async def reply(body: ReplyRequest):
    # Get conversation state
    reply_info = conv_manager.process_reply(body.conversation_id, body.message)
    conv = reply_info["conversation"]
    classification = reply_info["classification"]
    auto_reply_count = reply_info["auto_reply_count"]

    # Look up contexts
    merchant_id = body.merchant_id or conv.merchant_id
    merchant = store.get("merchant", merchant_id) if merchant_id else None
    category = store.get_category_for_merchant(merchant_id) if merchant_id else None

    trigger = None
    if conv.trigger_id:
        trigger = store.get_trigger(conv.trigger_id)

    customer = None
    customer_id = body.customer_id or conv.customer_id
    if customer_id:
        customer = store.get("customer", customer_id)

    # ── Hard-coded overrides for critical behaviors ──
    # These MUST be deterministic — don't let the LLM override them.

    if classification == "auto_reply":
        if auto_reply_count >= 3:
            result = {"action": "end", "rationale": f"Auto-reply detected {auto_reply_count} times consecutively. Closing conversation — no human engagement signal."}
        elif auto_reply_count >= 2:
            result = {"action": "wait", "wait_seconds": 86400, "rationale": f"Same auto-reply {auto_reply_count}x — owner not at phone. Waiting 24h before retry."}
        else:
            result = {"action": "send", "body": "Looks like an auto-reply 😊 When the owner sees this, just reply 'Yes' to continue.", "cta": "binary_yes_no", "rationale": "Detected auto-reply; one explicit prompt to flag it for the owner."}
    elif classification == "hostile":
        result = {"action": "end", "rationale": "Merchant explicitly opted out. Closing conversation; suppressing further messages."}
    else:
        # Use LLM for all other reply types
        try:
            result = composer.reply(
                conversation_history=conv.turns,
                merchant_message=body.message,
                merchant=merchant,
                category=category,
                trigger=trigger,
                customer=customer,
                auto_reply_count=auto_reply_count,
            )
        except Exception as e:
            print(f"[Reply] Compose error: {e}")
            result = composer._fallback_reply(body.message, auto_reply_count)

    action = result.get("action", "send")

    # Record bot action
    conv_manager.record_bot_action(
        body.conversation_id, action, result.get("body", "")
    )

    # Suppress merchant if ending due to hostility
    if action == "end" and classification == "hostile":
        conv_manager.suppress_merchant(merchant_id)

    # Build response
    response = {"action": action, "rationale": result.get("rationale", "")}

    if action == "send":
        response["body"] = result.get("body", "")
        response["cta"] = result.get("cta", "none")
    elif action == "wait":
        response["wait_seconds"] = result.get("wait_seconds", 1800)

    return response


# ─── Entry point ─────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", os.getenv("BOT_PORT", "8080")))
    uvicorn.run("bot:app", host="0.0.0.0", port=port, reload=True)
