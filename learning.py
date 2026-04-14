# learning.py
"""
After a plan is approved (smart_router → "end"), call this module to:
  1. Append an observation to learned_preferences.raw_observations
  2. Ask the LLM to rewrite the preference summary based on all evidence

The updated summary is injected into future prompts alongside user_memory_prompt().
"""

import json
from datetime import datetime, timezone
from config import llm
from db.postgres import (
    get_learned_preferences,
    upsert_learned_preferences,
    get_plans_for_user,
)

def _build_synthesis_prompt(user_name: str, old_summary: str, recent_plans: list[dict]) -> str:
    plans_text = "\n\n".join(
        f"[Plan {i+1} — {p['created_at'].strftime('%Y-%m-%d')}]\n"
        f"Request: {p['input_request']}\n"
        f"Plan: {p['final_plan']}"
        for i, p in enumerate(recent_plans[-5:])  # last 5 plans only
    )
    return f"""You are updating a preference profile for a user named {user_name}.

CURRENT PREFERENCE SUMMARY (may be empty on first run):
{old_summary or "(none yet)"}

RECENTLY APPROVED PLANS (these were accepted by the user — use them as evidence of what they like):
{plans_text}

TASK:
Rewrite the preference summary as a concise, plain-text paragraph (max 150 words).
- Extract patterns: time of day preferences, activity types, pacing, indoor vs outdoor, structured vs flexible.
- Note anything the user consistently includes or avoids.
- Do NOT invent preferences — only reflect what the plans show.
- Write in third person: "The user prefers…"
- If there is not enough evidence yet, write a short placeholder like "Insufficient data — only N plan(s) recorded so far."

Return ONLY the summary paragraph. No preamble, no labels.
"""

def update_learned_preferences(
    user_id: str,
    user_name: str,
    new_plan_id: str,
    new_plan_input: str,
    new_plan_text: str,
) -> str:
    """
    Call after a plan is saved. Updates raw_observations and regenerates summary.
    Returns the new summary string.
    """
    # Build the observation record to append
    observation = {
        "plan_id": new_plan_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "input_request": new_plan_input,
        "plan_snippet": new_plan_text[:300],  # first 300 chars for quick scanning
    }

    # Fetch existing summary (may be None on first run)
    existing = get_learned_preferences(user_id)
    old_summary = existing["summary"] if existing else ""

    # Fetch all plans for this user to give the LLM full context
    all_plans = get_plans_for_user(user_id, limit=10)

    # Ask the LLM to synthesise a new summary
    prompt = _build_synthesis_prompt(user_name, old_summary, all_plans)
    response = llm.invoke(prompt)
    new_summary = response.content.strip()

    # Persist: append observation + store new summary
    upsert_learned_preferences(
        user_id=user_id,
        new_summary=new_summary,
        new_observation=observation,
    )
    return new_summary

def get_preference_summary(user_id: str) -> str:
    """Returns the current learned preference summary, or empty string."""
    row = get_learned_preferences(user_id)
    return row["summary"] if row else ""