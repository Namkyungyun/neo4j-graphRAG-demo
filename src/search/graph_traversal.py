"""
패턴 2 - 2단계: 그래프 트래버설
벡터 검색으로 찾은 Norm ID를 진입점으로 삼아
조항 경로·주체·상품·채널·제재를 결정론적으로 확장합니다.
"""
from src.db_connection import Neo4jConnection


def expand_norm_context(conn: Neo4jConnection, norm_ids: list[str]) -> list[dict]:
    """Norm IDs → 조항·주체·상품·채널·제재 확장 (5-OPTIONAL MATCH)"""
    query = """
        UNWIND $norm_ids AS normId
        MATCH (n:Norm {normId: normId})
        OPTIONAL MATCH (p:Provision)-[:EXPRESSES_NORM]->(n)
        OPTIONAL MATCH (n)-[:APPLIES_TO]->(a:Actor)
        OPTIONAL MATCH (n)-[:REGULATES]->(prod:ProductType)
        OPTIONAL MATCH (n)-[:ON_CHANNEL]->(ch:AdChannel)
        OPTIONAL MATCH (n)-[:PENALIZED_BY]->(s:Sanction)
        RETURN
            n.normId      AS normId,
            n.summary     AS summary,
            n.fullText    AS fullText,
            n.deonticType AS deonticType,
            n.severity    AS severity,
            collect(DISTINCT p.provisionId + ' ' + coalesce(p.title, '')) AS provisions,
            collect(DISTINCT a.name)    AS actors,
            collect(DISTINCT prod.name) AS products,
            collect(DISTINCT ch.name)   AS channels,
            collect(DISTINCT {
                type:   s.type,
                amount: s.maxAmount,
                basis:  s.legalBasis
            }) AS sanctions
    """
    return conn.run_query(query, {"norm_ids": norm_ids})


def format_context_as_markdown(contexts: list[dict]) -> str:
    """그래프 컨텍스트를 LLM 프롬프트용 마크다운 표 형식으로 변환 (패턴 5)"""
    lines = ["[검색된 규범]\n"]
    for i, ctx in enumerate(contexts, 1):
        lines.append(f"규범 {i}: {ctx.get('normId', '')}")
        lines.append(f"  요약: {ctx.get('summary', '')}")
        lines.append(f"  의무유형: {ctx.get('deonticType', '')}")
        lines.append(f"  중대성: {ctx.get('severity', '')}")
        lines.append(f"  근거 조항: {', '.join(ctx.get('provisions', []))}")
        lines.append(f"  적용 대상: {', '.join(ctx.get('actors', []))}")
        lines.append(f"  규율 상품: {', '.join(ctx.get('products', []))}")
        lines.append(f"  채널: {', '.join(ctx.get('channels', []))}")

        sanctions = ctx.get("sanctions", [])
        if sanctions:
            lines.append("  제재:")
            for s in sanctions:
                lines.append(f"    - {s.get('type', '')}: {s.get('amount', '')} ({s.get('basis', '')})")
        lines.append("")
    return "\n".join(lines)
