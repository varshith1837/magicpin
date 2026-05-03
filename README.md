# Vera 2.0 — magicpin AI Challenge Submission

## Approach

**Architecture**: FastAPI server with 5 endpoints, backed by an in-memory versioned context store, an LLM-powered composer engine, and a multi-turn conversation state machine.

### Core Design Decisions

1. **Trigger-kind routing**: Each trigger kind (research_digest, recall_due, perf_dip, etc.) gets a specialized prompt template that injects kind-specific composition instructions. This ensures the message shape matches what the trigger demands (source citations for research, slot offerings for recalls, data anchoring for performance).

2. **4-context injection**: Every composition receives the full 4-context set (category, merchant, trigger, customer) as structured data in the prompt, not as free-text. This prevents hallucination — the LLM can only use facts present in the contexts.

3. **Multi-provider LLM support**: The composer supports Gemini, OpenAI, Anthropic, Groq, and DeepSeek via a unified interface. Falls back to a rule-based composer when no API key is available.

4. **Conversation state machine**: The conversation manager classifies each merchant reply (auto-reply, hostile, commit, off-topic, question, engaged) and adjusts behavior:
   - Auto-reply: escalating backoff (nudge → wait 24h → end)
   - Hostile: immediate graceful exit + merchant suppression
   - Commit: instant switch to action mode
   - Off-topic: polite redirect

5. **Post-LLM validation**: Every composed message is checked for taboo words from the category voice profile, correct send_as attribution, and suppression key presence.

### Tradeoffs Made

- **In-memory state**: All contexts and conversation state live in memory. Acceptable for the test window (~60 min) but wouldn't survive restarts. A production system would use Redis.
- **Temperature 0.2**: Slightly above deterministic to allow natural variation while keeping outputs predictable. Trade-off between creativity and consistency.
- **No RAG/retrieval**: Digest items are injected directly into the prompt rather than embedded and retrieved. With only 5 items per category, full injection is feasible and more reliable.

### What Additional Context Would Help Most

1. **Real merchant conversation logs** — the seed conversation histories are minimal; seeing 50+ real multi-turn conversations would dramatically improve reply quality.
2. **Offer verification data** — knowing which offers are actually bookable vs. display-only would prevent promising slots that don't exist.
3. **Regional language patterns** — more examples of natural Hindi-English code-mixing per city/region would improve language matching.

## How to Run

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set your LLM API key
cp .env.example .env
# Edit .env with your API key

# 3. Expand the dataset
python dataset/generate_dataset.py --seed-dir dataset --out expanded

# 4. Start the bot
python bot.py
# or: uvicorn bot:app --host 0.0.0.0 --port 8080

# 5. Generate submission
python generate_submission.py --dataset-dir expanded --out submission.jsonl

# 6. Test with judge simulator
python judge_simulator.py
```

## Files

| File | Purpose |
|---|---|
| `bot.py` | FastAPI server — 5 endpoints |
| `context_store.py` | In-memory versioned context storage |
| `composer.py` | LLM-powered message composition |
| `prompts.py` | Trigger-kind-specific prompt templates |
| `conversation_manager.py` | Multi-turn state machine |
| `conversation_handlers.py` | Optional `respond()` interface |
| `generate_submission.py` | Produces submission.jsonl |
