"""
광고 문구 컴플라이언스 체커 — 파이프라인 오케스트레이터

End-to-End 흐름 (LLM 합성 이전 단계까지):

  입력 광고 문구
       │
       ▼
  [1] 라우팅 (router)
       ├─ 조항 명시 (제N조)  → cypher_direct  : fact_search 병행
       └─ 일반 광고 문구     → vector_then_graph
       │
       ▼
  [2] 문구 분할 (segmenter)
       원문 전체 + 규칙 기반 청크 → Recall 극대화
       │
       ▼
  [3] 벡터 검색 (vector_retrieval)
       청크별 Top-K=10, threshold=0.75
       동일 normId 중복 제거 (최고 score 유지)
       │
       ▼
  [4] 그래프 확장 (graph_expansion)
       단일 Cypher → 조항·주체·상품·채널·제재 전체 확보
       │
       ▼
  반환: { adText, chunks, route, candidates, context, contextMd, auditTrail }
  ※ contextMd 를 LLM 프롬프트에 직접 삽입 가능한 형태로 제공

감사 추적(Audit Trail):
  입력 문구 원문 / 벡터 검색 Top-K + 점수 / Cypher 결과 / 타임스탬프
"""
import re
import datetime
from src.db_connection import Neo4jConnection
from src.compliance_search.segmenter import segment
from src.compliance_search.vector_retrieval import retrieve_candidate_norms, DEFAULT_THRESHOLD, DEFAULT_TOP_K
from src.compliance_search.graph_expansion import expand_compliance_context, format_context_for_llm

_ARTICLE_RE = re.compile(r"제\s*\d+\s*조")


def _route(text: str) -> str:
    """
    입력 문구의 유형을 판단해 처리 경로를 반환합니다.

    - "제N조" 패턴 포함 → "cypher_direct"  (명시적 조항 인용)
    - 그 외              → "vector_then_graph" (일반 광고 문구)
    """
    return "cypher_direct" if _ARTICLE_RE.search(text) else "vector_then_graph"


def check_compliance(
    conn: Neo4jConnection,
    ad_text: str,
    threshold: float = DEFAULT_THRESHOLD,
    top_k: int = DEFAULT_TOP_K,
) -> dict:
    """
    광고 문구를 입력받아 위반 가능 Norm 후보와 구조화 컨텍스트를 반환합니다.
    LLM 합성 이전 단계까지 처리하며, contextMd를 그대로 LLM 프롬프트에 삽입할 수 있습니다.

    Args:
        conn:      Neo4j 연결
        ad_text:   검사할 광고 문구
        threshold: 벡터 유사도 임계값 (기본 0.75)
        top_k:     청크당 최대 후보 수 (기본 10)

    Returns:
        {
          "adText":      str                  — 입력 원문
          "route":       str                  — "cypher_direct" | "vector_then_graph"
          "chunks":      list[str]            — 분할 청크 (원문 포함)
          "candidates":  list[dict]           — 벡터 검색 결과 (normId, score, matchedChunk, ...)
          "context":     list[dict]           — 그래프 확장 결과 (LLM 입력용 구조화 데이터)
          "contextMd":   str                  — LLM 프롬프트 삽입용 마크다운
          "auditTrail":  dict                 — 감사 추적 정보
        }
    """
    started_at = datetime.datetime.now().isoformat()
    audit: dict = {
        "startedAt": started_at,
        "adText": ad_text,
        "threshold": threshold,
        "topK": top_k,
        "steps": [],
    }

    # ── Step 1: 라우팅 ──────────────────────────────────────────────
    route = _route(ad_text)
    audit["steps"].append({"step": "routing", "route": route})

    # ── Step 2: 문구 분할 ────────────────────────────────────────────
    chunks = segment(ad_text)
    audit["steps"].append({
        "step": "segmentation",
        "chunkCount": len(chunks),
        "chunks": chunks,
    })

    # ── Step 3: 벡터 검색 → Norm 후보 추출 ───────────────────────────
    candidates = retrieve_candidate_norms(
        conn, chunks, threshold=threshold, top_k=top_k
    )
    audit["steps"].append({
        "step": "vectorSearch",
        "candidateCount": len(candidates),
        "candidates": [
            {
                "normId":       c["normId"],
                "score":        round(c["score"], 4),
                "severity":     c.get("severity", ""),
                "matchedChunk": c["matchedChunk"],
            }
            for c in candidates
        ],
    })

    # ── Step 4: 그래프 확장 ──────────────────────────────────────────
    norm_ids = [c["normId"] for c in candidates]
    context = expand_compliance_context(conn, norm_ids)

    audit["steps"].append({
        "step": "graphExpansion",
        "expandedNormCount": len(context),
    })

    # ── 결과 조합 ────────────────────────────────────────────────────
    audit["finishedAt"] = datetime.datetime.now().isoformat()
    context_md = format_context_for_llm(context, candidates)

    return {
        "adText":     ad_text,
        "route":      route,
        "chunks":     chunks,
        "candidates": candidates,
        "context":    context,
        "contextMd":  context_md,
        "auditTrail": audit,
    }
