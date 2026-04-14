# streamlit_app.py
import streamlit as st
import uuid
from langgraph.types import Command
from graph import graph
from db.postgres import init_db, user_memory_prompt

# ── Page config ─────────────────────────────────────────────────────────────
st.set_page_config(page_title="DayPlanner AI", page_icon="🗓️", layout="centered")
init_db()  # ensure tables exist

st.markdown("""
<style>
/* ── ReAct step pills ── */
.react-step {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 12px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 500;
    margin: 3px 0;
    border: 1px solid transparent;
}
.step-think  { background: #eff6ff; color: #2563eb; border-color: #bfdbfe; }
.step-tool   { background: #fefce8; color: #92400e; border-color: #fde68a; }
.step-observe{ background: #f0fdf4; color: #166534; border-color: #bbf7d0; }
.step-done   { background: #faf5ff; color: #7c3aed; border-color: #ddd6fe; }

/* ── Streaming text container ── */
.streaming-box {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 14px 18px;
    min-height: 48px;
    font-size: 0.9rem;
    line-height: 1.6;
    white-space: pre-wrap;
}

/* ── Step log inside expander ── */
.step-log {
    font-family: 'Courier New', monospace;
    font-size: 0.76rem;
    color: #475569;
    padding: 4px 0;
}
</style>
""", unsafe_allow_html=True)

# ── Session state init ────────────────────────────────────────────────────────
for key, default in {
    "thread_id": str(uuid.uuid4()),
    "chat_history": [],
    "waiting_for_interrupt": False,
    "last_interrupt_type": None,   # "missing_info" | "plan_feedback"
    "active_user": None,           # loaded from Postgres on profile page
    "token_usage": {"prompt": 0, "completion": 0},
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

# Use the user's UUID as the thread_id so their LangGraph checkpoint
# persists across sessions (same user = same thread = memory continuity).
_thread = (
    str(st.session_state.active_user["id"])
    if st.session_state.active_user
    else st.session_state.thread_id
)
config = {"configurable": {"thread_id": _thread}}

# ── Tool display metadata ─────────────────────────────────────────────────────

TOOL_META = {
    "get_weather":    ("🌤️", "Checking weather conditions"),
    "suggest_tasks":  ("📝", "Suggesting tasks"),
    "estimate_time":  ("⏱️", "Estimating task duration"),
    "tavily_search":  ("🔍", "Searching the web (Tavily)"),
    "search_tool":    ("🔍", "Searching the web"),
}

def _tool_label(tool_name: str) -> tuple[str, str]:
    """Returns (icon, description) for a tool name."""
    return TOOL_META.get(tool_name, ("🔧", f"Calling `{tool_name}`"))

# ── Core streaming function ───────────────────────────────────────────────────

def run_and_stream(input_data_or_command):
    """
    Streams the graph using BOTH stream modes simultaneously:
      - "messages" → catches LLM chunks in real-time, including tool_call_chunks
                     the moment the LLM decides to call a tool (before execution)
      - "updates"  → catches node-level state changes for interrupt detection
                     and final plan extraction

    Inside st.status(), each ReAct step is written live as it happens:
      🧠 Thinking…      (LLM is reasoning)
      🌤️ get_weather    (tool call chunk detected — fires BEFORE tool runs)
      👁️ Got result     (ToolMessage received — tool finished)
      ✍️ Writing plan…  (final LLM response, no tool calls)

    Returns the last "updates" event for handle_result() to process.
    """
    last_update_event = {}
    # Track which tools we've already announced to avoid duplicate pills
    announced_tools: set[str] = set()
    # Track current "thinking" iteration for labeling
    think_count = 0

    with st.status("🧠 DayPlanner AI is working…", expanded=True) as status_box:

        for stream_mode, event in graph.stream(
            input_data_or_command,
            config=config,
            stream_mode=["messages", "updates"],  # dual mode — the key change
        ):

            # ── UPDATES mode: node-level state deltas ─────────────────────
            if stream_mode == "updates":
                last_update_event = event

                if "__interrupt__" in event:
                    status_box.update(label="⏸️ Waiting for your input…", state="running")
                    return event

                for node_name, node_output in event.items():
                    if node_name.startswith("__"):
                        continue
                    if isinstance(node_output, dict) and "plan" in node_output:
                        st.write("✅ Plan complete")
                        status_box.update(label="✅ Done!", state="complete", expanded=False)

            # ── MESSAGES mode: token-level chunks ─────────────────────────
            elif stream_mode == "messages":
                chunk, metadata = event  # (BaseMessageChunk, {"langgraph_node": ..., ...})
                node = metadata.get("langgraph_node", "")

                # Only surface messages from our agent nodes, not tool executor
                if node not in ("plan", "adjust"):
                    continue

                chunk_type = type(chunk).__name__  # "AIMessageChunk" | "ToolMessageChunk" etc.

                # ── Tool call decided by LLM (fires BEFORE tool executes) ──
                # AIMessageChunk carries tool_call_chunks when the LLM is
                # mid-stream deciding which tool to call.
                if chunk_type == "AIMessageChunk" and getattr(chunk, "tool_call_chunks", None):
                    for tc_chunk in chunk.tool_call_chunks:
                        tool_name = tc_chunk.get("name", "")
                        if tool_name and tool_name not in announced_tools:
                            announced_tools.add(tool_name)
                            icon, desc = _tool_label(tool_name)
                            st.write(f"{icon} **{desc}** (`{tool_name}`)")
                            status_box.update(label=f"{icon} Running {tool_name}…", state="running")

                # ── Tool result received (tool finished executing) ─────────
                elif chunk_type == "ToolMessageChunk":
                    tool_name = getattr(chunk, "name", "tool")
                    icon, desc = _tool_label(tool_name)
                    st.write(f"👁️ Got result from `{tool_name}`")
                    status_box.update(label="🧠 Thinking…", state="running")
                    # Reset announced tools so next think iteration starts fresh
                    announced_tools.clear()
                    think_count += 1

                # ── LLM thinking (pure text chunk, no tool calls) ──────────
                elif chunk_type == "AIMessageChunk":
                    # ── Final chunk carries usage_metadata ────────────────────────
                    usage = getattr(chunk, "usage_metadata", None)
                    if usage:
                        st.session_state.token_usage["prompt"] += usage.get("input_tokens", 0)
                        st.session_state.token_usage["completion"] += usage.get("output_tokens", 0)
                    # ──────────────────────────────────────────────────────────────────

                    has_content = bool(getattr(chunk, "content", ""))
                    no_tool_calls = not getattr(chunk, "tool_call_chunks", None)
                    if has_content and no_tool_calls and think_count == 0:
                        # First real text output — LLM is writing the final plan
                        st.write("✍️ Writing your plan…")
                        think_count = -1  # sentinel so we don't repeat this

    return last_update_event


# ── Result handler ─────────────────────────────────────────────────────────────

def handle_result(result: dict):
    """Processes graph output and updates chat history + session state."""

    # ── Interrupt ──────────────────────────────────────────────────────────
    if "__interrupt__" in result:
        iv = result["__interrupt__"][0].value

        # Missing time info
        if "message" in iv and "plan" not in iv:
            question = iv["message"]
            st.session_state.last_interrupt_type = "missing_info"

        # Plan ready, asking for feedback
        elif "plan" in iv:
            plan_text = iv["plan"]
            st.session_state.chat_history.append({
                "role": "assistant",
                "content": f"📋 **Proposed Plan:**\n\n{plan_text}",
            })
            question = iv.get("message", "Do you want to adjust this plan?")
            st.session_state.last_interrupt_type = "plan_feedback"

        else:
            question = "Something went wrong. Please try again."
            st.session_state.last_interrupt_type = None

        st.session_state.chat_history.append({"role": "assistant", "content": question})
        st.session_state.waiting_for_interrupt = True
        return

    # ── Final plan ─────────────────────────────────────────────────────────
    # Walk through all node outputs to find the final plan
    final_plan = None
    for node_name, node_output in result.items():
        if isinstance(node_output, dict) and "plan" in node_output:
            final_plan = node_output["plan"]

    if final_plan:
        st.session_state.chat_history.append({
            "role": "assistant",
            "content": f"✅ **Final Plan:**\n\n{final_plan}",
        })

    st.session_state.waiting_for_interrupt = False
    st.session_state.last_interrupt_type = None


# ── UI: Title ─────────────────────────────────────────────────────────────────
st.title("🗓️ DayPlanner AI")

# ── UI: Sidebar hint ──────────────────────────────────────────────────────────
with st.sidebar:
    # ── Active user card ──────────────────────────────────────────────────
    active_user = st.session_state.get("active_user")
    if active_user:
        with st.container(border=True):
            st.markdown(f"**👤 {active_user['name']}**")
            if active_user.get("city"):
                st.caption(f"🏙️ {active_user['city']}")
            prefs = active_user.get("activity_prefs") or []
            if prefs:
                st.caption("🎯 " + " · ".join(prefs))
            work_start = str(active_user.get("work_start", "09:00"))[:5]
            work_end   = str(active_user.get("work_end",   "18:00"))[:5]
            st.caption(f"💼 {work_start}–{work_end}")
        if st.button("↩️ Switch user", use_container_width=True):
            st.switch_page("pages/user_profile.py")
    else:
        st.warning("No user selected.")
        if st.button("👤 Select a user", type="primary", use_container_width=True):
            st.switch_page("pages/user_profile.py")

    # ── Token usage display ───────────────────────────────────────
    st.divider()
    usage = st.session_state.token_usage
    prompt_tokens = usage["prompt"]
    completion_tokens = usage["completion"]
    total_tokens = prompt_tokens + completion_tokens

    # GPT-4o-mini pricing (per 1M tokens)
    INPUT_COST_PER_M = 0.15
    OUTPUT_COST_PER_M = 0.60
    cost = (prompt_tokens / 1_000_000 * INPUT_COST_PER_M) + \
           (completion_tokens / 1_000_000 * OUTPUT_COST_PER_M)

    st.markdown("### 📊 Session usage")
    col_a, col_b = st.columns(2)
    with col_a:
        st.metric("Total tokens", f"{total_tokens:,}")
        st.metric("Input tokens", f"{prompt_tokens:,}")
    with col_b:
        st.metric("Est. cost", f"${cost:.4f}")
        st.metric("Output tokens", f"{completion_tokens:,}")

    if total_tokens > 0 and st.button("🔄 Reset usage", use_container_width=True):
        st.session_state.token_usage = {"prompt": 0, "completion": 0}
        st.rerun()
    # ──────────────────────────────────────────────────────────────────
    st.markdown("### How it works")
    st.markdown("""
The planner uses a **ReAct** (Reason + Act) loop:

1. 🧠 **Think** — decides what to do next  
2. 🔧 **Act** — calls tools (weather, task suggestions…)  
3. 👁️ **Observe** — reads tool results  
4. ✍️ **Respond** — writes your plan  

You'll see each step live as it happens.
    """)
    st.divider()
    if st.button("🔄 Reset Chat"):
        st.session_state.chat_history = []
        st.session_state.waiting_for_interrupt = False
        st.session_state.last_interrupt_type = None
        st.rerun()
# ── UI: Chat history ──────────────────────────────────────────────────────────
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
# ── UI: Chat input ────────────────────────────────────────────────────────────
placeholder_text = (
    "Reply to the question above…"
    if st.session_state.waiting_for_interrupt
    else "E.g. 'Plan my day in Berlin, I have 3 hours'"
)
user_input = st.chat_input(placeholder_text)
if user_input:
    # Show user bubble immediately
    st.session_state.chat_history.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)
    with st.chat_message("assistant"):
        if st.session_state.waiting_for_interrupt:
            # Resume a paused graph
            result = run_and_stream(Command(resume=user_input))
        else:
            # Build user memory string from active profile (empty if no user selected)
            active_user = st.session_state.get("active_user")
            memory = user_memory_prompt(active_user) if active_user else ""
            # ── Append learned preferences to memory ──
            if active_user:
                from learning import get_preference_summary
                learned = get_preference_summary(str(active_user["id"]))
                if learned:
                    memory += f"\n\nLearned Preferences (from past plans):\n{learned}"
            result = run_and_stream({
                "input": user_input,
                "messages": [],
                "plan": None,
                "feedback": None,
                "has_goal": False,
                "has_time": False,
                "user_memory": memory,
                "user_id": str(active_user["id"]) if active_user else None,
                "user_name": active_user["name"] if active_user else "User",
            })
        handle_result(result)
    st.rerun()