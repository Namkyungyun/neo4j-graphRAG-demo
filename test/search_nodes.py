import os
from dotenv import load_dotenv
from neo4j import GraphDatabase, RoutingControl

load_dotenv()
URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))
DATABASE = os.getenv("NEO4J_DATABASE")


def fetch_all_nodes(driver, limit=25):
    records, summary, keys = driver.execute_query(
        "MATCH (n) RETURN n LIMIT $limit",
        limit=limit,
        database_=DATABASE,
        routing_=RoutingControl.READ,
    )
    for r in records:
        node = r["n"]
        print(f"Labels={list(node.labels)}, Props={dict(node)}")


def search_by_label(driver, label, prop, value):
    query = f"MATCH (n:{label}) WHERE n.{prop} = $value RETURN n"
    records, _, _ = driver.execute_query(
        query,
        value=value,
        database_="neo4j",
        routing_=RoutingControl.READ,
    )
    return [dict(r["n"]) for r in records]


with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print("== 전체 노드 ==")
    fetch_all_nodes(driver)
    # 예: Person 라벨에서 name='Alice' 검색
    # print(search_by_label(driver, "Person", "name", "Alice"))
