from pydantic import BaseModel
from pydantic_ai import Agent


class Line(BaseModel):
    item: str
    amount: float


class Invoice(BaseModel):
    customer: str
    lines: list[Line]
    stated_total: float


def main(inputs, model, retries):
    agent = Agent(model, output_type=Invoice, retries=retries, instructions="Extract the invoice.")
    invoice = agent.run_sync(inputs["email"]["text"]).output
    total = sum(line.amount for line in invoice.lines)
    return {
        "customer": invoice.customer,
        "total": total,
        "matches": total == invoice.stated_total,
        "largest": max(invoice.lines, key=lambda line: line.amount).item if invoice.lines else "none",
    }
