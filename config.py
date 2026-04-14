# config.py
import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import ToolNode
from tools.all_tools import search_tool, get_weather, get_local_events

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

llm = ChatOpenAI(
    model="gpt-4o-mini",
    temperature=0.3
)
tools = [get_weather, search_tool, get_local_events]
llm_with_tools = llm.bind_tools(tools)
tool_node = ToolNode(tools)
