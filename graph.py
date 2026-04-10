"""
graph.py — LangGraph Orchestrator for MultiMind
Defines the state graph, connects all agent nodes, and handles
conditional routing (approve → done, reject → retry from Planner).
"""

from langgraph.graph import StateGraph, END
from memory import AgentState
from agents.planner  import planner_node
from agents.coder    import coder_node
from agents.tester   import tester_node
from agents.reviewer import reviewer_node


# ── Routing function ───────────────────────────────────────────────────────────

def route_after_review(state: AgentState) -> str:
    """
    Called after the Reviewer node.
    Returns the name of the next node to run.
    """
    if state.get("approved", False):
        return END           # done — exit the graph
    return "planner"         # retry — send back to the start


# ── Build the graph ───────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    # Register nodes
    graph.add_node("planner",  planner_node)
    graph.add_node("coder",    coder_node)
    graph.add_node("tester",   tester_node)
    graph.add_node("reviewer", reviewer_node)

    # Linear edges: planner → coder → tester → reviewer
    graph.add_edge("planner", "coder")
    graph.add_edge("coder",   "tester")
    graph.add_edge("tester",  "reviewer")

    # Conditional edge after reviewer: approve or retry
    graph.add_conditional_edges(
        "reviewer",
        route_after_review,
        {
            END:       END,
            "planner": "planner",
        }
    )

    # Entry point
    graph.set_entry_point("planner")

    return graph.compile()


# ── Main runner ───────────────────────────────────────────────────────────────

def run(buggy_code: str, error_description: str, file_name: str = "buggy.py") -> dict:
    """
    Run the full MultiMind pipeline on a buggy file.
    Returns the final state dict.
    """
    app = build_graph()

    initial_state: AgentState = {
        "buggy_code":        buggy_code,
        "error_description": error_description,
        "file_name":         file_name,
        "bug_location":      "",
        "bug_type":          "",
        "repair_plan":       "",
        "fixed_code":        "",
        "diff_summary":      "",
        "test_results":      "",
        "tests_passed":      False,
        "review_score":      0,
        "review_feedback":   "",
        "approved":          False,
        "iteration":         0,
        "messages":          [],
        "final_output":      "",
    }

    final_state = app.invoke(initial_state)
    return final_state


# ── CLI entry ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Usage: python graph.py <buggy_file.py> '<error description>'")
        sys.exit(1)

    file_path  = sys.argv[1]
    error_desc = sys.argv[2]

    with open(file_path) as f:
        code = f.read()

    result = run(code, error_desc, file_name=file_path)
    print("\n\n" + result.get("final_output", "No output generated."))