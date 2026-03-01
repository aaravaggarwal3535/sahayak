"""
sahayak.agents.verifier
~~~~~~~~~~~~~~~~~~~~~~~
Verifier Agent – validates documents (Aadhaar, PAN, ration card, etc.)
using Amazon Textract for OCR and a fraud-detection ML model.
"""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from sahayak.llm import get_llm
from sahayak.state import SahayakState

logger = logging.getLogger(__name__)


def _run_textract(document: dict) -> dict:
    """
    Placeholder – calls Amazon Textract AnalyzeDocument API.

    TODO: integrate boto3 textract client:
        client = boto3.client("textract", region_name="ap-south-1")
        response = client.analyze_document(
            Document={"Bytes": raw_bytes},
            FeatureTypes=["FORMS", "TABLES"],
        )
    """
    logger.info("Running Textract OCR on document: %s", document.get("name"))
    return {
        "extracted_text": "[Textract stub – no live extraction]",
        "fields": {},
    }


def _run_fraud_check(extracted: dict) -> dict:
    """
    Placeholder – runs a fraud / authenticity ML model on extracted
    document fields.

    TODO: call SageMaker endpoint or a local model.
    """
    return {
        "is_authentic": True,
        "confidence": 0.0,
        "flags": [],
    }


def verifier_node(state: SahayakState) -> dict:
    """LangGraph node – orchestrates OCR → fraud check → LLM summary."""
    doc = state.documents[0] if state.documents else {}

    extracted = _run_textract(doc)
    fraud_result = _run_fraud_check(extracted)

    # Use LLM to produce a human-friendly verification summary.
    llm = get_llm()

    messages = [
        SystemMessage(
            content=(
                "You are the Verifier agent inside Sahayak. "
                "Summarise the document verification result for the user "
                f"in their language ({state.user_language}). "
                "Be clear about whether the document appears genuine."
            )
        ),
        HumanMessage(
            content=(
                f"Extracted text: {extracted['extracted_text']}\n"
                f"Fraud check result: {fraud_result}"
            ),
        ),
    ]

    response = llm.invoke(messages)

    return {
        "worker_output": {
            "agent": "verifier",
            "ocr": extracted,
            "fraud": fraud_result,
            "summary": response.content,
        },
        "messages": [
            AIMessage(content=f"[Verifier] {response.content}")
        ],
    }
