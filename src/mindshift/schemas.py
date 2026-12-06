"""Shared data types: the contract between the agents, the engine, the API and the React app."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

TaskType = Literal["code", "math", "long_documents", "instructions", "agent_tools", "general"]
Length = Literal["short", "medium", "long"]
Need = Literal["basic", "standard", "high"]
InputSize = Literal["small", "large"]
Priority = Literal["balanced", "energy", "carbon", "water"]


class StepLabels(BaseModel):
    task_type: TaskType
    output_length: Length
    need_level: Need
    input_size: InputSize


class ToolUse(BaseModel):
    """A step done without AI: a plain tool (spreadsheet, calculator, script) does it exactly."""
    name: str  # e.g. "Spreadsheet"
    how: str   # e.g. "=AVERAGE(B2:B31)"


class PlannedStep(BaseModel):
    title: str
    why: str
    say_less_prompt: str
    labels: StepLabels
    tool: ToolUse | None = None


class Plan(BaseModel):
    steps: list[PlannedStep]


class Impact(BaseModel):
    energy_wh: float = 0.0
    carbon_g: float = 0.0
    water_ml: float = 0.0
    energy_std: float = 0.0
    carbon_std: float = 0.0
    water_std: float = 0.0


class ModelChoice(BaseModel):
    model: str
    host: str
    score: float | None
    benchmark: str
    threshold: float
    meets_need: bool
    ttft_s: float | None
    impact: Impact


class StepResult(BaseModel):
    title: str
    why: str
    say_less_prompt: str
    labels: StepLabels
    choice: ModelChoice
    alternatives: list[ModelChoice]
    say_less_saving: Impact
    tool: ToolUse | None = None  # set: the step runs without AI and costs ~0; `choice` is the model if AI is used anyway


class Baseline(BaseModel):
    name: str
    model: str | None = None
    steps_meeting_need: int = 0
    impact: Impact


class AgentEvent(BaseModel):
    agent: Literal["planner", "reviewer", "assistant", "engine", "labeller", "analyst"]
    message: str
    kind: Literal["thought", "action", "observation"] | None = None  # set by the planning agent's ReAct loop
