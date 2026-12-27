from pydantic import BaseModel, ConfigDict


class Output(BaseModel):
    """An answer from the AI. Every field must be present and nothing may be added."""

    model_config = ConfigDict(extra="forbid")
