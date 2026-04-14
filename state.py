# state.py
from typing import TypedDict, Optional, List, Annotated
from pydantic import BaseModel, Field
import operator

class DayPlannerState(TypedDict):
    input: str
    plan: Optional[str]
    feedback: Optional[str]
    messages: Annotated[List[dict], operator.add]
    has_goal: bool
    has_time: bool
    # Long-term memory: injected from Postgres before graph.invoke()
    # Contains a natural-language summary of the active user's profile.
    user_memory: Optional[str]
    user_id: Optional[str]
    user_name: Optional[str]

class RouteDecision(BaseModel):
    next_step: str = Field(
        description="Return 'adjust' if the user wants changes, or 'end' if they are satisfied or finished."
    )