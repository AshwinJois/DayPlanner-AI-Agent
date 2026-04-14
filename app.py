# app.py
from langchain_core.messages import HumanMessage
from config import llm_with_tools, llm, tool_node
from state import DayPlannerState, RouteDecision
from langgraph.types import interrupt


def _run_react_loop(prompt: str, state: DayPlannerState):
    """
    Core ReAct loop. Yields structured events:
      {"type": "status", "message": str}         — intermediate step
      {"type": "result", "plan": str, "messages": list}  — final answer
    """
    messages = list(state["messages"]) + [HumanMessage(content=prompt)]
    iteration = 0

    while True:
        iteration += 1
        yield {"type": "status", "step": "think", "message": f"Thinking… (step {iteration})"}

        response = llm_with_tools.invoke(messages)
        messages.append(response)

        # ── emit token usage from this LLM call ──────────────────────
        usage = getattr(response, "usage_metadata", None)
        if usage:
            yield {
                "type": "token_usage",
                "prompt_tokens": usage.get("input_tokens", 0),
                "completion_tokens": usage.get("output_tokens", 0),
            }

        if not response.tool_calls:
            yield {"type": "status", "step": "done", "message": "Composing final response…"}
            yield {"type": "result", "plan": response.content, "messages": messages}
            return

        tool_names = [tc["name"] for tc in response.tool_calls]
        yield {
            "type": "status",
            "step": "tool",
            "message": f"Calling tool(s): {', '.join(f'`{n}`' for n in tool_names)}",
            "tools": tool_names,
        }

        tool_result = tool_node.invoke({"messages": [response]})
        messages.extend(tool_result["messages"])

        yield {"type": "status", "step": "observe", "message": "Observing tool results…"}


# ── Node 1: Generate plan ────────────────────────────────────────────────────

def generate_plan(state: DayPlannerState):
    user_input = state.get("input", "")

    if "minutes" not in user_input.lower() and "hours" not in user_input.lower():
        info = interrupt({
            "message": "To help you plan, I need your available time (in minutes or hours).",
            "current_input": user_input,
        })
        return {"input": f"{user_input} {info}"}

    memory_block = state.get("user_memory", "")
    memory_section = f"\n\nUser Profile:\n{memory_block}" if memory_block else ""

    prompt = (
        f"User Request: {state['input']}."
        f"{memory_section}\n\n"
        "Suggest tasks and create a plan, use tools if needed to get real-world information.\n"
        "Use the user's city for the weather check. Respect their activity preferences and working hours.\n"
        "Always use 'get_weather' to check the specific weather conditions in the city."
    )

    final_result = None
    for event in _run_react_loop(prompt, state):
        if event["type"] == "result":
            final_result = event

    return {"plan": final_result["plan"], "messages": final_result["messages"]}


# ── Node 2: Human feedback (interrupt) ──────────────────────────────────────

def human_feedback(state: DayPlannerState):
    feedback = interrupt({
        "plan": state["plan"],
        "message": "Do you want to adjust this plan?",
    })
    return {"feedback": feedback if feedback else None}


# ── Node 3: Adjust plan ──────────────────────────────────────────────────────

def adjust_plan(state: DayPlannerState):
    memory_block = state.get("user_memory", "")
    memory_section = f"\n\nUser Profile:\n{memory_block}" if memory_block else ""

    prompt = (
        f"Original Plan: {state['plan']}\n"
        f"User Feedback: {state['feedback']}\n"
        f"{memory_section}\n\n"
        "Use your tools if needed, then adjust the plan accordingly.\n"
        "Respect the user's preferences and working hours when adjusting.\n"
        "Always use 'get_weather' to check the specific weather conditions in the city."
    )

    final_result = None
    for event in _run_react_loop(prompt, state):
        if event["type"] == "result":
            final_result = event

    return {"plan": final_result["plan"], "messages": final_result["messages"]}


# ── Router helpers ───────────────────────────────────────────────────────────

def smart_router(state: DayPlannerState):
    feedback = state.get("feedback", "").strip()
    if not feedback:
        _maybe_save_and_learn(state)
        return "end"

    structured_llm = llm.with_structured_output(RouteDecision)
    prompt = (
        f"Analyze the user's feedback regarding their daily plan.\n"
        f"Current Plan: {state['plan']}\n"
        f"User Feedback: {feedback}\n\n"
        "Does the user want to change the plan, or are they done/satisfied?"
    )
    decision = structured_llm.invoke(prompt)

    if decision.next_step == "end":
        _maybe_save_and_learn(state)

    return decision.next_step


def _maybe_save_and_learn(state: DayPlannerState):
    """Saves the final plan and updates learned preferences. No-op if no user_id."""
    user_id = state.get("user_id")
    user_name = state.get("user_name", "User")

    if not user_id or not state.get("plan"):
        return

    from db.postgres import save_plan
    from learning import update_learned_preferences

    saved = save_plan(
        user_id=user_id,
        input_request=state.get("input", ""),
        final_plan=state["plan"],
    )
    update_learned_preferences(
        user_id=user_id,
        user_name=user_name,
        new_plan_id=str(saved["id"]),
        new_plan_input=state.get("input", ""),
        new_plan_text=state["plan"],
    )

def check_info_completeness(state: DayPlannerState):
    if state.get("plan"):
        return "feedback"
    return "plan"


# ── Public streaming helper (used by Streamlit) ──────────────────────────────

def stream_react_loop(prompt: str, state: DayPlannerState):
    """
    Public-facing generator for Streamlit to consume.
    Yields status dicts, then a final result dict.
    """
    yield from _run_react_loop(prompt, state)