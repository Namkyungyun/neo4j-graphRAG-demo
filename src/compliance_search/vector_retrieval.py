"""
벡터 검색 단계 — Norm 후보 추출

Top-K=10 + 임계값 0.75 동시 적용:
  - 0.75 미만: False Positive 급증 (무관한 Norm 다수 포함)
  - 0.85 이상: Recall 하락 (우회 표현 놓침)
  - 보험광고 도메인 권장 범위: 0.72 ~ 0.78
"""

from src.db_connection import Neo4jConnection
from src.search.vector_search import search_norms_by_vector

# 기본 임계값 및 Top-K
DEFAULT_THRESHOLD: float = 0.75
DEFAULT_TOP_K: int = 10


def retrieve_candidate_norms(
    conn: Neo4jConnection,
    chunks: list[str],
    threshold: float = DEFAULT_THRESHOLD,
    top_k: int = DEFAULT_TOP_K,
) -> list[dict]:
    """
    분할된 청크 각각에 대해 벡터 검색을 수행하고,
    임계값 이상의 Norm 후보를 score 내림차순으로 반환합니다.
    동일 normId가 여러 청크에서 탐지된 경우 최고 점수 항목만 유지합니다.

    Args:
        conn:      Neo4j 연결
        chunks:    문구 분할 결과 (원문 포함)
        threshold: 벡터 유사도 임계값 (기본 0.75)
        top_k:     청크당 최대 후보 수 (기본 10)

    Returns:
        [
          {
            "normId":       str,
            "summary":      str,
            "deonticType":  str,
            "severity":     str,
            "score":        float,
            "matchedChunk": str,   ← 어떤 청크에서 탐지됐는지
          },
          ...
        ]
    """
    # normId → 최고 점수 항목 유지용
    best: dict[str, dict] = {}

    for chunk in chunks:
        print(f"{chunk}")
        hits = search_norms_by_vector(conn, chunk, top_k=top_k)
        print(f"hits :  {hits}")
        for hit in hits:
            score = hit.get("score", 0.0)
            norm_id = hit.get("normId")
            if not norm_id or score < threshold:
                continue
            # 동일 normId: 더 높은 score의 청크로 교체
            if norm_id not in best or score > best[norm_id]["score"]:
                best[norm_id] = {
                    "normId": norm_id,
                    "summary": hit.get("summary", ""),
                    "deonticType": hit.get("deonticType", ""),
                    "severity": hit.get("severity", ""),
                    "score": score,
                    "matchedChunk": chunk,
                }

    # score 내림차순 정렬
    return sorted(best.values(), key=lambda x: x["score"], reverse=True)
