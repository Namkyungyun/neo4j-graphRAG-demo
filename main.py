from src.db_connection import Neo4jConnection
from src.generate_embedding import add_embeddings_to_norms
from src.search import route_search, print_results, aggregate_search
from src.compliance_search import check_compliance


def search_fact(conn: Neo4jConnection, question: str):
    """
    사실 조회 — '제N조' 패턴이 포함된 질문에 대해 Provision을 직접 조회합니다.
    예: "제22조 제4항 제1호 다목이 뭐죠?"
    """
    print(f"\n[사실 조회] {question}")
    result = route_search(conn, question)
    print_results(result["results"])


def search_concept(conn: Neo4jConnection, question: str, top_k: int = 5):
    """
    개념 검색 — 자연어 질문을 임베딩해 유사 Norm을 찾고 그래프로 맥락을 확장합니다.
    예: "보험료를 일 단위로 표시하면?"
    """
    print(f"\n[개념 검색] {question}")
    result = route_search(conn, question, top_k=top_k)
    if result["context_md"]:
        print(result["context_md"])
    else:
        print_results(result["results"])


def search_situation(conn: Neo4jConnection, question: str, top_k: int = 5):
    """
    상황 판단 — 구체적 행위 묘사를 분석해 위반 가능 Norm과 제재를 반환합니다.
    예: "설계사가 SNS에 보험료를 일 단위로 광고했음"
    """
    print(f"\n[상황 판단] {question}")
    result = route_search(conn, question, top_k=top_k)
    if result["context_md"]:
        print(result["context_md"])
    else:
        print_results(result["results"])


def search_aggregate(conn: Neo4jConnection, question: str):
    """
    집계 질의 — 자연어 질문을 route_search로 분류한 뒤 Cypher 집계로 응답합니다.
    질문 키워드(제재 유형·Norm 태그)를 자동 추출해 필터링합니다.
    예: "광고 위반 과태료 종류 수"
    """
    print(f"\n[집계 질의] {question}")
    result = route_search(conn, question)
    print_results(result["results"])


def search_direct_aggregate(conn: Neo4jConnection, cypher: str, label: str):
    """
    직접 집계 — raw Cypher를 aggregate_search에 전달해 실행합니다.
    route_search 라우팅 없이 Cypher를 직접 지정할 때 사용합니다.
    예: 광고 위반 관련 제재의 상세 정보 조회
    """
    print(f"\n[직접 집계] {label}")
    results = aggregate_search(conn, cypher)
    print_results(results)


def check_ad_compliance(conn: Neo4jConnection, ad_text: str):
    """
    광고 문구 컴플라이언스 체커 — LLM 합성 이전 단계까지 실행합니다.

    파이프라인:
      문구 분할 → 벡터 검색(Top-10, 임계값 0.75) → 그래프 확장
    출력:
      라우팅 경로 / 탐지된 Norm 후보 / 구조화 컨텍스트 / 감사 추적 요약
    """
    print(f"\n{'='*60}")
    print(f"[컴플라이언스 체크] {ad_text}")
    print("=" * 60)

    result = check_compliance(conn, ad_text)

    # ── 라우팅 & 분할 ─────────────────────────────────────────────
    print(f"\n[라우팅]  {result['route']}")
    print(f"[분할 청크] {result['chunks']}")

    # ── 벡터 검색 결과 ────────────────────────────────────────────
    candidates = result["candidates"]
    print(f"\n[Norm 후보] {len(candidates)}건 탐지 (threshold=0.75)")
    for c in candidates:
        print(
            f"  · {c['normId']}  score={c['score']:.4f}"
            f"  severity={c.get('severity', '-')}"
            f"  | 탐지 문구: \"{c['matchedChunk']}\""
        )

    # ── 그래프 확장 컨텍스트 (LLM 입력용) ─────────────────────────
    print(f"\n{result['contextMd']}")

    # ── 감사 추적 요약 ────────────────────────────────────────────
    trail = result["auditTrail"]
    print(f"[감사] 시작={trail['startedAt']}  완료={trail['finishedAt']}")


def main():
    conn = Neo4jConnection()
    conn.verify_connection()

    # Norm 임베딩 생성 및 벡터 인덱스 구축 (최초 1회)
    # add_embeddings_to_norms(conn)

    # 사실 조회
    # search_fact(conn, "제22조가 뭐죠?")
    # search_fact(conn, "제22조 제4항이 뭐죠?")
    # search_fact(conn, "제22조 제4항 제1호가 뭐죠?")
    # search_fact(conn, "제22조 제4항 제1호 다목이 뭐죠?")
    # search_fact(conn, "제22조 제4항 제1호 다목 위반 시 과태료 한도?")

    # 개념 검색
    # search_concept(conn, "보험료를 일 단위로 표시하면 어떤 규정에 위반되나요?")

    # 상황 판단
    # search_situation(conn, "설계사가 SNS에 보험료를 일 단위로 광고했음")

    # 집계 질의 (자연어 → route_search → count_sanctions_by_type)
    # search_aggregate(conn, "광고 위반 과태료 종류 수")

    # 직접 집계 (raw Cypher → aggregate_search)
    # search_direct_aggregate(
    #     conn,
    #     cypher="""
    #         MATCH (s:Sanction)<-[:PENALIZED_BY]-(n:Norm)
    #         WHERE '광고' IN n.tags
    #         RETURN
    #             s.type       AS sanctionType,
    #             s.maxAmount  AS maxAmount,
    #             s.legalBasis AS legalBasis
    #         ORDER BY s.type
    #     """,
    #     label="광고 위반 관련 제재 상세 목록",
    # )

    # 광고 문구 컴플라이언스 체크 (LLM 합성 이전 단계)
    # check_ad_compliance(conn, "하루 1,000원으로 평생 보장! 가입 즉시 100% 지급!")

    conn.close()


if __name__ == "__main__":
    main()
