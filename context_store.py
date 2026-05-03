"""
Context Store — Thread-safe in-memory versioned storage for all 4 context types.

Handles idempotent pushes, version conflicts, and context lookups.
"""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


class ContextStore:
    """In-memory versioned context store keyed by (scope, context_id)."""

    def __init__(self):
        self._lock = threading.Lock()
        # (scope, context_id) -> {"version": int, "payload": dict, "stored_at": str}
        self._store: Dict[Tuple[str, str], Dict[str, Any]] = {}

    def push(
        self, scope: str, context_id: str, version: int, payload: dict
    ) -> Tuple[bool, Optional[str], Optional[int]]:
        """
        Push a context update.

        Returns:
            (accepted, reason, current_version)
            - (True, None, None) on success
            - (False, "stale_version", current_ver) if current version >= incoming
        """
        key = (scope, context_id)
        with self._lock:
            existing = self._store.get(key)
            if existing and existing["version"] >= version:
                return (False, "stale_version", existing["version"])
            self._store[key] = {
                "version": version,
                "payload": payload,
                "stored_at": datetime.utcnow().isoformat() + "Z",
            }
            return (True, None, None)

    def get(self, scope: str, context_id: str) -> Optional[dict]:
        """Get context payload by (scope, context_id)."""
        key = (scope, context_id)
        entry = self._store.get(key)
        return entry["payload"] if entry else None

    def get_version(self, scope: str, context_id: str) -> Optional[int]:
        """Get current version for a context."""
        key = (scope, context_id)
        entry = self._store.get(key)
        return entry["version"] if entry else None

    def get_all_by_scope(self, scope: str) -> Dict[str, dict]:
        """Get all payloads for a given scope."""
        result = {}
        for (s, cid), entry in self._store.items():
            if s == scope:
                result[cid] = entry["payload"]
        return result

    def get_category_for_merchant(self, merchant_id: str) -> Optional[dict]:
        """Look up the category context for a given merchant."""
        merchant = self.get("merchant", merchant_id)
        if not merchant:
            return None
        cat_slug = merchant.get("category_slug", "")
        return self.get("category", cat_slug)

    def get_customers_for_merchant(self, merchant_id: str) -> List[dict]:
        """Get all customer contexts associated with a merchant."""
        customers = []
        for (scope, cid), entry in self._store.items():
            if scope == "customer":
                payload = entry["payload"]
                if payload.get("merchant_id") == merchant_id:
                    customers.append(payload)
        return customers

    def get_trigger(self, trigger_id: str) -> Optional[dict]:
        """Get a trigger context by its ID."""
        return self.get("trigger", trigger_id)

    def counts(self) -> Dict[str, int]:
        """Return counts per scope."""
        counts = {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}
        for (scope, _) in self._store:
            if scope in counts:
                counts[scope] += 1
        return counts

    def get_all_triggers(self) -> Dict[str, dict]:
        """Get all trigger payloads."""
        return self.get_all_by_scope("trigger")

    def get_all_merchants(self) -> Dict[str, dict]:
        """Get all merchant payloads."""
        return self.get_all_by_scope("merchant")
