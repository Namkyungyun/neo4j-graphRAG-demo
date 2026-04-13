from src.search.router import route_search
from src.search.vector_search import search_norms_by_vector
from src.search.graph_traversal import expand_norm_context, format_context_as_markdown
from src.search.cypher_search import fact_search_by_provision, aggregate_search, count_sanctions_by_type


def print_results(results: list[dict]):
    if not results:
        print("검색 결과 없음")
        return
    for i, row in enumerate(results, 1):
        print(f"[{i}] {row}")
