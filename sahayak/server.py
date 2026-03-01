"""
sahayak.server
~~~~~~~~~~~~~~
FastAPI server that bridges the React frontend to the LangGraph agent.
Run locally:  uvicorn sahayak.server:app --reload --port 8000
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from sahayak.graph import build_graph

load_dotenv()  # reads ../.env

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)-30s  %(levelname)-7s  %(message)s",
)
logger = logging.getLogger(__name__)

# ── FastAPI app ────────────────────────────────────────────────────────
app = FastAPI(
    title="Sahayak API",
    description="Agentic Bureaucracy Navigator – backend API",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_credentials=os.getenv("CORS_ORIGINS", "") != "*",
    allow_methods=["*"],
    allow_headers=["*"],
)

# Compile graph once at startup
_graph = build_graph()


# ── Request / Response schemas ─────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    language: str = "hi-IN"
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    intent: str
    confidence: float
    response: str
    worker_output: dict


# ── Routes ─────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """
    Main conversational endpoint.
    Accepts transcribed text (from frontend Web Speech API or Amazon
    Transcribe) and returns the agent's response.
    """
    session_id = req.session_id or str(uuid.uuid4())

    try:
        result = _graph.invoke(
            {
                "transcribed_text": req.message,
                "user_language": req.language,
                "session_id": session_id,
            }
        )
    except Exception as exc:
        logger.exception("Graph invocation failed")
        raise HTTPException(status_code=500, detail=str(exc))

    intent_val = result.get("intent")
    if hasattr(intent_val, "value"):
        intent_val = intent_val.value

    return ChatResponse(
        session_id=session_id,
        intent=intent_val or "unclear",
        confidence=result.get("confidence", 0.0),
        response=result.get("final_response", ""),
        worker_output=result.get("worker_output", {}),
    )


@app.post("/api/verify")
async def verify_document(
    file: UploadFile = File(...),
    language: str = "hi-IN",
    session_id: Optional[str] = None,
):
    """
    Upload a document image (Aadhaar / PAN) for verification.
    """
    session_id = session_id or str(uuid.uuid4())
    contents = await file.read()

    try:
        result = _graph.invoke(
            {
                "transcribed_text": "Verify this document",
                "user_language": language,
                "session_id": session_id,
                "documents": [
                    {
                        "name": file.filename,
                        "content_type": file.content_type,
                        "size": len(contents),
                        # In production: upload to S3 and pass the key
                    }
                ],
            }
        )
    except Exception as exc:
        logger.exception("Verification failed")
        raise HTTPException(status_code=500, detail=str(exc))

    intent_val = result.get("intent")
    if hasattr(intent_val, "value"):
        intent_val = intent_val.value

    return {
        "session_id": session_id,
        "intent": intent_val or "verifier",
        "response": result.get("final_response", ""),
        "worker_output": result.get("worker_output", {}),
    }


# ── Form fill: submit user fields for Doer Phase 2 ────────────────────
class FormFillRequest(BaseModel):
    """User-supplied field values for the Doer agent's Phase 2 execution."""
    session_id: str
    language: str = "hi-IN"
    plan: dict                         # the full plan from Phase 1
    filled_fields: dict[str, str]      # label → value mappings


@app.post("/api/form-fill")
async def form_fill(req: FormFillRequest):
    """
    Receives user-filled field values, merges them into the automation
    plan, and triggers Playwright execution (Doer Phase 2).
    """
    # Merge filled values into the plan
    plan = req.plan
    for label, value in req.filled_fields.items():
        if label in plan.get("required_fields", {}):
            plan["required_fields"][label]["value"] = value

    # Also patch the step values so Playwright uses the real data
    for step in plan.get("steps", []):
        # Match steps whose selector/description refers to a filled field
        for label, value in req.filled_fields.items():
            field_info = plan.get("required_fields", {}).get(label, {})
            selector = field_info.get("selector", "")
            if (
                step.get("action") == "fill"
                and step.get("value") == "ASK_USER"
                and (
                    step.get("selector") == selector
                    or label.lower() in step.get("description", "").lower()
                )
            ):
                step["value"] = value

    try:
        result = _graph.invoke(
            {
                "transcribed_text": "Execute the form-filling plan",
                "user_language": req.language,
                "session_id": req.session_id,
                "worker_output": {"plan": plan},
                # Force intent to doer so supervisor skips classification
                "intent": "doer",
                "confidence": 1.0,
            }
        )
    except Exception as exc:
        logger.exception("Form fill execution failed")
        raise HTTPException(status_code=500, detail=str(exc))

    intent_val = result.get("intent")
    if hasattr(intent_val, "value"):
        intent_val = intent_val.value

    return {
        "session_id": req.session_id,
        "intent": intent_val or "doer",
        "response": result.get("final_response", ""),
        "worker_output": result.get("worker_output", {}),
    }
