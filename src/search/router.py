"""
패턴 4: 라우터 — 질문 유형별 도구 선택

질문 유형       처리 방식
-----------     ------------------------------------------------
사실 조회       Cypher 직접 (조/항/호/목 계층 탐색)
개념 검색       벡터 검색 → 그래프 확장
상황 판단       벡터 → 다중 Norm → 그래프 → 컨텍스트 반환
집계 질의       Cypher 집계 (count, collect)
"""
import re
from src.db_connection import Neo4jConnection
from src.search.vector_search import search_norms_by_vector
from src.search.graph_traversal import expand_norm_context, format_context_as_markdown
from src.search.cypher_search import fact_search_by_provision, count_sanctions_by_type

# 조/항/호/목 각각 개별 파싱 패턴
_ARTICLE_PATTERN = re.compile(r"제\s*(\d+)\s*조")
_PARA_PATTERN    = re.compile(r"제\s*(\d+)\s*항")
_ITEM_PATTERN    = re.compile(r"제\s*(\d+)\s*호")
_SUBITEM_PATTERN = re.compile(r"([가-힣])\s*목")

_AGGREGATE_KEYWORDS = ["몇 개", "몇가지", "종류 수", "건수", "몇 건", "집계", "count"]


def _parse_provision_ref(question: str) -> dict:
    """
    한국어 조문 참조를 파싱해 계층별 번호를 반환합니다.
    예) "제22조 제4항 제1호 다목" →
        {"article_num": "22", "para_num": "4", "item_num": "1", "subitem_num": "다"}
    """
    art_m  = _ARTICLE_PATTERN.search(question)
    para_m = _PARA_PATTERN.search(question)
    item_m = _ITEM_PATTERN.search(question)
    sub_m  = _SUBITEM_PATTERN.search(question)
    return {
        "article_num":  art_m.group(1)  if art_m  else None,
        "para_num":     para_m.group(1) if para_m else None,
        "item_num":     item_m.group(1) if item_m else None,
        "subitem_num":  sub_m.group(1)  if sub_m  else None,
    }


def _classify(question: str) -> str:
    if _ARTICLE_PATTERN.search(question):
        return "fact"
    if any(kw in question for kw in _AGGREGATE_KEYWORDS):
        return "aggregate"
    # 상황 판단: 주어·행위 묘사가 포함된 긴 문장
    if len(question) > 20 and ("했" in question or "하면" in question or "광고" in question):
        return "situation"
    return "concept"


def route_search(conn: Neo4jConnection, question: str, top_k: int = 5) -> dict:
    """
    질문을 분류하고 적합한 검색 파이프라인을 실행합니다.
    반환값: {"type": ..., "results": ..., "context_md": ...}
    """
    q_type = _classify(question)

    if q_type == "fact":
        provision_ref = _parse_provision_ref(question)
        results = fact_search_by_provision(conn, provision_ref)
        return {"type": "fact", "results": results, "context_md": None}

    if q_type == "aggregate":
        results = count_sanctions_by_type(conn, question)
        return {"type": "aggregate", "results": results, "context_md": None}

    # 개념 검색 / 상황 판단: 벡터 → 그래프 확장
    vector_hits = search_norms_by_vector(conn, question, top_k=top_k)
    norm_ids = [hit["normId"] for hit in vector_hits if hit.get("normId")]
    contexts = expand_norm_context(conn, norm_ids) if norm_ids else []
    context_md = format_context_as_markdown(contexts)

    return {
        "type": q_type,
        "results": contexts,
        "context_md": context_md,
    }
