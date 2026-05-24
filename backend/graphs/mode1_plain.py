from typing import TypedDict, List, Dict, Any
from langgraph.graph import StateGraph, END
from tools.llm import stream_llm

class Mode1State(TypedDict):
    messages: List[Dict[str, str]]
    response: str

def llm_node(state: Mode1State):
    """Simple LLM node that streams response."""
    messages = state["messages"]
    
    # Build response by streaming
    response_text = ""
    for token in stream_llm(messages):
        response_text += token
    
    return {"response": response_text}

# Build graph
builder = StateGraph(Mode1State)
builder.add_node("llm", llm_node)
builder.set_entry_point("llm")
builder.add_edge("llm", END)

mode1_graph = builder.compile()
