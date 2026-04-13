"""
그래프 확장 단계 — Cypher 트래버설

벡터 검색으로 얻은 Norm ID들을 진입점 삼아
한 번의 Cypher로 LLM 프롬프트에 필요한 모든 구조화 데이터를 확보합니다.

실제 스키마 관계:
  Provision -[EXPRESSES_NORM]→ Norm
  Norm      -[APPLIES_TO]→     Actor
  Norm      -[REGULATES]→      ProductType
  Norm      -[ON_CHANNEL]→     AdChannel
  Norm      -[PENALIZED_BY]→   Sanction
  Sanction  -[DEFINED_AT]→     Provision   (제재 근거 조항)
"""
from src.db_connection import Neo4jConnection


def expand_compliance_context(
    conn: Neo4jConnection,
    norm_ids: list[str],
) -> list[dict]:
    """
    Norm IDs → 조항·주체·상품·채널·제재 전체 확장 (단일 Cypher 왕복)

    Args:
        conn:     Neo4j 연결
        norm_ids: 벡터 검색에서 얻은 Norm ID 목록

    Returns:
        [
          {
            "normId":      str,
            "summary":     str,
            "fullText":    str,
            "deonticType": str,
            "severity":    str,
            "tags":        list[str],
            "citations":   list[str],   ← 근거 조항 provisionId (+ 제목)
            "actors":      list[str],
            "products":    list[str],
            "channels":    list[str],
            "sanctions":   list[{type, maxAmount, unit, basis}],
          },
          ...
        ]
    """
    if not norm_ids:
        return []

    query = """
        UNWIND $norm_ids AS normId
        MATCH (n:Norm {normId: normId})

        // 근거 조항: Provision -[EXPRESSES_NORM]→ Norm
        OPTIONAL MATCH (p:Provision)-[:EXPRESSES_NORM]->(n)

        // 적용 주체
        OPTIONAL MATCH (n)-[:APPLIES_TO]->(a:Actor)

        // 규율 상품 유형
        OPTIONAL MATCH (n)-[:REGULATES]->(prod:ProductType)

        // 광고 채널
        OPTIONAL MATCH (n)-[:ON_CHANNEL]->(ch:AdChannel)

        // 제재 및 제재 근거 조항
        OPTIONAL MATCH (n)-[:PENALIZED_BY]->(s:Sanction)
        OPTIONAL MATCH (s)-[:DEFINED_AT]->(sp:Provision)

        RETURN
            n.normId        AS normId,
            n.summary       AS summary,
            n.fullText      AS fullText,
            n.deonticType   AS deonticType,
            n.severity      AS severity,
            n.tags          AS tags,
            collect(DISTINCT
                p.provisionId + COALESCE(' ' + p.title, '')
            )               AS citations,
            collect(DISTINCT a.name)    AS actors,
            collect(DISTINCT prod.name) AS products,
            collect(DISTINCT ch.name)   AS channels,
            collect(DISTINCT {
                type:      s.type,
                maxAmount: s.maxAmount,
                unit:      s.unit,
                basis:     sp.provisionId
            })              AS sanctions
    """
    return conn.run_query(query, {"norm_ids": norm_ids})


def format_context_for_llm(
    context_rows: list[dict],
    candidates: list[dict],
) -> str:
    """
    그래프 확장 결과를 LLM 프롬프트용 마크다운 블록으로 변환합니다.
    벡터 검색 score와 matchedChunk를 함께 포함해 근거를 명확히 합니다.

    Args:
        context_rows: expand_compliance_context() 반환값
        candidates:   retrieve_candidate_norms() 반환값 (score, matchedChunk 포함)

    Returns:
        [검색된 규범] 마크다운 문자열
    """
    # normId → candidate 매핑 (score, matchedChunk 조회용)
    score_map = {c["normId"]: c for c in candidates}

    lines = ["[검색된 규범]\n"]
    for i, ctx in enumerate(context_rows, 1):
        norm_id = ctx.get("normId", "")
        candidate = score_map.get(norm_id, {})

        lines.append(f"## 규범 {i}: {norm_id}")
        lines.append(f"- 유사도 점수: {candidate.get('score', 'N/A'):.4f}" if candidate.get("score") else "")
        lines.append(f"- 탐지 문구: \"{candidate.get('matchedChunk', '')}\"")
        lines.append(f"- 요약: {ctx.get('summary', '')}")
        lines.append(f"- 전문: {ctx.get('fullText', '')}")
        lines.append(f"- 의무유형: {ctx.get('deonticType', '')}")
        lines.append(f"- 중대성: {ctx.get('severity', '')}")
        lines.append(f"- 태그: {', '.join(ctx.get('tags') or [])}")
        lines.append(f"- 근거 조항: {', '.join(ctx.get('citations') or [])}")
        lines.append(f"- 적용 대상: {', '.join(ctx.get('actors') or [])}")
        lines.append(f"- 규율 상품: {', '.join(ctx.get('products') or [])}")
        lines.append(f"- 채널: {', '.join(ctx.get('channels') or [])}")

        sanctions = [s for s in (ctx.get("sanctions") or []) if s.get("type")]
        if sanctions:
            lines.append("- 제재:")
            for s in sanctions:
                amount = s.get("maxAmount", "")
                unit = s.get("unit", "")
                basis = s.get("basis", "")
                lines.append(f"    · {s.get('type', '')}: {amount} {unit} (근거: {basis})")

        lines.append("")

    return "\n".join(line for line in lines if line is not None)
