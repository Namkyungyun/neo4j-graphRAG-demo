import os
from dotenv import load_dotenv
from openai import OpenAI
from src.db_connection import Neo4jConnection

load_dotenv()

EMBEDDING_MODEL = os.getenv("LLM_MODEL")

client = OpenAI(
    base_url=os.getenv("LLM_BASE_URL"),
    api_key=os.getenv("LLM_API_KEY"),
)


def get_embedding(text: str) -> list[float]:
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=text)
    return response.data[0].embedding


def add_embeddings_to_norms(conn: Neo4jConnection):
    # [1단계] 모든 Norm에 임베딩 생성·저장
    with conn.driver.session(database=conn.database) as s:
        norms = s.run(
            "MATCH (n:Norm) RETURN n.normId AS id, n.summary AS s, n.fullText AS f"
        ).data()
        print(f"임베딩 생성 대상: {len(norms)}개")

        for norm in norms:
            text = f"{norm['s']}. {norm['f']}"
            emb = (
                client.embeddings.create(model=EMBEDDING_MODEL, input=text)
                .data[0]
                .embedding
            )
            s.run(
                "MATCH (n:Norm {normId:$id}) SET n.embedding = $emb",
                id=norm["id"],
                emb=emb,
            )
        print("임베딩 저장 완료")

        # [2단계] 벡터 인덱스 생성
        s.run(
            """
            CREATE VECTOR INDEX norm_embedding IF NOT EXISTS
            FOR (n:Norm) ON (n.embedding)
            OPTIONS { indexConfig: {
              `vector.dimensions`: 1536,
              `vector.similarity_function`: 'cosine'
            }}
        """
        )
        print("벡터 인덱스 생성 완료")
