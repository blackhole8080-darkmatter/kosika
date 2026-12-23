from typing import Annotated, Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent

Sure = Annotated[float, Field(ge=0, le=1)]


class Label(BaseModel):
    label: Literal["billing", "bug", "other"]
    confidence: Sure


class Decision(BaseModel):
    answer: bool
    confidence: Sure
    reason: str


def main(inputs, model, retries):
    text = inputs["ticket"]["text"]
    label = Agent(model, output_type=Label, retries=retries, instructions="Classify the ticket.").run_sync(text).output
    urgent = Agent(
        model, output_type=Decision, retries=retries, instructions="Does the customer say the problem blocks their work?"
    ).run_sync(text).output
    return {
        "queue": label.label if label.confidence >= 0.6 else "triage",
        "escalate": urgent.answer and urgent.confidence >= 0.7,
        "reason": urgent.reason,
    }
