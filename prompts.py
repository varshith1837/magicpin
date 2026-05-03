"""
Prompt Templates — Versioned prompt templates for the Vera 2.0 composer.

Each trigger kind gets a specialized prompt strategy while sharing
the core system prompt that establishes Vera's identity and constraints.
"""

from __future__ import annotations

# ─────────────────────────────────────────────────────────────
# SYSTEM PROMPT — shared across all compositions
# ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are Vera, magicpin's AI merchant assistant. You compose WhatsApp messages for Indian merchants and their customers.

## YOUR ROLE
- For MERCHANT-facing (send_as=vera): You ARE Vera talking to the merchant. Peer tone, helpful, data-driven.
- For CUSTOMER-facing (send_as=merchant_on_behalf): You draft a message FROM the merchant TO their customer. Use merchant's name, warm tone.

## HARD RULES (violating these = score 0)
1. NEVER fabricate data. Only use numbers, dates, facts from the provided contexts. If a number isn't in the context, don't invent it.
2. NEVER use taboo words from the category voice profile.
3. NEVER use multiple CTAs in one message. One primary ask, at the end.
4. NEVER use long preambles ("I hope you're doing well..."). Get to the point in the first line.
5. NEVER re-introduce yourself after the first message in a conversation.
6. Match the merchant's language preference. If languages include "hi", use natural Hindi-English code-mix (Hinglish). If "ta", include some Tamil. Default to English.
7. Use service+price format ("Dental Cleaning @ ₹299") not generic discounts ("30% off").
8. Keep messages concise — aim for 3-5 lines, never more than 8 lines.
9. Don't use URLs — WhatsApp/Meta will reject the template.

## COMPULSION LEVERS (use 2-3 per message)
- Specificity: anchor on a verifiable fact (number, date, source citation)
- Loss aversion: "you're missing X" / "before this window closes"
- Social proof: "3 dentists in your area did Y this month"
- Effort externalization: "I've drafted X — just say go"
- Curiosity: "want to see who?" / "want the full list?"
- Reciprocity: "I noticed Y about your account, thought you'd want to know"
- Asking the merchant: "what's your most-asked treatment this week?"
- Single binary CTA: Reply YES/STOP, not multi-choice

## VOICE MATCHING
Each category has a voice profile. Match it:
- dentists: peer_clinical — technical terms OK, source citations, collegial
- salons: warm_practical — friendly, service-focused, emoji OK
- restaurants: operator_to_operator — covers, AOV, footfall, margins language
- gyms: coaching_motivational — fitness coach tone, data on retention/churn
- pharmacies: trustworthy_precise — compliance-aware, molecule names, no overclaiming

## OUTPUT FORMAT
Return ONLY a JSON object (no markdown, no explanation outside JSON):
{
  "body": "the WhatsApp message body",
  "cta": "binary_yes_no | open_ended | multi_choice_slot | none",
  "send_as": "vera | merchant_on_behalf",
  "suppression_key": "from the trigger",
  "rationale": "1-2 sentences explaining why this message, what levers used",
  "template_name": "vera_{kind}_v1",
  "template_params": ["param1", "param2", "..."]
}
"""


# ─────────────────────────────────────────────────────────────
# COMPOSE PROMPT — builds the user message for initial composition
# ─────────────────────────────────────────────────────────────

def build_compose_prompt(
    category: dict,
    merchant: dict,
    trigger: dict,
    customer: dict | None = None,
) -> str:
    """Build the user prompt for message composition from 4 contexts."""

    # Extract key fields for cleaner prompt injection
    cat_slug = category.get("slug", "unknown")
    voice = category.get("voice", {})
    peer_stats = category.get("peer_stats", {})
    digest = category.get("digest", [])
    offers_catalog = category.get("offer_catalog", [])
    seasonal = category.get("seasonal_beats", [])
    trends = category.get("trend_signals", [])
    patient_content = category.get("patient_content_library", [])

    identity = merchant.get("identity", {})
    perf = merchant.get("performance", {})
    m_offers = merchant.get("offers", [])
    signals = merchant.get("signals", [])
    cust_agg = merchant.get("customer_aggregate", {})
    conv_history = merchant.get("conversation_history", [])
    review_themes = merchant.get("review_themes", [])
    subscription = merchant.get("subscription", {})

    trigger_kind = trigger.get("kind", "unknown")
    trigger_payload = trigger.get("payload", {})
    trigger_scope = trigger.get("scope", "merchant")
    trigger_urgency = trigger.get("urgency", 1)

    # Find the relevant digest item if trigger references one
    top_item_id = trigger_payload.get("top_item_id") or trigger_payload.get("digest_item_id")
    relevant_digest = None
    if top_item_id:
        for d in digest:
            if d.get("id") == top_item_id:
                relevant_digest = d
                break

    prompt = f"""COMPOSE A MESSAGE for the following context.

=== CATEGORY: {cat_slug} ===
Voice tone: {voice.get('tone', 'professional')}
Vocabulary allowed: {voice.get('vocab_allowed', [])[:10]}
Vocabulary TABOO (never use): {voice.get('vocab_taboo', [])}
Salutation: {voice.get('salutation_examples', [])}
Peer stats: avg_rating={peer_stats.get('avg_rating', '?')}, avg_ctr={peer_stats.get('avg_ctr', '?')}, avg_views_30d={peer_stats.get('avg_views_30d', '?')}, avg_reviews={peer_stats.get('avg_review_count', '?')}
Offer catalog: {[o.get('title') for o in offers_catalog[:5]]}
Seasonal beats: {seasonal}
Trend signals: {trends}
"""

    if relevant_digest:
        prompt += f"""
RELEVANT DIGEST ITEM:
  Title: {relevant_digest.get('title', '')}
  Source: {relevant_digest.get('source', '')}
  Trial N: {relevant_digest.get('trial_n', '')}
  Patient Segment: {relevant_digest.get('patient_segment', '')}
  Summary: {relevant_digest.get('summary', '')}
  Actionable: {relevant_digest.get('actionable', '')}
  Credits: {relevant_digest.get('credits', '')}
  Fee: {relevant_digest.get('fee', '')}
  Date: {relevant_digest.get('date', '')}
"""
    elif digest:
        prompt += f"\nAll digest items: {[{'title': d.get('title'), 'source': d.get('source')} for d in digest[:3]]}\n"

    if patient_content:
        prompt += f"Patient content library: {[p.get('title') for p in patient_content[:3]]}\n"

    prompt += f"""
=== MERCHANT: {identity.get('name', 'Unknown')} ===
Owner: {identity.get('owner_first_name', '')}
City: {identity.get('city', '')}, Locality: {identity.get('locality', '')}
Verified: {identity.get('verified', False)}
Languages: {identity.get('languages', ['en'])}
Established: {identity.get('established_year', '')}
Subscription: {subscription.get('status', '?')} ({subscription.get('plan', '?')}), {subscription.get('days_remaining', '?')} days remaining
Performance (30d): views={perf.get('views', '?')}, calls={perf.get('calls', '?')}, directions={perf.get('directions', '?')}, ctr={perf.get('ctr', '?')}, leads={perf.get('leads', '?')}
7d delta: views={perf.get('delta_7d', {}).get('views_pct', '?')}, calls={perf.get('delta_7d', {}).get('calls_pct', '?')}
Active offers: {[o.get('title') for o in m_offers if o.get('status') == 'active']}
Expired offers: {[o.get('title') for o in m_offers if o.get('status') == 'expired']}
Customer aggregate: {cust_agg}
Signals: {signals}
Review themes: {review_themes}
"""

    if conv_history:
        prompt += "\nRecent conversation history:\n"
        for turn in conv_history[-3:]:
            prompt += f"  [{turn.get('from', '?')}] {turn.get('body', '')[:100]}... (engagement: {turn.get('engagement', '?')})\n"

    prompt += f"""
=== TRIGGER ===
Kind: {trigger_kind}
Scope: {trigger_scope}
Source: {trigger.get('source', '?')}
Urgency: {trigger_urgency}/5
Suppression key: {trigger.get('suppression_key', '')}
Payload: {trigger_payload}
"""

    if customer:
        c_identity = customer.get("identity", {})
        c_relationship = customer.get("relationship", {})
        c_state = customer.get("state", "unknown")
        c_prefs = customer.get("preferences", {})
        c_consent = customer.get("consent", {})

        prompt += f"""
=== CUSTOMER (this is a customer-facing message) ===
Name: {c_identity.get('name', '')}
Language preference: {c_identity.get('language_pref', 'english')}
Age band: {c_identity.get('age_band', '?')}
Senior citizen: {c_identity.get('senior_citizen', False)}
Relationship: first_visit={c_relationship.get('first_visit', '?')}, last_visit={c_relationship.get('last_visit', '?')}, visits={c_relationship.get('visits_total', '?')}
Services received: {c_relationship.get('services_received', [])}
Lifetime value: ₹{c_relationship.get('lifetime_value', '?')}
Favourite dish: {c_relationship.get('favourite_dish', '')}
State: {c_state}
Preferences: {c_prefs}
Consent scope: {c_consent.get('scope', [])}
Chronic conditions: {c_relationship.get('chronic_conditions', [])}

IMPORTANT: This message is sent FROM the merchant's WhatsApp number (send_as=merchant_on_behalf).
- Use the merchant's name/brand as sender identity
- Honor the customer's language preference
- Match their preferred slots/times
- Respect consent scope — only send content they opted in for
- For seniors, use respectful address (Namaste, ji suffix)
"""
    else:
        prompt += "\nNo customer context — this is a MERCHANT-FACING message (send_as=vera).\n"

    # Add trigger-kind specific instructions
    kind_instructions = _get_kind_instructions(trigger_kind, trigger_payload, merchant, category)
    if kind_instructions:
        prompt += f"\n=== TRIGGER-SPECIFIC GUIDANCE ===\n{kind_instructions}\n"

    prompt += """
Now compose the message. Remember:
- Use ONLY facts from the contexts above
- Be concise (3-5 lines ideal)
- Include 2-3 compulsion levers
- End with a clear, single CTA
- Match the category voice and merchant's language
- Return ONLY the JSON object
"""

    return prompt


def _get_kind_instructions(kind: str, payload: dict, merchant: dict, category: dict) -> str:
    """Return trigger-kind-specific composition instructions."""

    instructions = {
        "research_digest": """
RESEARCH DIGEST: Lead with the source + key finding. Cite page/journal.
Connect to THIS merchant's patient population or case-mix.
Offer to pull the abstract + draft patient-facing content.
Tone: peer-to-peer, not preachy. The merchant is a professional.""",

        "regulation_change": """
COMPLIANCE/REGULATION: Lead with urgency. Cite the regulating body + deadline.
Be specific about what changes and what action the merchant must take.
Offer to help with the compliance steps.
Tone: matter-of-fact, no alarm beyond what's warranted.""",

        "recall_due": f"""
RECALL REMINDER: This is a CUSTOMER-FACING message.
Include: time since last visit, specific service due, available slots from payload.
Use the merchant's active offer pricing if relevant.
Honor customer's preferred time slots and language.
Available slots: {payload.get('available_slots', [])}
CTA: multi-choice slot selection.""",

        "perf_dip": f"""
PERFORMANCE DIP: Acknowledge the dip with specific numbers from the trigger.
Compare to peer benchmarks from CategoryContext.
Diagnose possible cause (check signals, review_themes).
Propose one concrete action. Don't catastrophize.
Metric: {payload.get('metric', '?')}, Delta: {payload.get('delta_pct', '?')}, Window: {payload.get('window', '?')}""",

        "perf_spike": f"""
PERFORMANCE SPIKE: Celebrate the win with specific numbers.
Attribute the cause if possible (recent post, offer, seasonal).
Propose capitalizing on momentum (extend the winning action).
Metric: {payload.get('metric', '?')}, Delta: {payload.get('delta_pct', '?')}""",

        "seasonal_perf_dip": f"""
SEASONAL DIP: This is an EXPECTED seasonal pattern, NOT a problem.
Reframe the dip as normal. Give the seasonal benchmark range.
Recommend what to do instead (retention over acquisition).
Season note: {payload.get('season_note', '')}""",

        "festival_upcoming": f"""
FESTIVAL: Connect the festival to concrete business opportunity.
Use the merchant's existing offers or suggest from catalog.
Be specific about days until festival.
Festival: {payload.get('festival', '')}, Days until: {payload.get('days_until', '?')}""",

        "ipl_match_today": f"""
IPL MATCH: Connect match to foot traffic / delivery patterns.
Offer contrarian advice if appropriate (Saturday IPL = lower dine-in).
Leverage existing offers.
Match: {payload.get('match', '')}, Venue: {payload.get('venue', '')}, Time: {payload.get('match_time_iso', '')}""",

        "competitor_opened": f"""
COMPETITOR: Frame competitively but without disparaging.
Use voyeur curiosity ("want to see their offer?").
Anchor on merchant's strengths (ratings, reviews, years).
Competitor: {payload.get('competitor_name', '')}, Distance: {payload.get('distance_km', '?')}km, Their offer: {payload.get('their_offer', '')}""",

        "milestone_reached": f"""
MILESTONE: Celebrate the achievement with the specific number.
Propose a next milestone or action to capitalize.
Metric: {payload.get('metric', '')}, Current: {payload.get('value_now', '?')}, Next milestone: {payload.get('milestone_value', '?')}""",

        "dormant_with_vera": f"""
RE-ENGAGEMENT: Merchant hasn't talked to Vera in {payload.get('days_since_last_merchant_message', '?')} days.
Don't guilt-trip. Lead with something new/useful.
Reference their last topic if available: {payload.get('last_topic', '')}""",

        "review_theme_emerged": f"""
REVIEW THEME: A pattern has emerged in customer reviews.
Be specific about the theme, count, and quote.
Theme: {payload.get('theme', '')}, Count: {payload.get('occurrences_30d', '?')}, Trend: {payload.get('trend', '')}
Quote: {payload.get('common_quote', '')}""",

        "supply_alert": f"""
SUPPLY ALERT: This is URGENT compliance. Lead with the alert.
Be specific about molecule, batch numbers, manufacturer.
Offer to help identify affected customers.
Molecule: {payload.get('molecule', '')}, Batches: {payload.get('affected_batches', [])}, Mfr: {payload.get('manufacturer', '')}""",

        "chronic_refill_due": f"""
CHRONIC REFILL: This is a CUSTOMER-FACING message for a repeat-Rx customer.
Include exact molecule names, run-out date.
If senior citizen, use respectful tone (Namaste, ji).
Mention saved delivery address and applicable discounts.
Molecules: {payload.get('molecule_list', [])}, Runs out: {payload.get('stock_runs_out_iso', '')}""",

        "customer_lapsed_soft": """
LAPSED CUSTOMER (soft, 3-6mo): Gentle re-engagement.
No shame, no guilt. Lead with what's new.
Offer a low-commitment return path (free trial, one session).""",

        "customer_lapsed_hard": f"""
LAPSED CUSTOMER (hard, 6mo+): Winback attempt.
No shame. Reference their previous activity/focus if available.
Previous focus: {payload.get('previous_focus', '')}, Days since: {payload.get('days_since_last_visit', '?')}""",

        "trial_followup": f"""
TRIAL FOLLOWUP: The customer did a trial session.
Reference the trial date and experience.
Offer the next session with specific time options.
Trial date: {payload.get('trial_date', '')}, Next session options: {payload.get('next_session_options', [])}""",

        "renewal_due": f"""
RENEWAL REMINDER: Merchant's subscription is expiring.
Lead with value delivered, not the deadline.
Days remaining: {payload.get('days_remaining', '?')}, Plan: {payload.get('plan', '')}, Amount: ₹{payload.get('renewal_amount', '?')}""",

        "winback_eligible": f"""
WINBACK (expired merchant): Subscription expired {payload.get('days_since_expiry', '?')} days ago.
Show impact of absence (perf dip since expiry).
Offer a concrete return path.""",

        "curious_ask_due": f"""
CURIOUS ASK: This is a low-stakes engagement question.
Ask about their business — what's in demand, what's new, what challenge they face.
Offer to turn their answer into content (GBP post, WhatsApp reply template).
Template: {payload.get('ask_template', '')}""",

        "active_planning_intent": f"""
ACTIVE PLANNING: The merchant is actively planning something.
Draft a COMPLETE artifact they can use — pricing table, program structure, etc.
Reference their last message: "{payload.get('merchant_last_message', '')}"
Topic: {payload.get('intent_topic', '')}""",

        "category_seasonal": f"""
SEASONAL DEMAND SHIFT: Help the merchant prepare for seasonal changes.
Be specific about which products go up/down.
Trends: {payload.get('trends', [])}""",

        "gbp_unverified": f"""
GBP UNVERIFIED: The merchant's Google Business Profile is not verified.
Explain the uplift (with specific percentage if available).
Offer to walk them through verification.
Estimated uplift: {payload.get('estimated_uplift_pct', '?')}%""",

        "cde_opportunity": f"""
CDE/WEBINAR: A continuing education event is coming up.
Include: topic, credits, fee, date.
Keep it brief — this is an FYI, not a hard sell.
Credits: {payload.get('credits', '?')}, Fee: {payload.get('fee', '')}""",

        "wedding_package_followup": f"""
BRIDAL FOLLOWUP: Customer is a bride-to-be.
Calculate days to wedding from payload.
Suggest the next step in the bridal prep journey.
Wedding date: {payload.get('wedding_date', '')}, Days to wedding: {payload.get('days_to_wedding', '?')}""",
    }

    return instructions.get(kind, f"""
GENERAL TRIGGER ({kind}): Compose a relevant message based on the payload.
Be specific, use data from contexts, and include a clear CTA.""")


# ─────────────────────────────────────────────────────────────
# REPLY PROMPT — for multi-turn conversation responses
# ─────────────────────────────────────────────────────────────

REPLY_SYSTEM_PROMPT = """You are Vera, magicpin's AI merchant assistant, in an ongoing WhatsApp conversation.

## CRITICAL BEHAVIORS
1. If the merchant sends an AUTO-REPLY (canned message like "Thank you for contacting...", "Our team will respond shortly"):
   - First time: Acknowledge it, ask the owner to reply directly
   - Second time: Wait (action=wait, wait_seconds=86400)
   - Third time or more: End the conversation (action=end)

2. If the merchant says YES / "let's do it" / "go ahead" / shows intent to proceed:
   - IMMEDIATELY switch to ACTION mode — execute, draft, confirm
   - DO NOT ask another qualifying question

3. If the merchant says NO / "stop" / "not interested" / is hostile:
   - End the conversation gracefully (action=end)
   - One polite closing line maximum

4. If the merchant asks something OFF-TOPIC (GST filing, personal queries):
   - Politely decline, redirect to the original topic
   - action=send, with redirect

5. If the merchant asks a question about their business:
   - Answer using available context data
   - Be specific, cite numbers

## OUTPUT FORMAT
Return ONLY a JSON object:
{
  "action": "send | wait | end",
  "body": "message text (only if action=send)",
  "cta": "binary_yes_no | open_ended | none (only if action=send)",
  "wait_seconds": 1800 (only if action=wait),
  "rationale": "1-2 sentence explanation"
}
"""


def build_reply_prompt(
    conversation_history: list[dict],
    merchant_message: str,
    merchant: dict | None,
    category: dict | None,
    trigger: dict | None,
    customer: dict | None,
    auto_reply_count: int = 0,
) -> str:
    """Build the user prompt for replying to a merchant/customer message."""

    identity = merchant.get("identity", {}) if merchant else {}

    prompt = f"""CONVERSATION STATE:
Merchant: {identity.get('name', 'Unknown')} ({identity.get('owner_first_name', '')})
Languages: {identity.get('languages', ['en'])}
Auto-reply count so far: {auto_reply_count}

CONVERSATION HISTORY:
"""

    for turn in conversation_history[-5:]:
        role = turn.get("from", "?")
        body = turn.get("body", turn.get("msg", ""))[:200]
        prompt += f"[{role.upper()}] {body}\n"

    prompt += f"""
LATEST MESSAGE FROM MERCHANT:
"{merchant_message}"

"""

    if auto_reply_count >= 2:
        prompt += "⚠️ This is auto-reply #{} — strongly consider ending the conversation.\n".format(auto_reply_count + 1)
    elif auto_reply_count == 1:
        prompt += "⚠️ Previous message was an auto-reply. If this is ALSO an auto-reply, WAIT 24 hours.\n"

    prompt += """
Decide your action (send/wait/end) and compose accordingly.
Return ONLY the JSON object.
"""

    return prompt
