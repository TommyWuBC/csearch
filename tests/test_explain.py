from csearch.core.search.explain import explain_match


def test_explanations_are_deterministic_templates() -> None:
    assert explain_match(["identifier"]) == "Matched by an identifier match."
    assert explain_match(["docstring"]) == "Matched by a documentation match."
    assert explain_match(["vector"]) == "Matched by semantic similarity."
    assert explain_match(["graph"]) == "Matched by a related code symbol."
    assert explain_match(["vector", "lexical"]) == (
        "Matched by matching identifiers or documentation terms and semantic similarity."
    )
    assert explain_match([]) == "Matched by hybrid retrieval."
