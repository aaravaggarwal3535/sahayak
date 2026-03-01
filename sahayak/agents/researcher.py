"""
sahayak.agents.researcher
~~~~~~~~~~~~~~~~~~~~~~~~~
Researcher Agent – answers "how-to" questions about government schemes
using RAG over Amazon OpenSearch / Pinecone vector store.
"""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from sahayak.llm import get_llm
from sahayak.state import SahayakState

logger = logging.getLogger(__name__)

_RESEARCHER_PROMPT = """\
You are the Researcher agent inside Sahayak. Your job is to answer \
factual questions about Indian government schemes, benefits, and \
processes for rural citizens.

Use the retrieved context below to form your answer. If the context is \
insufficient, say so honestly — never fabricate information.

Retrieved context:
{context}
"""


def _retrieve_context(query: str) -> str:
    """
    Placeholder – calls the OpenSearch / Pinecone vector store to
    retrieve relevant chunks.

    TODO: wire up actual retriever (OpenSearchVectorSearch or
    PineconeVectorStore from langchain_community).
    """
    logger.info("Retrieving context for: %s", query)
    # In production, this would perform a k-NN / hybrid search.
    return (
        "[No live retriever configured. "
        "Replace this stub with OpenSearch / Pinecone retrieval.]"
    )


def researcher_node(state: SahayakState) -> dict:
    """LangGraph node – runs RAG retrieval + LLM generation."""
    context = _retrieve_context(state.transcribed_text)

    llm = get_llm(temperature=0.2, max_tokens=1024)

    messages = [
        SystemMessage(content=_RESEARCHER_PROMPT.format(context=context)),
        HumanMessage(content=state.transcribed_text),
    ]

    response = llm.invoke(messages)

    return {
        "worker_output": {
            "agent": "researcher",
            "answer": response.content,
            "sources": [],           # populated once retriever is live
        },
        "messages": [
            AIMessage(content=f"[Researcher] {response.content}")
        ],
    }
