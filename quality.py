from search import investigate, metrics


def evaluate_answer(db, w, q, truth, a, p):
    result = investigate(db, w, q, {}, None)
    ids = set(result["citations"])
    expected = p.get("expected", {})
    # Numeric checks use human-supplied ground truth, independent of the calculator.
    scores = [
        abs(result["totals"][k] - float(v)) < 0.005 if k in result["totals"] else False
        for k, v in expected.items()
    ]
    return dict(
        answer=result["answer"],
        citations=list(ids),
        coverage=len(ids & truth) / len(truth) if truth else None,
        citation_correctness=len(ids & truth) / len(ids) if ids else None,
        numeric_accuracy=sum(scores) / len(scores) if scores else None,
        tool_accuracy=int(result["intent"] == p["intent"]) if p.get("intent") else None,
        abstention=int(("Insufficient evidence" in result["answer"]) == p["abstain"])
        if "abstain" in p
        else None,
    )
