from langgraph.graph import END, START, StateGraph

from app.nodes import execute_sql, generate_sql, rewrite_question, validate_generated_sql
from app.schemas import State


def build_graph():
    builder = StateGraph(State)
    builder.add_node("rewrite_question", rewrite_question)
    builder.add_node("generate_sql", generate_sql)
    builder.add_node("validate_sql", validate_generated_sql)
    builder.add_node("execute_sql", execute_sql)

    builder.add_edge(START, "rewrite_question")
    builder.add_edge("rewrite_question", "generate_sql")
    builder.add_edge("generate_sql", "validate_sql")
    builder.add_edge("validate_sql", "execute_sql")
    builder.add_edge("execute_sql", END)
    return builder.compile()


graph = build_graph()
