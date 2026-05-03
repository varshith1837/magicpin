"""
Composer Engine — LLM-powered message composition with multi-provider support.
"""
from __future__ import annotations
import json, os, re, time
from typing import Any, Dict, Optional
import httpx
from prompts import SYSTEM_PROMPT, REPLY_SYSTEM_PROMPT, build_compose_prompt, build_reply_prompt

TIMEOUT = 30

class LLMClient:
    """Multi-provider LLM client."""
    def __init__(self):
        self.provider = os.getenv("LLM_PROVIDER", "gemini").lower()
        self.model = os.getenv("LLM_MODEL", "")
        self._keys = {
            "gemini": os.getenv("GEMINI_API_KEY", ""),
            "openai": os.getenv("OPENAI_API_KEY", ""),
            "anthropic": os.getenv("ANTHROPIC_API_KEY", ""),
            "groq": os.getenv("GROQ_API_KEY", ""),
            "deepseek": os.getenv("DEEPSEEK_API_KEY", ""),
        }

    @property
    def api_key(self) -> str:
        return self._keys.get(self.provider, "")

    def complete(self, system: str, user: str) -> str:
        dispatch = {
            "gemini": self._gemini,
            "openai": self._openai_compat,
            "groq": self._groq,
            "deepseek": self._deepseek,
            "anthropic": self._anthropic,
        }
        fn = dispatch.get(self.provider)
        if not fn or not self.api_key:
            return ""
        # Retry with backoff for rate limits
        for attempt in range(3):
            try:
                return fn(system, user)
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429 and attempt < 2:
                    wait = 2 ** (attempt + 1)
                    print(f"[LLM] Rate limited, retrying in {wait}s...")
                    time.sleep(wait)
                else:
                    raise

    def _gemini(self, system: str, user: str) -> str:
        model = self.model or "gemini-2.0-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.api_key}"
        body = {"contents": [{"parts": [{"text": f"{system}\n\n{user}"}]}],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2000}}
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(url, json=body)
            r.raise_for_status()
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]

    def _openai_compat(self, system: str, user: str) -> str:
        model = self.model or "gpt-4o-mini"
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": 0.2, "max_tokens": 2000}
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(url, json=body, headers=headers)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]

    def _groq(self, system: str, user: str) -> str:
        model = self.model or "llama-3.1-70b-versatile"
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": 0.2, "max_tokens": 2000}
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(url, json=body, headers=headers)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]

    def _deepseek(self, system: str, user: str) -> str:
        model = self.model or "deepseek-chat"
        url = "https://api.deepseek.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": 0.2, "max_tokens": 2000}
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(url, json=body, headers=headers)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]

    def _anthropic(self, system: str, user: str) -> str:
        model = self.model or "claude-3-5-sonnet-20241022"
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": self.api_key, "Content-Type": "application/json", "anthropic-version": "2023-06-01"}
        body = {"model": model, "max_tokens": 2000, "system": system,
                "messages": [{"role": "user", "content": user}]}
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(url, json=body, headers=headers)
            r.raise_for_status()
            return r.json()["content"][0]["text"]


def _parse_json_response(text: str) -> dict:
    """Extract JSON from LLM response, handling markdown fences."""
    text = text.strip()
    # Remove markdown code fences
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    match = re.search(r'\{[\s\S]*\}', text)
    if match:
        return json.loads(match.group())
    return {}


class Composer:
    """Composes messages using LLM with fallback to rule-based."""
    def __init__(self):
        self.llm = LLMClient()

    def compose(self, category: dict, merchant: dict, trigger: dict,
                customer: dict | None = None) -> dict:
        """Compose a message from the 4 contexts."""
        user_prompt = build_compose_prompt(category, merchant, trigger, customer)
        try:
            raw = self.llm.complete(SYSTEM_PROMPT, user_prompt)
            result = _parse_json_response(raw)
            if result and result.get("body"):
                result = self._validate(result, category, merchant, trigger, customer)
                return result
        except Exception as e:
            print(f"[Composer] LLM error: {e}")

        # Fallback to rule-based
        return self._fallback_compose(category, merchant, trigger, customer)

    def reply(self, conversation_history: list, merchant_message: str,
              merchant: dict | None, category: dict | None, trigger: dict | None,
              customer: dict | None, auto_reply_count: int = 0) -> dict:
        """Compose a reply in a multi-turn conversation."""
        user_prompt = build_reply_prompt(
            conversation_history, merchant_message, merchant, category,
            trigger, customer, auto_reply_count)
        try:
            raw = self.llm.complete(REPLY_SYSTEM_PROMPT, user_prompt)
            result = _parse_json_response(raw)
            if result and result.get("action"):
                # Strip URLs from reply body (Meta rejects them)
                if result.get("body"):
                    result["body"] = re.sub(r'https?://\S+', '', result["body"]).strip()
                return result
        except Exception as e:
            print(f"[Composer] Reply LLM error: {e}")

        return self._fallback_reply(merchant_message, auto_reply_count)

    def _validate(self, result: dict, category: dict, merchant: dict,
                  trigger: dict, customer: dict | None) -> dict:
        """Post-LLM validation and fixes."""
        body = result.get("body", "")
        # Strip URLs (Meta rejects them — -3 penalty per URL)
        body = re.sub(r'https?://\S+', '', body).strip()
        voice = category.get("voice", {})
        taboos = voice.get("vocab_taboo", [])
        for taboo in taboos:
            if taboo.lower() in body.lower():
                body = body.replace(taboo, "***")
                body = body.replace(taboo.lower(), "***")
        result["body"] = body

        # Ensure suppression_key from trigger
        if not result.get("suppression_key"):
            result["suppression_key"] = trigger.get("suppression_key", "")

        # Ensure send_as
        if customer and trigger.get("scope") == "customer":
            result["send_as"] = "merchant_on_behalf"
        elif not result.get("send_as"):
            result["send_as"] = "vera"

        if not result.get("rationale"):
            result["rationale"] = f"Composed for trigger {trigger.get('kind', 'unknown')}"
        if not result.get("cta"):
            result["cta"] = "open_ended"
        if not result.get("template_name"):
            result["template_name"] = f"vera_{trigger.get('kind', 'generic')}_v1"
        if not result.get("template_params"):
            identity = merchant.get("identity", {})
            result["template_params"] = [identity.get("owner_first_name", identity.get("name", ""))]
        return result

    def _fallback_compose(self, category: dict, merchant: dict, trigger: dict,
                          customer: dict | None) -> dict:
        """Rule-based fallback when LLM is unavailable."""
        identity = merchant.get("identity", {})
        name = identity.get("owner_first_name", identity.get("name", "Merchant"))
        kind = trigger.get("kind", "general")
        payload = trigger.get("payload", {})
        perf = merchant.get("performance", {})
        signals = merchant.get("signals", [])

        if customer and trigger.get("scope") == "customer":
            c_name = customer.get("identity", {}).get("name", "Customer")
            m_name = identity.get("name", "")
            body = f"Hi {c_name}, {m_name} here. "
            if kind == "recall_due":
                slots = payload.get("available_slots", [])
                slot_text = " ya ".join([s.get("label", "") for s in slots[:2]])
                body += f"Your next visit is due. Slots available: {slot_text}. Reply to confirm."
            elif kind == "chronic_refill_due":
                mols = payload.get("molecule_list", [])
                body += f"Your medicines ({', '.join(mols)}) refill is due. Reply CONFIRM for home delivery."
            else:
                body += "We have something for you. Reply to know more."
            return {"body": body, "cta": "binary_yes_no", "send_as": "merchant_on_behalf",
                    "suppression_key": trigger.get("suppression_key", ""), "rationale": f"Fallback {kind}",
                    "template_name": f"vera_{kind}_v1", "template_params": [c_name, m_name]}

        body = f"Hi {name}, "
        if kind == "research_digest":
            digest = category.get("digest", [])
            if digest:
                item = digest[0]
                body += f"{item.get('source', 'New research')} — {item.get('title', '')}. Want me to pull the details?"
            else:
                body += "new research updates available for your category. Want me to share?"
        elif kind == "perf_dip":
            metric = payload.get("metric", "views")
            delta = payload.get("delta_pct", -0.1)
            body += f"your {metric} are down {abs(delta)*100:.0f}% this week. Let me check what's happening — want a quick diagnostic?"
        elif kind == "perf_spike":
            metric = payload.get("metric", "views")
            delta = payload.get("delta_pct", 0.1)
            body += f"good news — your {metric} are up {delta*100:.0f}%! Want me to help capitalize on this momentum?"
        elif kind == "renewal_due":
            days = payload.get("days_remaining", "?")
            body += f"your subscription renews in {days} days. Your profile has been driving {perf.get('views', '?')} views/month. Reply YES to renew."
        else:
            body += f"I have an update about your business. Want to know more?"

        return {"body": body, "cta": "open_ended", "send_as": "vera",
                "suppression_key": trigger.get("suppression_key", ""), "rationale": f"Fallback {kind}",
                "template_name": f"vera_{kind}_v1", "template_params": [name]}

    def _fallback_reply(self, message: str, auto_reply_count: int) -> dict:
        """Rule-based fallback for replies."""
        msg_lower = message.lower().strip()

        # Auto-reply detection
        auto_patterns = ["thank you for contacting", "our team will respond", "automated",
                         "we will get back", "thank you for reaching"]
        is_auto = any(p in msg_lower for p in auto_patterns)

        if is_auto:
            if auto_reply_count >= 3:
                return {"action": "end", "rationale": "Auto-reply detected 3+ times; closing conversation."}
            elif auto_reply_count >= 2:
                return {"action": "wait", "wait_seconds": 86400, "rationale": "Repeated auto-reply; waiting 24h."}
            else:
                return {"action": "send", "body": "Looks like an auto-reply — when the owner sees this, just reply YES to continue.",
                        "cta": "binary_yes_no", "rationale": "First auto-reply detected; one nudge to owner."}

        # Hostile/opt-out
        hostile = ["stop", "not interested", "don't message", "useless", "spam", "stop messaging"]
        if any(h in msg_lower for h in hostile):
            return {"action": "end", "rationale": "Merchant expressed disinterest; closing gracefully."}

        # Intent commitment
        commit = ["yes", "let's do it", "go ahead", "ok do it", "proceed", "confirm", "sure"]
        if any(c in msg_lower for c in commit):
            return {"action": "send", "body": "Great — working on it now. I'll have the draft ready in 2 minutes.",
                    "cta": "none", "rationale": "Merchant committed; switching to action mode."}

        # Default
        return {"action": "send", "body": "Got it! Let me work on that for you.",
                "cta": "open_ended", "rationale": "Acknowledged merchant message; continuing conversation."}
