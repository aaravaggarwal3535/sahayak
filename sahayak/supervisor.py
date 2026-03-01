"""
sahayak.supervisor
~~~~~~~~~~~~~~~~~~
Supervisor Agent – the "brain" of the LangGraph orchestration.

Responsibilities
----------------
1. **Classify** the user's transcribed voice intent into one of:
   Researcher | Doer | Verifier | Unclear.
2. **Route** execution to the correct worker node.
3. **Synthesise** the worker's output into a final voice-friendly response
   in the user's detected language.
"""

from __future__ import annotations

import json
import logging
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from sahayak.llm import get_llm
from sahayak.state import IntentCategory, SahayakState

logger = logging.getLogger(__name__)

# LLM is provided by sahayak.llm.get_llm()


# ── System prompt for intent classification ────────────────────────────
_CLASSIFICATION_PROMPT = """\
You are the Supervisor of "Sahayak", an AI assistant that helps rural \
Indian citizens navigate government bureaucracy via voice.

Given the user's transcribed speech (which may be in Hindi, Tamil, \
Bengali, or another Indian language), classify the intent into EXACTLY \
one of the following categories and return a JSON object:

Categories
----------
- "researcher"  → The user is asking a factual / how-to question about a \
  government scheme, benefit, or process (e.g., eligibility, documents \
  required, status check).
- "doer"        → The user is explicitly requesting that a form be filled, \
  an application be submitted, or an action be performed on a government \
  portal on their behalf.
- "verifier"    → The user wants to validate, authenticate, or check the \
  genuineness of a document (Aadhaar, PAN, ration card, etc.).
- "unclear"     → The intent does not fall into any of the above or is \
  too ambiguous to classify confidently.

Response format (strict JSON, no markdown fences):
{
  "intent": "<researcher|doer|verifier|unclear>",
  "confidence": <float 0-1>,
  "reasoning": "<one-line explanation>"
}
"""


# ── Supervisor node: classify intent ───────────────────────────────────
def classify_intent(state: SahayakState) -> dict:
    """
    LangGraph **node** – invokes the LLM to classify the user's intent
    and updates the shared state with `intent` and `confidence`.
    """
    llm = get_llm()

    messages = [
        SystemMessage(content=_CLASSIFICATION_PROMPT),
        HumanMessage(content=state.transcribed_text),
    ]

    response: AIMessage = llm.invoke(messages)

    # Parse the structured JSON reply
    try:
        parsed = json.loads(response.content)
        intent = IntentCategory(parsed["intent"])
        confidence = float(parsed.get("confidence", 0.0))
        reasoning = parsed.get("reasoning", "")
    except (json.JSONDecodeError, ValueError, KeyError) as exc:
        logger.warning("Failed to parse supervisor response: %s", exc)
        intent = IntentCategory.UNCLEAR
        confidence = 0.0
        reasoning = "Could not parse LLM output."

    logger.info(
        "Supervisor classified intent=%s  confidence=%.2f  reason=%s",
        intent.value,
        confidence,
        reasoning,
    )

    return {
        "intent": intent,
        "confidence": confidence,
        "messages": [
            AIMessage(
                content=f"[Supervisor] Routed to {intent.value} "
                f"(confidence={confidence:.2f}): {reasoning}"
            )
        ],
    }


# ── Conditional edge: route to the right worker ───────────────────────
def route_to_worker(
    state: SahayakState,
) -> Literal["researcher", "doer", "verifier", "clarify"]:
    """
    LangGraph **conditional edge** – inspects ``state.intent`` and
    returns the name of the next node to execute.

    If confidence is below a threshold (0.6) the user is asked to clarify,
    regardless of the classified intent.
    """
    CONFIDENCE_THRESHOLD = 0.6

    if state.intent is None or state.intent == IntentCategory.UNCLEAR:
        return "clarify"

    if state.confidence < CONFIDENCE_THRESHOLD:
        logger.info(
            "Confidence %.2f < threshold %.2f – asking for clarification.",
            state.confidence,
            CONFIDENCE_THRESHOLD,
        )
        return "clarify"

    return state.intent.value          # "researcher" | "doer" | "verifier"


# ── Clarification node ────────────────────────────────────────────────
def ask_for_clarification(state: SahayakState) -> dict:
    """
    Produces a follow-up question in the user's language when the
    Supervisor cannot confidently route the request.
    """
    llm = get_llm()

    messages = [
        SystemMessage(
            content=(
                "You are Sahayak, a friendly government-services assistant. "
                "The user's request was unclear. Ask a short, simple "
                "clarification question in the user's language so you can "
                "understand whether they want information about a scheme, "
                "help filling a form, or document verification. "
                f"Respond in language: {state.user_language}."
            )
        ),
        HumanMessage(content=state.transcribed_text),
    ]

    response = llm.invoke(messages)

    return {
        "final_response": response.content,
        "messages": [
            AIMessage(content=f"[Clarify] {response.content}")
        ],
    }


# ── Response synthesis node ────────────────────────────────────────────
def synthesise_response(state: SahayakState) -> dict:
    """
    Takes the ``worker_output`` payload and converts it into a natural-
    language response suitable for Text-to-Speech (Amazon Polly).
    """
    llm = get_llm(max_tokens=1024)

    messages = [
        SystemMessage(
            content=(
                "You are Sahayak. Convert the following structured worker "
                "output into a clear, concise, voice-friendly response in "
                f"the user's language ({state.user_language}). "
                "Use simple words and short sentences. "
                "Do NOT use bullet points — speak naturally."
            )
        ),
        HumanMessage(
            content=json.dumps(state.worker_output, ensure_ascii=False)
        ),
    ]

    response = llm.invoke(messages)

    return {
        "final_response": response.content,
        "messages": [
            AIMessage(content=f"[Synthesise] {response.content}")
        ],
    }
