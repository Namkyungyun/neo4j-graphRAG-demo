import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()


class Neo4jConnection:
    def __init__(self):
        self.driver = GraphDatabase.driver(
            os.getenv("NEO4J_URI"),
            auth=(os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD")),
        )
        self.database = os.getenv("NEO4J_DATABASE")

    def close(self):
        self.driver.close()

    def verify_connection(self):
        self.driver.verify_connectivity()
        print("Neo4j 연결 성공")

    def run_query(self, query: str, params: dict = None):
        with self.driver.session(database=self.database) as session:
            result = session.run(query, params or {})
            return [record.data() for record in result]
