"""BriefReady API and same-origin frontend host."""

from pathlib import Path
import re
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .schemas import AnalyseRequest, AnalyseResponse, ReviewRequest, ReviewResponse
from .services.ai_extractor import ExtractionError, LocalExtractor, create_extractor
from .services.field_rules import project_fields
from .services.quote_checker import build_analysis

app = FastAPI(title="BriefReady API", version="1.0.0", description="Turn client messages into evidence-linked project briefs.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://briefready-frontend-production-cc5c3c1c.up.railway.app",
        "https://briefready-puce-one.vercel.app",
        "https://briefready-qyruxsymj-sruthi16.vercel.app",
    ],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)
EXAMPLE_TEXT = "I need a modern bakery website with online ordering. Launch in two weeks; we can launch after two months."


PROJECT_TERMS = {
    "mobile": re.compile(r"\bmobile\s+app(?:lication)?\b", re.I),
    "branding": re.compile(r"\b(?:brand\s+identity|branding\s+kit)\b", re.I),
    "web": re.compile(r"\b(?:website|web\s+site|web\s+app(?:lication)?|web\s+portal|landing\s+page|online\s+store)\b", re.I),
}


def infer_project_type(sources: list[str], selected: str) -> str:
    """Follow a clear, single deliverable or explicit replacement; preserve ambiguous choices."""
    current = selected
    for source in sources:
        matches = {kind for kind, pattern in PROJECT_TERMS.items() if pattern.search(source)}
        if len(matches) == 1:
            current = next(iter(matches))
            continue
        if len(matches) < 2:
            continue
        replacement = re.search(r"\b(?:instead\s+of|rather\s+than)\b", source, re.I)
        if replacement:
            before = {kind for kind, pattern in PROJECT_TERMS.items() if pattern.search(source[:replacement.start()])}
            after = {kind for kind, pattern in PROJECT_TERMS.items() if pattern.search(source[replacement.end():])}
            if len(before) == 1 and after:
                current = next(iter(before))
                continue
        replace_with = re.search(r"\breplace\b.*?\bwith\b", source, re.I)
        if replace_with:
            after = {kind for kind, pattern in PROJECT_TERMS.items() if pattern.search(source[replace_with.end():])}
            if len(after) == 1:
                current = next(iter(after))
    return current


def analyse_request(payload: AnalyseRequest, extractor, engine: str) -> AnalyseResponse:
    sources = [payload.client_text, *payload.prior_replies]
    if payload.reply_text:
        sources.append(payload.reply_text)
    effective_project = infer_project_type(sources, payload.project_type)
    selected_fields = set(project_fields(payload.project_type))
    supplied_review_fields = (
        set(payload.reviewed_fields) | set(payload.reviewed_evidence) | set(payload.reviewed_at)
    )
    invalid_review_fields = supplied_review_fields - selected_fields
    if invalid_review_fields:
        names = ", ".join(sorted(invalid_review_fields))
        raise HTTPException(status_code=422, detail=f"Review fields do not belong to the selected project type: {names}.")
    allowed_fields = set(project_fields(effective_project))
    # Fields from the previously selected template (for example page_count)
    # are valid inputs but no longer applicable after a clear deliverable change.
    reviewed_fields = {key: value for key, value in payload.reviewed_fields.items() if key in allowed_fields}
    reviewed_evidence = {key: value for key, value in payload.reviewed_evidence.items() if key in allowed_fields}
    reviewed_at = {key: value for key, value in payload.reviewed_at.items() if key in allowed_fields}
    if hasattr(extractor, "extract_many"):
        candidates = extractor.extract_many(sources, effective_project)
    else:
        candidates = [extractor.extract(text, effective_project) for text in sources]
    client_candidates = candidates[0]
    reply_candidates = candidates[-1] if payload.reply_text else []
    prior_replies = list(zip(payload.prior_replies, candidates[1:1 + len(payload.prior_replies)]))
    analysis = build_analysis(payload.client_text, payload.reply_text, effective_project,
                              client_candidates, reply_candidates, reviewed_fields, prior_replies,
                              reviewed_evidence, reviewed_at)
    return AnalyseResponse(request_id=str(uuid4()), project_type=effective_project,
                           client_text=payload.client_text, reply_text=payload.reply_text,
                           prior_replies=payload.prior_replies, analysis=analysis, engine=engine)


@app.get("/health")
def health():
    return {"status": "ok", "extraction_mode": settings.extraction_mode}


@app.get("/example", response_model=AnalyseResponse)
def example():
    """Return an offline example without calling a paid provider."""
    return analyse_request(AnalyseRequest(client_text=EXAMPLE_TEXT), LocalExtractor(), "local")


@app.post("/analyse", response_model=AnalyseResponse)
def analyse(payload: AnalyseRequest):
    try:
        extractor = create_extractor(settings)
        return analyse_request(payload, extractor, settings.extraction_mode)
    except ExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/review", response_model=ReviewResponse)
def review(payload: ReviewRequest):
    """Validate one proposed edit without making a provider request."""
    if payload.field not in payload.request.reviewed_fields:
        raise HTTPException(status_code=422, detail="A reviewed value is required.")
    result = analyse_request(payload.request, LocalExtractor(), "local").analysis
    for status in ("confirmed", "unclear", "missing"):
        for field in getattr(result, status):
            if field.field == payload.field:
                return ReviewResponse(status=status, field=field)
    raise HTTPException(status_code=422, detail="The field does not belong to this project type.")


frontend = Path(__file__).resolve().parents[2] / "frontend"
if frontend.is_dir():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
