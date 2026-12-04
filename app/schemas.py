from typing import TypedDict

from pydantic import BaseModel, Field


class State(TypedDict, total=False):
    question: str
    standalone_question: str
    sql: str
    sql_validated: bool
    rows: list


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
