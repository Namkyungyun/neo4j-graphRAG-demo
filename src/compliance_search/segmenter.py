"""
문구 분할 (Clause Segmentation) — 규칙 기반

광고 문구에는 여러 위반 요소가 한 문장에 섞인 경우가 많습니다.
예) "하루 1,000원으로 평생 보장! 가입 즉시 100% 지급!"
    → (a) 보험료 일 단위 표시  +  (b) 면책사항 누락 보장 오인  +  (c) 면책기간 미고지

전략: 원문 전체 임베딩 + 분할 청크 임베딩을 병렬 검색 → Recall 극대화
"""

import re

# 분할 기준: 문장부호(,!?。) · 접속사(그리고/또한/또는/및/하지만/그러나)
_SPLIT_PATTERN = re.compile(
    r"(?<!\d),(?!\d)\s*|[!?。]\s*|(?:그리고|또한|또는|및|하지만|그러나)\s+"
)

# 의미가 없는 너무 짧은 조각 제거 기준 (글자 수)
_MIN_CHUNK_LEN = 5


def segment(text: str) -> list[str]:
    """
    광고 문구를 의미 단위 청크로 분할합니다.
    원문 전체를 첫 번째 항목으로 포함해 Recall을 극대화합니다.

    Args:
        text: 입력 광고 문구

    Returns:
        [원문, 청크1, 청크2, ...] — 중복 제거, 짧은 조각 필터링 후
    """
    parts = [p.strip() for p in _SPLIT_PATTERN.split(text)]
    parts = [p for p in parts if len(p) >= _MIN_CHUNK_LEN]

    # 원문 전체를 첫 항목으로, 이후 분할 청크 추가
    chunks = [text] + [p for p in parts if p != text]

    # 중복 제거 (삽입 순서 유지)
    seen: set[str] = set()
    unique: list[str] = []
    for c in chunks:
        if c not in seen:
            seen.add(c)
            unique.append(c)

    return unique
