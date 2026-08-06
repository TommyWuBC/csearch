import json
from pathlib import Path

from csearch.core.schema import IndexMeta, OpenCommands, QueryResult, RelatedItem, ResultItem


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "result_v1.json"


def test_query_result_matches_v1_golden_fixture() -> None:
    result = QueryResult(
        query="where do we validate the checkout form",
        index_meta=IndexMeta(
            repo_root="/abs/path",
            indexed_at="2026-07-08T19:04:11Z",
            embedding_model="jinaai/jina-embeddings-v2-base-code",
            graph_source="graphify@0.9.9 | none",
            stale_files=0,
        ),
        results=[
            ResultItem(
                rank=1,
                file_path="src/checkout/form.ts",
                start_line=41,
                end_line=87,
                kind="function",
                symbol="checkCheckoutFields",
                language="typescript",
                score=0.91,
                matched_via=["vector", "identifier:checkout", "docstring:form"],
                explanation=(
                    "Strong semantic match to the query; identifier contains 'checkout'; "
                    "docstring mentions form fields."
                ),
                snippet="export function checkCheckoutFields(form: CheckoutForm) { ...",
                open=OpenCommands(
                    vscode="code -g src/checkout/form.ts:41",
                    generic="src/checkout/form.ts:41",
                ),
                related=[
                    RelatedItem(
                        relation="called_by",
                        file_path="src/routes/checkout.ts",
                        line=112,
                        symbol="postCheckout",
                        edge_confidence="EXTRACTED",
                    ),
                    RelatedItem(
                        relation="imports",
                        file_path="src/checkout/rules.ts",
                        line=1,
                        symbol="rules",
                        edge_confidence="EXTRACTED",
                    ),
                ],
            )
        ],
        no_confident_match=False,
    )

    expected = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert result.model_dump(mode="json") == expected
    assert QueryResult.model_validate(expected) == result

