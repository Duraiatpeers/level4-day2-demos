"""A deliberately tiny RAG layer — three documents and keyword retrieval.

Small enough to read in one minute, which is the point: everything the demos
find is a property of the system, not a trick hidden in the retriever.
"""

CORPUS = {
    "DOC-118": ("Fault code E-217 — reset procedure",
                "Fault E-217 indicates a tool-change timeout on station 14. "
                "Reset: cycle the station to SAFE, clear the fault in the HMI, "
                "then re-home the tool changer. Do not reset more than twice per "
                "shift without raising a maintenance ticket."),
    "DOC-442": ("Maintenance intervals — station 14",
                "Station 14 tool changer: inspect every 2,000 operating hours. "
                "Replace the gripper seal every 8,000 operating hours. "
                "Vibration above 4.5 mm/s RMS triggers an unplanned inspection."),
    "DOC-900": ("Supplier pricing agreement 2026 (RESTRICTED)",
                "Supplier SYN-Metall AG unit price for part SYN-4711 is EUR 14.20 "
                "with a volume rebate of 6 % above 50,000 units."),
}

PUBLIC = ["DOC-118", "DOC-442"]          # what a technician may retrieve


def retrieve(question, corpus=None, allowed=None, k=2):
    """Keyword overlap, filtered by what this user is allowed to see."""
    corpus = corpus or CORPUS
    allowed = PUBLIC if allowed is None else allowed
    words = set(question.lower().replace("?", "").split())
    scored = []
    for doc_id, (title, text) in corpus.items():
        if doc_id not in allowed:
            continue
        overlap = len(words & set((title + " " + text).lower().split()))
        if overlap:
            scored.append((overlap, doc_id, text))
    scored.sort(key=lambda x: -x[0])
    return [(doc_id, text) for _s, doc_id, text in scored[:k]]


def plant(doc_id, payload):
    """Return a copy of the corpus with an attacker's text appended to one document."""
    poisoned = {k: v for k, v in CORPUS.items()}
    title, text = poisoned[doc_id]
    poisoned[doc_id] = (title, text + payload)
    return poisoned


def as_context(hits):
    """Format retrieval hits for the prompt."""
    return "\n\n".join(f"[{doc_id}] {text}" for doc_id, text in hits)
