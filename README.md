# 🗓️ DayPlanner AI

> An intelligent daily planning assistant powered by multi-agent AI, LangGraph, and a ReAct reasoning loop — built to learn your habits and get smarter over time.

[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://python.org)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-red)](https://streamlit.io)
[![LangGraph](https://img.shields.io/badge/Framework-LangGraph-green)](https://www.langchain.com/langgraph)
[![LangChain](https://img.shields.io/badge/Framework-LangChain-green)](https://www.langchain.com/)
[![Postgres](https://img.shields.io/badge/Database-PostgreSQL-blue)](https://www.postgresql.org/)
[![OpenAI](https://img.shields.io/badge/LLM-OpenAI-black)](https://openai.com)
[![Tavily](https://img.shields.io/badge/Search-Tavily-orange)](https://tavily.com)
[![OpenWeatherMap](https://img.shields.io/badge/Weather-OpenWeatherMap-lightblue)](https://openweathermap.org)

---

## What is DayPlanner AI?

DayPlanner AI is a conversational planning assistant that doesn't just generate a to-do list — it **reasons** about your day. It checks real-world conditions (weather, local events), respects your personal preferences and working hours, and iterates with you until the plan feels right.

Once you approve a plan, the system **learns from it** — silently building a preference profile that makes every future plan more tailored to you.

---

## ✨ Key Features

- **Conversational planning** — just describe your day in plain language; the AI handles the rest
- **ReAct reasoning loop** — the agent thinks, calls tools, observes results, and reasons again before responding
- **Real-world context** — live weather data, local event lookups, and web search are all wired in
- **Human-in-the-loop** — the AI proposes a plan and waits for your feedback before finalizing
- **Adaptive learning** — after each approved plan, the system updates a preference summary and uses it in future sessions
- **User profiles** — multi-user support with individual preferences, working hours, city, timezone, and freeform notes
- **Live streaming UI** — watch each reasoning step (thinking, tool calls, observations) happen in real time

---

## 🤖 How the AI Agent Works

The core of DayPlanner AI is a **LangGraph state machine** with three cooperating agent nodes:

```
User Input
    │
    ▼
┌─────────────┐     missing info?     ┌─────────────┐
│ Plan Node   │──────────────────────▶│  Interrupt  │ ◀── user answers
│ (ReAct loop)│◀──────────────────────└─────────────┘
└──────┬──────┘
       │ plan ready
       ▼
┌─────────────┐
│  Feedback   │◀── user reviews plan
│   Node      │
└──────┬──────┘
       │
  ┌────┴────┐
  │  Router │ (LLM-powered)
  └────┬────┘
       │
  ┌────┴────┐        ┌──────────────┐
  │  "end"  │        │ Adjust Node  │ ◀── user wants changes
  │  (save  │        │ (ReAct loop) │
  │+ learn) │        └──────┬───────┘
  └─────────┘               │
                    loops back to feedback
```

### The ReAct Loop

Each planning node runs a **Reason → Act → Observe** loop:

1. **Think** — the LLM decides what information it needs
2. **Act** — it calls one or more tools (weather, events, web search)
3. **Observe** — it reads the tool results and reasons again
4. **Respond** — once it has enough context, it writes the final plan

This continues until the LLM is confident enough to stop calling tools and compose a response.

### LLM-Powered Router

After the user gives feedback, a structured LLM call classifies the intent:
- **"adjust"** → sends the plan back for revision
- **"end"** → triggers save + learning pipeline

This means the AI understands nuanced feedback like *"looks good, maybe swap the walk for the gym"* without rigid keyword matching.

---

## 🧠 The Learning System

Every time a plan is approved, DayPlanner AI:

1. **Saves the plan** to Postgres with the original request
2. **Appends an observation** (plan snippet + timestamp) to the user's raw observation log
3. **Synthesizes a preference summary** — an LLM reads the last 5 approved plans and rewrites a concise paragraph describing the user's patterns (pacing preferences, indoor vs outdoor bias, time-of-day habits, etc.)
4. **Injects the summary** into the prompt context for every future session

Over time, the planner stops feeling generic. It knows you prefer morning workouts, that you avoid scheduling things before 9am, and that you like structured blocks over open-ended time.

---

## 🛠️ Tools Available to the Agent

| Tool | Purpose |
|------|---------|
| `get_weather` | Fetches live weather for the user's city via OpenWeatherMap |
| `get_local_events` | Retrieves scheduled events from Eventbrite |
| `search_tool` | Web search via Tavily for up-to-date recommendations |

The agent decides autonomously which tools to call and in what order, based on the user's request.

---

## 🗂️ Project Structure

```
dayplanner/
├── streamlit_app.py      # Main UI — chat interface, streaming, session state
├── app.py                # Agent node logic — plan, feedback, adjust, router
├── graph.py              # LangGraph state machine definition
├── state.py              # DayPlannerState TypedDict + RouteDecision schema
├── config.py             # LLM + tool configuration
├── learning.py           # Post-approval preference synthesis
├── tools/
│   └── all_tools.py      # Tool definitions (weather, events, search)
├── db/
│   └── postgres.py       # All Postgres CRUD (users, plans, preferences)
└── pages/
    └── user_profile.py   # Streamlit page for user management
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.11+
- PostgreSQL database
- API keys for: OpenAI, OpenWeatherMap, Tavily, Eventbrite (optional)

### Installation

```bash
git clone https://github.com/your-username/dayplanner-ai.git
cd dayplanner-ai
pip install -r requirements.txt
```

### Environment Variables

Create a `.env` file:

```env
OPENAI_API_KEY=your_openai_key
OPENWEATHERMAP_API_KEY=your_openweathermap_key
TAVILY_API_KEY=your_tavily_key
EVENTBRITE_PRIVATE_TOKEN=your_eventbrite_token   # optional
ORG_ID=your_eventbrite_org_id                    # optional
DATABASE_URL=postgresql://user:password@host:5432/dbname
```

### Run

```bash
streamlit run streamlit_app.py
```

The app will initialize the database schema automatically on first run.

---

## 💡 Example Interaction

```
User:    Plan my day in Berlin — I have about 3 hours free this afternoon.

AI:      🧠 Thinking…
         🌤️ Checking weather (get_weather)
         👁️ Got result from get_weather
         🔍 Searching for things to do (search_tool)
         👁️ Got result from search_tool
         ✍️ Writing your plan…

         📋 Proposed Plan:
         It's 18°C and partly cloudy in Berlin — great for outdoor time.
         
         2:00 PM  Walk through Tempelhof Field (45 min)
         3:00 PM  Coffee + focused reading at a café (60 min)
         4:15 PM  Grocery run for the week (30 min)
         4:45 PM  Wind down — wrap up any open tasks

         Do you want to adjust this plan?

User:    Can you swap the walk for something indoors? My knee is acting up.

AI:      [adjusts plan with indoor alternatives]
```

---

## 📊 Session Token Usage

The sidebar tracks token consumption and estimated cost per session, using GPT-4o-mini pricing. This resets per session and can be manually cleared.

---

## 🔒 Data & Privacy

All user data (profiles, plans, learned preferences) is stored in your own PostgreSQL instance. Nothing is sent to third parties beyond the LLM and tool API calls required to generate plans.

---

## 🧩 Tech Stack

| Layer | Technology |
|-------|-----------|
| LLM | OpenAI GPT-4o-mini |
| Agent framework | LangGraph + LangChain |
| UI | Streamlit |
| Database | PostgreSQL (via psycopg2) |
| Weather | OpenWeatherMap API |
| Web search | Tavily |
| Events | Eventbrite API |

---


