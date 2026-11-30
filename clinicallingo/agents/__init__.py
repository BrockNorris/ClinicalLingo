"""Three agents and the orchestrator that runs them.

    Researcher  finds the evidence      tools: dictionary retrieval, web search     writes no prose
    Explainer   writes the draft        tools: none                                 sees only the handoff
    Verifier    judges the draft        tools: none                                 sees only evidence + draft

Handoffs are the typed objects in contracts.py (ResearchHandoff, DraftHandoff, VerifierVerdict).
The orchestrator is plain code: a fixed sequence with at most one revision.
"""
