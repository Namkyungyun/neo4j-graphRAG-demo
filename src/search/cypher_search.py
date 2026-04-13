"""
패턴 3 / 패턴 4 (사실 조회·집계 질의):
조/항/호/목 계층 탐색 또는 집계 쿼리를 Cypher로 수행합니다.

provisionId 형식: "{docId}-{num}"  예) "FCPA-22"
계층 관계: LegalDocument -[HAS_PROVISION]-> Article
                         -[HAS_SUB_PROVISION]-> Paragraph
                         -[HAS_SUB_PROVISION]-> Item
                         -[HAS_SUB_PROVISION]-> SubItem
Norm 연결: Provision -[EXPRESSES_NORM]-> Norm
"""

from src.db_connection import Neo4jConnection

DOC_ID = "FCPA"


def fact_search_by_provision(conn: Neo4jConnection, provision_ref: dict) -> list[dict]:
    """
    사실 조회: provisionId 규칙({docId}-{조}[-{항}[-{호}[-{목}]]]) 에 따라
    ID를 동적으로 조합한 뒤 Provision을 직접 조회합니다.

    provision_ref = {
        "article_num":  "22",   # 필수 — 제22조
        "para_num":     "4",    # 선택 — 제4항
        "item_num":     "1",    # 선택 — 제1호
        "subitem_num":  "다",   # 선택 — 다목
    }

    예시 조합:
      제22조              → FCPA-22
      제22조 제4항        → FCPA-22-4
      제22조 제4항 제1호  → FCPA-22-4-1
      제22조 제4항 제1호 다목 → FCPA-22-4-1-다
    """
    query = """
        // LegalDocument의 docId를 기반으로 provisionId 조합
        WITH
            $doc_id + '-' + $article_num AS articleId,
            CASE
                WHEN $para_num IS NOT NULL
                THEN $doc_id + '-' + $article_num + '-' + $para_num
                ELSE NULL
            END AS paraId,
            CASE
                WHEN $para_num IS NOT NULL AND $item_num IS NOT NULL
                THEN $doc_id + '-' + $article_num + '-' + $para_num + '-' + $item_num
                ELSE NULL
            END AS itemId,
            CASE
                WHEN $para_num IS NOT NULL AND $item_num IS NOT NULL AND $subitem_num IS NOT NULL
                THEN $doc_id + '-' + $article_num + '-' + $para_num + '-' + $item_num + '-' + $subitem_num
                ELSE NULL
            END AS subitemId

        OPTIONAL MATCH (article:Provision {provisionId: articleId})
        OPTIONAL MATCH (para:Provision {provisionId: paraId})
        OPTIONAL MATCH (item:Provision {provisionId: itemId})
        OPTIONAL MATCH (subitem:Provision {provisionId: subitemId})

        WITH
            article,
            para,
            item,
            subitem,
            CASE
                WHEN subitem IS NOT NULL THEN subitem
                WHEN item IS NOT NULL THEN item
                WHEN para IS NOT NULL THEN para
                ELSE article
            END AS targetProvision

        OPTIONAL MATCH (targetProvision)-[:EXPRESSES_NORM]->(n:Norm)
        OPTIONAL MATCH (n)-[:PENALIZED_BY]->(s:Sanction)

        RETURN
            article.number              AS article_num,
            article.title               AS article_title,
            para.number                 AS para_num,
            para.fullText               AS para_fullText,
            item.number                 AS item_num,
            item.fullText               AS item_fullText,
            subitem.number              AS subitem_num,
            subitem.fullText            AS subitem_fullText,
            targetProvision.provisionId AS norm_target_provisionId,
            collect(DISTINCT n.normId)  AS relatedNorms,
            collect(DISTINCT {
                type:      s.type,
                maxAmount: s.maxAmount,
                unit:      s.unit,
                basis:     s.legalBasis
            })                          AS sanctions
    """
    # query = """
    #     // LegalDocument의 docId를 기반으로 provisionId 조합
    #     MATCH (doc:LegalDocument)
    #     WITH doc.docId AS docId

    #     WITH docId + '-' + $article_num
    #          + CASE WHEN $para_num    IS NOT NULL THEN '-' + $para_num    ELSE '' END
    #          + CASE WHEN $item_num    IS NOT NULL THEN '-' + $item_num    ELSE '' END
    #          + CASE WHEN $subitem_num IS NOT NULL THEN '-' + $subitem_num ELSE '' END
    #          AS targetId

    #     MATCH (p:Provision {provisionId: targetId})
    #     OPTIONAL MATCH (p)-[:EXPRESSES_NORM]->(n:Norm)

    #     RETURN
    #         p.provisionId              AS provisionId,
    #         p.num                      AS num,
    #         p.level                    AS level,
    #         p.title                    AS title,
    #         p.fullText                 AS fullText,
    #         collect(DISTINCT n.normId) AS relatedNorms
    # """
    params = {
        "doc_id": DOC_ID,
        "article_num": provision_ref.get("article_num"),
        "para_num": provision_ref.get("para_num"),
        "item_num": provision_ref.get("item_num"),
        "subitem_num": provision_ref.get("subitem_num"),
    }
    return conn.run_query(query, params)


def aggregate_search(
    conn: Neo4jConnection, cypher: str, params: dict = None
) -> list[dict]:
    """집계 질의: 외부에서 전달된 집계 Cypher를 실행 (read-only 용도)"""
    return conn.run_query(cypher, params or {})


# 질문에서 추출 가능한 제재 유형 키워드
_SANCTION_TYPE_KEYWORDS = ["과태료", "과징금", "업무정지", "징계"]
# 질문에서 추출 가능한 Norm 태그 키워드
_NORM_TAG_KEYWORDS = ["광고", "보장성", "투자성", "대출성", "예금성", "공통"]


def count_sanctions_by_type(conn: Neo4jConnection, question: str = "") -> list[dict]:
    """
    집계 질의: 질문에 포함된 키워드(제재 유형·Norm 태그)를 추출해
    조건에 맞는 제재 유형별 Norm 건수를 반환합니다.

    예) "광고 위반 과태료 종류 수"
        → sanction_type="과태료", tag="광고" 로 필터링
    """
    sanction_type = next(
        (kw for kw in _SANCTION_TYPE_KEYWORDS if kw in question), None
    )
    tag = next(
        (kw for kw in _NORM_TAG_KEYWORDS if kw in question), None
    )

    query = """
        MATCH (s:Sanction)<-[:PENALIZED_BY]-(n:Norm)
        WHERE ($sanction_type IS NULL OR s.type CONTAINS $sanction_type)
          AND ($tag           IS NULL OR $tag IN n.tags)
        RETURN s.type AS sanctionType, count(DISTINCT n) AS normCount
        ORDER BY normCount DESC
    """
    return conn.run_query(query, {"sanction_type": sanction_type, "tag": tag})
