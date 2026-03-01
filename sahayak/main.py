"""
sahayak.main
~~~~~~~~~~~~
Lambda-compatible entry point for the Sahayak system.

Local usage
-----------
    python -m sahayak.main

AWS Lambda
----------
    Export ``lambda_handler`` as the handler function.
"""

from __future__ import annotations

import json
import logging
import uuid

from sahayak.graph import build_graph
from sahayak.state import SahayakState

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)-30s  %(levelname)-7s  %(message)s",
)
logger = logging.getLogger(__name__)

# Compile once at module level so cold starts only pay the cost once.
_compiled_graph = build_graph()


# ── AWS Lambda handler ─────────────────────────────────────────────────
def lambda_handler(event: dict, context) -> dict:
    """
    AWS Lambda entry point.

    Expected ``event`` shape (after API Gateway mapping):
    {
      "transcribed_text": "मुझे पीएम किसान के बारे में बताइए",
      "user_language": "hi-IN",
      "session_id": "optional-uuid"
    }
    """
    transcribed_text = event.get("transcribed_text", "")
    user_language = event.get("user_language", "hi-IN")
    session_id = event.get("session_id") or str(uuid.uuid4())
    documents = event.get("documents", [])

    logger.info(
        "Incoming request  session=%s  lang=%s  text=%s",
        session_id,
        user_language,
        transcribed_text[:80],
    )

    result = _compiled_graph.invoke(
        {
            "transcribed_text": transcribed_text,
            "user_language": user_language,
            "session_id": session_id,
            "documents": documents,
        }
    )

    return {
        "statusCode": 200,
        "body": json.dumps(
            {
                "session_id": session_id,
                "intent": result.get("intent", "unclear"),
                "confidence": result.get("confidence", 0.0),
                "response": result.get("final_response", ""),
                "worker_output": result.get("worker_output", {}),
            },
            ensure_ascii=False,
        ),
    }


# ── Local CLI entry point ─────────────────────────────────────────────
if __name__ == "__main__":
    # Quick smoke-test with a sample Hindi query.
    sample_event = {
        "transcribed_text": "मुझे पीएम किसान योजना के बारे में बताइए",
        "user_language": "hi-IN",
        "session_id": str(uuid.uuid4()),
    }
    print("\n🔹 Invoking Sahayak graph with sample event…\n")
    resp = lambda_handler(sample_event, None)
    print(json.dumps(json.loads(resp["body"]), indent=2, ensure_ascii=False))
