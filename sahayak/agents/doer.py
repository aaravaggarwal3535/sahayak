"""
sahayak.agents.doer
~~~~~~~~~~~~~~~~~~~
Doer Agent – performs autonomous web automation on government portals
using Playwright (headless Chromium on AWS Fargate).

Two-phase operation:
  Phase 1 (plan)    → LLM generates structured automation steps as JSON.
  Phase 2 (execute) → Playwright executes the steps in a real browser.

If the LLM determines it needs user-supplied data (name, Aadhaar number,
etc.), it returns fields marked "ASK_USER" so the frontend can prompt
the user before re-invoking.
"""

from __future__ import annotations

import json
import logging

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from sahayak.llm import get_llm
from sahayak.state import SahayakState
from sahayak.automation.browser import AutomationStep, run_automation

logger = logging.getLogger(__name__)

# ── Planning prompt ────────────────────────────────────────────────────
_DOER_PLAN_PROMPT = """\
You are the Doer agent inside Sahayak, an AI assistant for Indian \
government services. The user wants you to fill a form or submit an \
application on a government portal.

Produce a STRICT JSON response with this schema — no markdown fences, \
no extra text:

{
  "portal_name": "<human-readable portal name>",
  "portal_url": "<full URL to navigate to>",
  "required_fields": {
    "<field_label>": {
      "selector": "<CSS selector or input name>",
      "type": "text|select|checkbox|radio",
      "value": "<known value OR 'ASK_USER'>",
      "description": "<what this field is for>",
      "options": ["<option1>", "<option2>"]  
    }
  },
  "steps": [
    {
      "action": "navigate|fill|select|click|wait|scroll|screenshot",
      "selector": "<CSS selector, label, or button text>",
      "value": "<URL, text value, or wait ms>",
      "description": "<what this step does>"
    }
  ]
}

RULES:
- If a field requires personal info (name, Aadhaar, phone, address, \
  DOB, etc.) that the user has NOT provided, set value to "ASK_USER".
- For every select/dropdown field (type=select), you MUST populate the \
  "options" array with the real choices available on that portal. \
  For Gender always include: ["Male", "Female", "Other"]. \
  For State include all 28 Indian states + UTs. \
  For Category include: ["General", "OBC", "SC", "ST"]. \
  Never leave "options" as an empty array for a select field.
- Include a "screenshot" step at the end so we can confirm completion.
- Use realistic CSS selectors for major government portals.
- Include wait steps after navigation and form submission.
- Known portals: pmkisan.gov.in, mera.pmjay.gov.in, \
  pmjdy.gov.in, nrega.nic.in, eshram.gov.in, umang.gov.in

CRITICAL: Return ONLY the raw JSON object. Do NOT wrap it in markdown \
code fences. Do NOT add any text before or after the JSON. The very \
first character of your response must be { and the last must be }.
"""


def _parse_plan(raw: str) -> dict:
    """Parse the LLM's JSON automation plan, handling edge cases."""
    import re

    text = raw.strip()

    # Strip markdown fences like ```json ... ``` or ``` ... ```
    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    text = text.strip()

    # Fix escaped braces from LLM confusing Python f-string syntax
    # e.g. {{ → {  and  }} → }
    text = text.replace("{{", "{").replace("}}", "}")

    # If there's extra text before the JSON, find the first {
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1:
        text = text[first_brace : last_brace + 1]

    # Try parsing as-is
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Fix common LLM JSON issues: single quotes → double quotes,
    # trailing commas, unquoted keys
    fixed = text
    fixed = re.sub(r"'([^']*)'", r'"\1"', fixed)   # single → double quotes
    fixed = re.sub(r",\s*([}\]])", r"\1", fixed)    # trailing commas

    try:
        return json.loads(fixed)
    except json.JSONDecodeError as exc:
        logger.error("Raw LLM output:\n%s", raw[:800])
        raise ValueError(f"Could not parse JSON: {exc}") from exc


def _build_steps(plan: dict) -> list[AutomationStep]:
    """Convert the LLM plan's step list into AutomationStep objects."""
    steps = []
    for s in plan.get("steps", []):
        steps.append(
            AutomationStep(
                action=s.get("action", "wait"),
                selector=s.get("selector", ""),
                value=s.get("value", ""),
                description=s.get("description", ""),
            )
        )
    return steps


def _get_missing_fields(plan: dict) -> dict:
    """Return fields that still need user input."""
    missing = {}
    for label, info in plan.get("required_fields", {}).items():
        if isinstance(info, dict) and info.get("value") == "ASK_USER":
            entry = {
                "description": info.get("description", label),
                "type": info.get("type", "text"),
                "options": info.get("options", []),
            }
            missing[label] = entry
    return missing




def doer_node(state: SahayakState) -> dict:
    """
    LangGraph node — two-phase form automation.

    Phase 1: Generate plan. If fields are missing → return them so the
             frontend can ask the user.
    Phase 2: If worker_output already has a plan with all fields filled,
             execute the Playwright automation.
    """

    # ── Check if we're in Phase 2 (re-invocation with filled fields) ──
    existing_plan = state.worker_output.get("plan") if state.worker_output else None

    if existing_plan and not _get_missing_fields(existing_plan):
        # All fields filled → EXECUTE the automation
        logger.info("Phase 2: Executing automation on %s", existing_plan.get("portal_url"))

        steps = _build_steps(existing_plan)
        result = run_automation(steps, headless=True)

        status = "completed" if result.success else "failed"
        logger.info(
            "Automation %s: %d/%d steps, page=%s",
            status, result.steps_completed, result.total_steps, result.page_title,
        )

        return {
            "worker_output": {
                "agent": "doer",
                "execution_status": status,
                "steps_completed": result.steps_completed,
                "total_steps": result.total_steps,
                "page_title": result.page_title,
                "page_url": result.page_url,
                "screenshots": result.screenshots[:3],  # limit payload size
                "error": result.error,
                "plan": existing_plan,
            },
            "messages": [
                AIMessage(
                    content=(
                        f"[Doer] Automation {status}. "
                        f"Completed {result.steps_completed}/{result.total_steps} steps. "
                        f"Final page: {result.page_title}"
                    )
                )
            ],
        }

    # ── Phase 1: Generate the automation plan ─────────────────────────
    llm = get_llm(max_tokens=2048)

    messages = [
        SystemMessage(content=_DOER_PLAN_PROMPT),
        HumanMessage(content=state.transcribed_text),
    ]

    response = llm.invoke(messages)

    try:
        plan = _parse_plan(response.content)
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning("Failed to parse Doer plan: %s", exc)
        return {
            "worker_output": {
                "agent": "doer",
                "execution_status": "error",
                "error": f"Could not generate automation plan: {exc}",
                "raw_response": response.content,
            },
            "messages": [
                AIMessage(content=f"[Doer] Failed to create plan: {exc}")
            ],
        }

    missing = _get_missing_fields(plan)

    if missing:
        # Need more info from user — return the plan + missing fields
        logger.info(
            "Phase 1: Plan generated for %s — %d fields need user input.",
            plan.get("portal_name", "unknown"),
            len(missing),
        )
        return {
            "worker_output": {
                "agent": "doer",
                "execution_status": "needs_input",
                "portal_name": plan.get("portal_name", ""),
                "portal_url": plan.get("portal_url", ""),
                "missing_fields": missing,
                "plan": plan,
            },
            "messages": [
                AIMessage(
                    content=(
                        f"[Doer] Plan ready for {plan.get('portal_name', 'portal')}. "
                        f"Need {len(missing)} fields from user: "
                        f"{', '.join(missing.keys())}"
                    )
                )
            ],
        }

    # All fields known → execute immediately
    logger.info(
        "Phase 1: Plan complete with all fields — executing immediately."
    )
    steps = _build_steps(plan)
    result = run_automation(steps, headless=True)

    status = "completed" if result.success else "failed"

    return {
        "worker_output": {
            "agent": "doer",
            "execution_status": status,
            "steps_completed": result.steps_completed,
            "total_steps": result.total_steps,
            "page_title": result.page_title,
            "page_url": result.page_url,
            "screenshots": result.screenshots[:3],
            "error": result.error,
            "plan": plan,
        },
        "messages": [
            AIMessage(
                content=(
                    f"[Doer] Automation {status}. "
                    f"Completed {result.steps_completed}/{result.total_steps} steps."
                )
            )
        ],
    }
