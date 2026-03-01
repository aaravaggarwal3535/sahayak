"""
sahayak.state
~~~~~~~~~~~~~
Shared state definition for the LangGraph Supervisor → Worker pipeline.

The state flows through these stages:
  1. Voice audio arrives → transcribed text + detected language.
  2. Supervisor classifies intent → routes to one of three workers.
  3. Worker produces a result → Supervisor formats the final response.
"""

from __future__ import annotations

import enum
from typing import Annotated, Any, Literal, Optional, Sequence

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


# ── Intent categories the Supervisor can route to ──────────────────────
class IntentCategory(str, enum.Enum):
    """The three high-level intents the system recognises."""

    RESEARCH = "researcher"   # "How do I apply for PM-KISAN?"
    DO       = "doer"         # "Fill the Ayushman Bharat form for me."
    VERIFY   = "verifier"     # "Check if my Aadhaar card is valid."
    UNCLEAR  = "unclear"      # Needs clarification from the user.


# ── Top-level graph state shared by every node ─────────────────────────
class SahayakState(BaseModel):
    """
    Single source of truth that threads through the entire graph.

    Attributes
    ----------
    messages : Sequence[AnyMessage]
        Full conversation history (LangGraph's ``add_messages`` reducer
        appends new messages instead of overwriting).
    user_language : str
        BCP-47 language tag detected from the voice input
        (e.g. ``"hi-IN"``, ``"ta-IN"``, ``"bn-IN"``).
    transcribed_text : str
        Raw STT output from Amazon Transcribe.
    intent : IntentCategory | None
        Classification result produced by the Supervisor.
    worker_output : dict[str, Any]
        Structured payload returned by whichever worker was invoked.
    final_response : str
        Human-readable answer to be converted to speech via Amazon Polly.
    session_id : str
        DynamoDB partition key for persisting multi-turn context.
    confidence : float
        Supervisor's confidence score for the chosen intent (0-1).
    documents : list[dict[str, Any]]
        Documents retrieved by the RAG pipeline or uploaded for
        verification (Aadhaar / PAN images, etc.).
    error : str | None
        Set by any node that encounters a recoverable error so the
        Supervisor can decide how to proceed.
    """

    messages: Annotated[Sequence[AnyMessage], add_messages] = Field(
        default_factory=list,
    )
    user_language: str = Field(
        default="hi-IN",
        description="BCP-47 language tag detected from voice input.",
    )
    transcribed_text: str = Field(
        default="",
        description="Raw text from Amazon Transcribe.",
    )
    intent: Optional[IntentCategory] = Field(
        default=None,
        description="Supervisor-assigned intent category.",
    )
    worker_output: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured result from the invoked worker.",
    )
    final_response: str = Field(
        default="",
        description="Response string to be spoken back via Polly.",
    )
    session_id: str = Field(
        default="",
        description="DynamoDB session key for multi-turn state.",
    )
    confidence: float = Field(
        default=0.0,
        description="Supervisor confidence in the chosen intent (0–1).",
    )
    documents: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Retrieved / uploaded documents.",
    )
    error: Optional[str] = Field(
        default=None,
        description="Recoverable error message, if any.",
    )
