"""
패턴 2 - 1단계: 벡터 검색
Neo4j Vector Index(norm_embedding)를 사용해 자연어 질문에서 후보 Norm을 반환합니다.
"""

from src.db_connection import Neo4jConnection
from src.generate_embedding import get_embedding


def search_norms_by_vector(
    conn: Neo4jConnection, query_text: str, top_k: int = 5
) -> list[dict]:
    """자연어 질문 → 임베딩 → Neo4j Vector Index 조회 → 후보 Norm IDs 반환"""
    query_embedding = get_embedding(query_text)
    query = """
        CALL db.index.vector.queryNodes('norm_embedding', $top_k, $embedding)
        YIELD node AS n, score
        RETURN n.normId AS normId,
               n.summary AS summary,
               n.deonticType AS deonticType,
               n.severity AS severity,
               score
        ORDER BY score DESC
    """
    return conn.run_query(query, {"embedding": query_embedding, "top_k": top_k})
