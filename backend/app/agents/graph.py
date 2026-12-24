# backend/app/agents/graph.py
"""
Lexa's reading pipeline.

    understand ─► detect ─► verify ─┬─► assess ─┬─► finalize
                                    └─► gaps  ──┘

Only three stages call a model (understand, detect, assess/gaps). Parsing,
segmentation, evidence verification, de-duplication and scoring are plain
code: cheaper, deterministic and testable. More agents would not make the
analysis more reliable; independent verification does.
"""
from langgraph.graph import END, StateGraph

from app.agents.nodes.assess import assess_node
from app.agents.nodes.detect import detect_node
from app.agents.nodes.finalize import finalize_node
from app.agents.nodes.gaps import gaps_node
from app.agents.nodes.understand import understand_node
from app.agents.nodes.verify import verify_node
from app.agents.state import AgentState


def compile_workflow():
    g = StateGraph(AgentState)
    g.add_node("understand", understand_node)
    g.add_node("detect", detect_node)
    g.add_node("verify", verify_node)
    g.add_node("assess", assess_node)
    g.add_node("gaps", gaps_node)
    g.add_node("finalize", finalize_node)

    g.set_entry_point("understand")
    g.add_edge("understand", "detect")
    g.add_edge("detect", "verify")
    g.add_edge("verify", "assess")
    g.add_edge("verify", "gaps")
    g.add_edge(["assess", "gaps"], "finalize")
    g.add_edge("finalize", END)
    return g.compile()


lexa_brain = compile_workflow()
