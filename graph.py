# graph.py

import streamlit as st
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, END
from app import generate_plan, human_feedback, adjust_plan, check_info_completeness, smart_router
from state import DayPlannerState

builder = StateGraph(DayPlannerState)
builder.add_node("plan", generate_plan)
builder.add_node("feedback", human_feedback)
builder.add_node("adjust", adjust_plan)
builder.set_entry_point("plan")
#builder.add_edge("plan", "feedback")
builder.add_conditional_edges(
    "plan",
    check_info_completeness,
    {
        "feedback": "feedback",
        "plan": "plan" # Loops back to re-run the node with new 'input'
    }
)

builder.add_conditional_edges(
    "feedback", # After the feedback interrupt node
    smart_router,
    {
        "adjust": "adjust",
        "end": END
    }
)

builder.add_edge("adjust", "feedback")
checkpointer = MemorySaver()
graph = builder.compile(checkpointer=checkpointer)

def run_graph(input_data, config):
    return graph.invoke(input_data, config=config)