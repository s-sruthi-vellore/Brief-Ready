"""Public API contracts and the model's candidate format."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProjectType = Literal["web", "mobile", "branding"]
FieldName = Literal[
    "deliverable", "core_features", "design_style", "launch_date", "budget",
    "content_owner", "page_count", "platform", "usage", "scope", "compatibility",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Evidence(StrictModel):
    quote: str
    source: Literal["client", "reply"]
    reply_index: int | None = Field(default=None, ge=0)
    statement: str = ""
    value: str = ""
    supported: bool = False
    active: bool = True


class AnalyseRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    client_text: str = Field(min_length=1, max_length=12000)
    project_type: ProjectType = "web"
    reply_text: str = Field(default="", max_length=8000)
    prior_replies: list[Annotated[str, Field(min_length=1, max_length=8000)]] = Field(default_factory=list, max_length=20)
    reviewed_fields: dict[FieldName, Annotated[str, Field(min_length=1, max_length=500)]] = Field(default_factory=dict)
    reviewed_evidence: dict[FieldName, Evidence] = Field(default_factory=dict)
    reviewed_at: dict[FieldName, Annotated[int, Field(ge=0, le=21)]] = Field(default_factory=dict)

    @field_validator("client_text")
    @classmethod
    def require_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Client message must contain text.")
        return value


class Candidate(StrictModel):
    field: FieldName
    value: str = Field(min_length=1, max_length=500)
    quote: str = Field(min_length=1, max_length=1000)


class CandidateList(StrictModel):
    candidates: list[Candidate] = Field(default_factory=list, max_length=100)


class BriefField(StrictModel):
    field: FieldName
    label: str
    value: str = ""
    evidence: list[Evidence] = Field(default_factory=list)
    reason: str = ""
    question: str = ""
    priority: int = 3
    reviewed: bool = False
    conflict: bool = False
    verification: Literal["supported", "unsupported", "missing"] = "missing"
    required: bool = True


class Readiness(StrictModel):
    confirmed: int
    total: int
    unclear: int
    missing: int
    percentage: float

class Change(StrictModel):
    field: FieldName
    source: Literal["reply", "review"]
    reply_index: int | None = None
    previous_status: Literal["confirmed", "unclear", "missing"]
    status: Literal["confirmed", "unclear", "missing"]
    previous_value: str = ""
    value: str = ""


class Question(StrictModel):
    field: FieldName
    text: str
    priority: int


class Analysis(StrictModel):
    readiness: Readiness
    confirmed: list[BriefField]
    unclear: list[BriefField]
    missing: list[BriefField]
    questions: list[Question]
    changed_fields: list[FieldName] = Field(default_factory=list)
    history: list[Change] = Field(default_factory=list)

class ReviewRequest(StrictModel):
    request: AnalyseRequest
    field: FieldName

class ReviewResponse(StrictModel):
    status: Literal["confirmed", "unclear", "missing"]
    field: BriefField


class AnalyseResponse(StrictModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    request_id: str
    project_type: ProjectType
    client_text: str
    reply_text: str
    prior_replies: list[str] = Field(default_factory=list)
    analysis: Analysis
    engine: Literal["local", "claude"]
