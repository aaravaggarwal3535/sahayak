"""
sahayak.graph
~~~~~~~~~~~~~
Assembles the full LangGraph StateGraph for the Sahayak multi-agent
system.

Graph topology
--------------
         ┌──────────────┐
         │  START        │
         └──────┬───────┘
                ▼
        ┌───────────────┐
        │  classify      │   (Supervisor: intent classification)
        └───────┬───────┘
                ▼
        ┌───────────────┐
        │  route         │   (conditional edge)
        └──┬────┬────┬──┘
           │    │    │
     ┌─────┘    │    └──────┐
     ▼          ▼           ▼
 researcher    doer      verifier     ← worker nodes
     │          │           │
     └────┬─────┘───────────┘
          ▼
   ┌──────────────┐
   │  synthesise   │   (format final voice response)
   └──────┬───────┘
          ▼
   ┌──────────────┐
   │     END       │
   └──────────────┘

If confidence is too low or intent is unclear, the graph detours
through a "clarify" node that asks the user to rephrase, then ends.
"""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from sahayak.state import SahayakState
from sahayak.supervisor import (
    ask_for_clarification,
    classify_intent,
    route_to_worker,
    synthesise_response,
)
from sahayak.agents.researcher import researcher_node
from sahayak.agents.doer import doer_node
from sahayak.agents.verifier import verifier_node


def build_graph() -> StateGraph:
    """
    Construct and compile the Sahayak LangGraph.

    Returns a compiled ``StateGraph`` that can be invoked with:

        graph = build_graph()
        result = graph.invoke({"transcribed_text": "...", ...})
    """

    graph = StateGraph(SahayakState)

    # ── Register nodes ────────────────────────────────────────────────
    graph.add_node("classify", classify_intent)
    graph.add_node("researcher", researcher_node)
    graph.add_node("doer", doer_node)
    graph.add_node("verifier", verifier_node)
    graph.add_node("clarify", ask_for_clarification)
    graph.add_node("synthesise", synthesise_response)

    # ── Edges ─────────────────────────────────────────────────────────
    # Entry → Supervisor classification
    graph.set_entry_point("classify")

    # Supervisor → conditional routing
    graph.add_conditional_edges(
        source="classify",
        path=route_to_worker,            # returns node name
        path_map={
            "researcher": "researcher",
            "doer": "doer",
            "verifier": "verifier",
            "clarify": "clarify",
        },
    )

    # Each worker → synthesise response
    graph.add_edge("researcher", "synthesise")
    graph.add_edge("doer", "synthesise")
    graph.add_edge("verifier", "synthesise")

    # Synthesise → END
    graph.add_edge("synthesise", END)

    # Clarify → END  (user will re-invoke with a new utterance)
    graph.add_edge("clarify", END)

    return graph.compile()
