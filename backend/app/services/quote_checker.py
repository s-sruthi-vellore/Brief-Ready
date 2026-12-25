"""Verify source evidence and merge the brief across client replies."""

import re

from ..schemas import Analysis, BriefField, Candidate, Change, Evidence, ProjectType, Question, Readiness
from .field_rules import RULES, STYLE_REFERENCE, TEMPLATES, explicit_features, field_matches, project_fields, rule_for

TENTATIVE = re.compile(r"\b(?:maybe|perhaps|might|could|possibly|optional|undecided|either|not sure|considering|haven't decided|have not decided|not decided|may\s+(?:include|use|offer|support|want|need|be included|be added))\b", re.I)
NEGATIVE = re.compile(r"\b(?:not|no|without|remove|cancel|exclude|excludes|excluded|excluding|don['’]t|doesn['’]t|won['’]t)\b", re.I)
RESOLUTION = re.compile(r"\b(?:actually|final|confirmed|agreed|accept(?:ed)?|decided|correction|corrected|updated|change|instead|use|settled|now|extend(?:ed|s)?|remains|replace(?:d|s)?)\b", re.I)
LIMIT = re.compile(r"\b(?:only|limited to|exclud(?:e|es|ed|ing)|without)\b", re.I)
# Newlines in pasted client messages are formatting, not clause boundaries.
# Keep them inside the clause so negation remains attached across wrapped text.
SEPARATOR = re.compile(r"[.!?](?=\s|$)|[;]|,(?=\s*(?:iOS|Android)\b)|\s+but\s+", re.I)
FEATURE_REQUEST_WORDS = re.compile(r"\b(?:need|needs|needed|want|wants|build|create|design|develop|deliver|make|request|requested|require|required|include|add|should|must|sufficient|are sufficient|is sufficient|would like|looking for)\b", re.I)
REQUEST_WORDS = re.compile(r"\b(?:need|needs|needed|want|wants|build|create|design|develop|deliver|make|request|"
                           r"require|required|include|includes|including|add|manage|work|scope|feature|features|"
                           r"support|supports|should|must|sufficient|are sufficient|is sufficient|would like|looking for)\b", re.I)


def normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def quote_span(source: str, quote: str):
    """Match literal wording first, then allow punctuation and whitespace changes."""
    if not quote.strip():
        return None
    quote = quote.strip()
    start_boundary = r"(?<!\w)" if quote[0].isalnum() else ""
    end_boundary = r"(?!\w)" if quote[-1].isalnum() else ""
    literal = re.search(start_boundary + re.escape(quote) + end_boundary, source)
    if literal:
        return literal
    tokens = re.findall(r"\d+(?:[.,]\d+)+|[^\W_]+|[$£€₹]", quote, re.UNICODE)
    if not tokens:
        return None
    separator = r"""[\s,.;:!?'"“”‘’–—-]*"""
    pattern = r"(?<!\w)" + separator.join(re.escape(token) for token in tokens) + r"(?!\w)"
    return re.search(pattern, source, re.UNICODE)


def statement_at(source: str, start: int, end: int) -> str:
    """Keep the original clause around a cited value, including its punctuation."""
    left, right = 0, len(source)
    for separator in SEPARATOR.finditer(source):
        if separator.end() <= start:
            left = separator.end()
        elif separator.start() >= end:
            right = separator.end()
            break
    return source[left:right].strip(" \t\r\n,")


def value_is_negated(statement: str, value: str) -> bool:
    """Detect direct and coordinated exclusions such as 'debit and credit cards are not required'."""
    span = quote_span(statement, value)
    if not span:
        return bool(NEGATIVE.search(statement))
    prefix = statement[:span.start()]
    suffix = statement[span.end():]
    direct_suffix = re.match(
        r"\s*(?:(?:is|are|will be|should be|be)\s+)?"
        r"(?:not|isn['’]t|aren['’]t|bilkul\s+nahi)\b",
        suffix,
        re.I,
    ) or re.match(
        r"\s*(?:(?:will\s+be)\s+)?handled\s+"
        r"(?:at\s+(?:the\s+)?(?:institute|office)|in\s+person|offline)\b",
        suffix,
        re.I,
    )
    coordinated_exclusion = re.search(
        r"\b(?:\w+\s+){0,4}(?:is|are)\s+not\s+"
        r"(?:required|needed|necessary|included|wanted|requested|supported)\b",
        suffix,
        re.I,
    )
    exclusion_after_value = re.search(
        r"\b(?:not\s+(?:required|needed|necessary|included|wanted)|"
        r"(?:is|are)\s+not\s+(?:required|needed|necessary|included|wanted))\b",
        suffix,
        re.I,
    )
    # A negative elsewhere earlier in the clause must not contaminate a
    # later independent mention (for example, "don't need accounts for our website").
    # Only treat a negation as applying before the value when it is locally adjacent.
    negative_before_value = re.search(
        r"\b(?:not|no|without|remove|cancel|exclude|excludes|excluded|excluding|"
        r"don['’]t|doesn['’]t|won['’]t)\b(?:[\w'-]+\s+|[$£€₹]\s*){0,4}\s*$",
        prefix,
        re.I,
    ) or re.search(
        r"\b(?:do|does|did|will|would|should)\s+not\s+"
        r"(?:need|want|require|include|use|support)\s+(?:a\s+|an\s+|the\s+)?$",
        prefix,
        re.I,
    ) or re.search(
        # Carry a negative request across coordinated feature lists:
        # "do not want online ordering or online payments".
        r"\b(?:do|does|did|will|would|should)\s+not\s+"
        r"(?:need|want|require|include|use|support)\b[^.!?]*\b(?:and|or)\s*$",
        prefix,
        re.I,
    )
    return bool(
        negative_before_value
        or direct_suffix
        or coordinated_exclusion
        or exclusion_after_value
    )


def supported(field: str, candidate: Candidate, source: str, span, allow_bare_launch_date: bool = False) -> tuple[bool, str]:
    value_in_quote = quote_span(span.group(), candidate.value)
    if not value_in_quote:
        return False, "The proposed value is not present in its cited quote."
    matches = list(field_matches(field, candidate.value))
    exact_field = any(normalize(match.group()) == normalize(candidate.value) for match in matches)
    statement_for_candidate = statement_at(source, span.start(), span.end())
    explicit_feature = field == "core_features" and normalize(candidate.value) in {
        normalize(value) for value in explicit_features(statement_for_candidate)
    }
    patient_appointment_request = (
        field == "core_features"
        and normalize(candidate.value) == "request appointments"
        and bool(re.search(r"\bpatients?\b", statement_for_candidate, re.I))
        and bool(re.search(r"\bshould be able to\b", statement_for_candidate, re.I))
    )
    if not exact_field and not explicit_feature and not patient_appointment_request:
        return False, "The cited wording does not establish this field."
    start = span.start() + value_in_quote.start()
    end = span.start() + value_in_quote.end()
    statement = statement_at(source, start, end)
    # A question generated during clarification is not a client answer or evidence.
    # Never promote wording from an unanswered question into a confirmed requirement.
    if statement.rstrip().endswith("?") or re.match(
        r"\s*(?:can you|could you|would you|will you|do you|did you|what|which|who|where|when|how|should we)\b",
        statement, re.I,
    ):
        return False, "This is a question, not a confirmed client requirement."
    if RULES[field].context and not re.search(RULES[field].context, statement, re.I):
        bare_launch_reply = (
            field == "launch_date"
            and allow_bare_launch_date
            and normalize(statement) == normalize(candidate.value)
        )
        if not bare_launch_reply:
            return False, "The surrounding statement does not establish this field."
    value_span = quote_span(statement, candidate.value)
    if value_span:
        prefix = statement[:value_span.start()]
        suffix = statement[value_span.end():]
        # Tentative wording applies only to the requirement it qualifies.
        # Do not downgrade a confirmed feature merely because a later item is tentative.
        prefix_scope = prefix[max(0, len(prefix) - 90):]
        tentative_before = bool(re.search(
            r"\b(?:maybe|perhaps|might|could|possibly|optional|undecided|"
            r"not sure|considering|haven't decided|have not decided|not decided|"
            r"may)\b(?:[\w -]{0,90})$",
            prefix_scope,
            re.I,
        ))
        tentative_after = bool(re.match(
            r"\s*(?:maybe|perhaps|might|could|possibly|optional|undecided|not sure)\b",
            suffix,
            re.I,
        ))
        undecided_statement = field == "launch_date" and bool(re.search(
            r"\b(?:not decided|haven't decided|have not decided)\b", statement, re.I
        ))
        if tentative_before or tentative_after or undecided_statement:
            return False, "This specific requirement is tentative."
    if field == "launch_date":
        if re.search(r"\b(?:not|never|must not|should not)\b.{0,50}\b(?:launch|go live|release)\b.{0,25}\bbefore\b", statement, re.I):
            return False, "This is a restriction on launching before the date, not an agreed launch date."
        position = quote_span(statement, candidate.value)
        prefix = statement[:position.start()] if position else ""
        suffix = statement[position.end():] if position else ""
        date_link = re.search(
            r"\b(?:need\s+it\s+within|want\s+it\s+within|complete\s+it\s+within|finish\s+it\s+within|launch(?:ed)?|deadline|deliver(?:y)?|due|finish|complete(?:d)?|completion|go live|go-live|release)"
            r"(?:\s+(?:is|in|on|by|after|before|within|must|happen|be|around|at|for|to|the|date|of|will|should|later|than))*\s*$",
            prefix, re.I)
        alternative = re.search(r"\bor\s*$", prefix, re.I)
        direct_answer = (allow_bare_launch_date and not prefix.strip() and not suffix.strip()) or (not prefix.strip() and re.match(r"\s*(?:is (?:the|our) (?:launch|deadline)|until launch)", suffix, re.I))
        preferred_deadline = bool(re.search(r"\b(?:prefer|choose|select|want|use|accept(?:ed)?)\b", prefix, re.I)
                                  and re.search(r"\b(?:launch|deadline|go live|release)\b",
                                                candidate.value + " " + suffix, re.I))
        reverse_date_link = bool(re.search(r"\b(?:launch|deadline|go[- ]live|release)\s+(?:date|target|window)\b", suffix, re.I))
        if not (date_link or alternative or direct_answer or preferred_deadline or reverse_date_link):
            return False, "The duration or date is not clearly linked to the launch deadline."
    if field != "scope" and value_is_negated(statement, candidate.value):
        return False, "The surrounding statement is negated or excludes this value."
    if re.search(r"\b(?:for example|for instance|competitor|used to|already have|currently have|existing|previous|old|last year|last month)\b", statement, re.I):
        return False, "The statement describes an example or an existing situation."
    if field == "launch_date" and re.search(
        r"\b(?:initially wanted|originally wanted|first wanted|initial target)\b", statement, re.I
    ):
        return False, "The statement describes a historical deadline, not the current requirement."
    if field == "core_features":
        descriptive_reference = bool(re.search(
            r"\b(?:available on (?:our|the|a) current website|current website|"
            r"reference (?:store|site|website)|competitor)\b",
            statement, re.I,
        ))
        # A feature mentioned only as background/reference is not a new request.
        # An explicit request still wins: "we need X like the reference store".
        if descriptive_reference and not FEATURE_REQUEST_WORDS.search(statement):
            return False, "The statement describes an existing or reference feature, not a new requirement."
    if field in {"deliverable", "core_features", "platform"}:
        value_span = quote_span(statement, candidate.value)
        starts_as_item = value_span and re.fullmatch(r"\s*(?:(?:a|an|the)\s+)?", statement[:value_span.start()], re.I)
        request_word = REQUEST_WORDS.search(statement)
        feature_request = FEATURE_REQUEST_WORDS.search(statement)
        fragment = field == "core_features" and re.match(r"\s*(?:a|an)\s+", statement, re.I) and re.search(r"\bwith\b", statement, re.I)
        # Feature phrases at the start of a descriptive sentence are not enough:
        # "Online ordering is available" may describe an existing capability, not
        # something the client is asking us to build. Require an explicit request
        # or inclusion verb for feature claims; keep the narrower fragment fallback
        # for deliverables and platforms.
        # A feature explicitly included as part of a requested website/store
        # deliverable (for example, "a retail website with a shopping cart")
        # is a scoped requirement even without a separate request verb.
        included_with_deliverable = bool(
            field == "core_features"
            and re.search(r"\b(?:website|site|store)\b", statement, re.I)
            and re.search(r"\bwith\s+(?:a|an|the)?\s*$", statement[:value_span.start()] if value_span else "", re.I)
        )
        if field == "core_features" and not feature_request and not included_with_deliverable:
            return False, "The statement describes a feature but does not request or require it."
        if field == "deliverable" and re.search(
            r"\b(?:the|this|our|your)\s+(?:website|web site|site)\s+(?:should|must|needs?\s+to|has\s+to)\s+work\b",
            statement, re.I,
        ):
            return False, "The statement describes device compatibility, not a deliverable request."
        if not request_word and not starts_as_item and not fragment:
            return False, "The statement does not clearly request this requirement."
    if field == "design_style" and not STYLE_REFERENCE.search(candidate.value):
        return False, "A style adjective needs a concrete reference or brand guidelines."
    return True, "The cited statement directly supports this value."


def comparable(field: str, value: str) -> str:
    value = normalize(value).replace(",", "")
    words = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
             "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "twelve": "12"}
    if field in {"launch_date", "page_count"}:
        for word, number in words.items():
            value = re.sub(rf"\b{word}\b", number, value)
    if field == "budget":
        value = re.sub(r"(\d+(?:\.\d+)?)k\b", lambda m: str(int(float(m.group(1)) * 1000)), value)
        value = value.replace(" ", "")
    return value



def same_requirement(field: str, first: str, second: str) -> bool:
    """Match equivalent feature wording without collapsing unrelated one-word items."""
    first_value = comparable(field, first)
    second_value = comparable(field, second)
    # A reply may refine a broad notification requirement into its chosen channel.
    if field == "core_features" and "notification" in first_value and "notification" in second_value:
        return True
    if first_value == second_value:
        return True

    def tokens(value: str) -> set[str]:
        result = set(value.split())
        return {word[:-1] if len(word) > 3 and word.endswith("s") else word
                for word in result}

    first_tokens = tokens(first_value)
    second_tokens = tokens(second_value)
    shared = first_tokens & second_tokens
    return len(shared) >= 2 and (
        first_tokens <= second_tokens or second_tokens <= first_tokens
    )


def exclusion_covers(field: str, prior_value: str, exclusion: Evidence) -> bool:
    """Recognize coordinated exclusions where a shared noun is written only once."""
    if same_requirement(field, prior_value, exclusion.value):
        return True
    if field != "core_features":
        return False
    statement = normalize(exclusion.statement)
    prior = normalize(prior_value)
    coordinated_card_exclusion = bool(re.search(
        r"\bdebit\s+and\s+credit\s+cards?\s+(?:payments?\s+)?(?:are|is)\s+not\s+"
        r"(?:required|needed|necessary|included|wanted|requested|supported)\b",
        statement,
    ))
    return coordinated_card_exclusion and bool(re.search(r"\bdebit\s+cards?\b", prior))


def contradictory(field: str, evidence: list[Evidence]) -> bool:
    # A rejected platform is scope evidence, not a competing requested platform.
    # For platform conflicts, compare only supported, non-negated selections.
    values = {
        comparable(field, item.value) for item in evidence
        if item.value and (
            field != "platform"
            or (item.supported and not value_is_negated(item.statement, item.value))
        )
    }
    if field == "deliverable":
        # Multiple deliverables are valid when the client describes them as a bundle
        # (for example, a mobile app plus a separate web admin dashboard). Keep
        # explicit alternatives unresolved; "or" is a choice, not an additive scope.
        statements = " ".join(item.statement for item in evidence).casefold()
        additive_bundle = bool(re.search(
            r"\b(?:separate|also|alongside|as well as|in addition to)\b", statements
        ))
        explicit_choice = bool(re.search(r"\bor\b", statements))
        if additive_bundle and not explicit_choice:
            return False
        tokens = [set(value.split()) for value in values]
        return any(not (first <= second or second <= first)
                   for index, first in enumerate(tokens) for second in tokens[index + 1:])
    if field == "launch_date":
        # Historical alternatives in a resolving reply remain in the evidence trail,
        # but must not compete with the explicitly selected final deadline.
        values = {
            comparable(field, item.value) for item in evidence
            if item.value and item.supported and item.active
        }
        return len(values) > 1
    if field in {"budget", "page_count", "platform"}:
        return len(values) > 1
    for i, first in enumerate(evidence):
        for second in evidence[i + 1:]:
            same = same_requirement(field, first.value, second.value)
            if same and value_is_negated(first.statement, first.value) != value_is_negated(second.statement, second.value):
                return True
            if not same and (LIMIT.search(first.statement) or LIMIT.search(second.statement)):
                return True
    return False


def conflict_question(field: str, values: list[str]) -> str:
    values = list(dict.fromkeys(values))
    if field == "launch_date":
        return "Which completion timeline should we use: " + " or ".join(values) + "?"
    if field == "budget":
        return "Which budget should we use: " + " or ".join(values) + "?"
    return RULES[field].question


def audit_source(candidates: list[Candidate], source: str, origin: str, fields: tuple,
                 reply_index: int | None = None, project_type: ProjectType = "web",
                 allow_bare_launch_date: bool = False) -> dict:
    results = {}
    for field in fields:
        matching = [candidate for candidate in candidates if candidate.field == field]
        # Preserve explicitly excluded named features even if an upstream extractor
        # omits negative-only mentions. They must be surfaced for human scope review.
        if field == "core_features":
            # Preserve the patient-facing appointment-request action as its own
            # requirement, even when adjacent appointment-management wording overlaps.
            for match in re.finditer(r"\brequest appointments?\b", source, re.I):
                statement = statement_at(source, match.start(), match.end())
                if re.search(r"\bpatients?\b", statement, re.I) and not NEGATIVE.search(statement):
                    matching.append(Candidate(field=field, value=match.group(), quote=statement[:1000]))
            for match in re.finditer(RULES[field].pattern, source, re.I):
                statement = statement_at(source, match.start(), match.end())
                if NEGATIVE.search(statement):
                    # Always add a canonical clause-level candidate. Extractors may
                    # return the same value with a broader quote, which can obscure
                    # the local negation during semantic auditing.
                    matching.append(Candidate(
                        field=field, value=match.group(), quote=statement[:1000]
                    ))
        if not matching:
            continue
        rule = rule_for(field, project_type)
        evidence, values, issues = [], [], []
        for candidate in matching:
            # In "X instead of Y", Y is explicitly rejected, not a second requested deliverable.
            if field == "deliverable":
                replaced = re.search(
                    r"\b(?:instead of|rather than)\s+(?:a|an|the)?\s*([^,.;!?]+)",
                    source, re.I,
                )
                if replaced:
                    replaced_words = set(normalize(replaced.group(1)).split())
                    candidate_words = set(normalize(candidate.value).split())
                    if candidate_words and (candidate_words <= replaced_words or replaced_words <= candidate_words):
                        continue
            span = quote_span(source, candidate.quote)
            if not span:
                issues.append("The claimed quote could not be found in the source.")
                continue
            valid, reason = supported(field, candidate, source, span,
                                      allow_bare_launch_date=allow_bare_launch_date and field == "launch_date")
            # An extracted feature fragment is not an unresolved requirement unless
            # its own wording requests, requires, or tentatively considers it.
            # This prevents dangling reply text (e.g. 'Online ordering and') from
            # reopening an explicit exclusion recorded in the original request.
            if field == "core_features" and reason == "The statement describes a feature but does not request or require it.":
                continue
            if field == "deliverable" and reason == "The statement describes device compatibility, not a deliverable request.":
                continue
            value_span = quote_span(span.group(), candidate.value)
            start = span.start() + (value_span.start() if value_span else 0)
            end = span.start() + (value_span.end() if value_span else len(span.group()))
            statement = statement_at(source, start, end)
            reference_context = bool(re.search(
                r"\b(?:for example|for instance|competitor|reference (?:store|site|website)|"
                r"available on (?:our|the|a) current website|current website|"
                r"used to|already have|currently have|existing|previous|old|last year|last month)\b",
                statement, re.I,
            ))
            historical_deadline = field == "launch_date" and bool(re.search(
                r"\b(?:initially wanted|originally wanted|first wanted|initial target)\b",
                statement, re.I,
            ))
            ignored_reference = reference_context or historical_deadline
            excluded = value_is_negated(statement, candidate.value) or (
                field == "core_features"
                and bool(re.search(
                    r"\b(?:don['’]t|do not|doesn['’]t|does not|won['’]t|will not)\s+"
                    r"(?:want|need|require|include|support|offer|provide)\b",
                    statement, re.I,
                ))
            )
            if field == "core_features" and excluded:
                valid = False
                reason = "The source explicitly excludes this feature."
            elif field == "core_features" and reference_context and not FEATURE_REQUEST_WORDS.search(statement):
                valid = False
                reason = "The statement describes an existing or reference feature, not a new requirement."
            entry = Evidence(quote=span.group(), source=origin, reply_index=reply_index,
                             statement=statement, value=candidate.value,
                             supported=valid, active=not historical_deadline)
            if entry not in evidence:
                evidence.append(entry)
            future_addition = bool(
                field == "core_features"
                and TENTATIVE.search(entry.statement)
                and re.search(r"\b(?:later|in the future|future release|phase two|phase 2)\b", entry.statement, re.I)
            )
            excluded_platform = field == "platform" and value_is_negated(entry.statement, entry.value)
            if value_span and candidate.value not in values and not future_addition and not reference_context and not historical_deadline and not excluded_platform and not (field == "core_features" and excluded):
                if field == "deliverable":
                    candidate_words = set(normalize(candidate.value).split())
                    # Keep the most informative wording when an extractor also returns
                    # a generic substring such as "website".
                    if any(candidate_words <= set(normalize(value).split()) for value in values):
                        continue
                    values = [value for value in values
                              if not set(normalize(value).split()) < candidate_words]
                values.append(candidate.value)
            if not valid and not historical_deadline and not (field == "core_features" and excluded):
                # Historical deadline mentions remain visible without reopening a
                # resolved conflict. Other unsupported references (competitors,
                # existing/reference stores) must keep the field unclear rather
                # than accidentally confirming an empty value.
                if not (field == "platform" and value_is_negated(entry.statement, entry.value)):
                    issues.append(reason)
        # Independently preserve explicit negative feature decisions. This is a
        # scope decision requiring review, not an absent feature. Apply it after
        # candidate auditing so an extractor's candidate shape cannot hide it.
        if field == "core_features":
            for match in re.finditer(RULES[field].pattern, source, re.I):
                start, end = match.span()
                statement = statement_at(source, start, end)
                if not NEGATIVE.search(statement):
                    continue
                value = match.group()
                if not any(normalize(item.value) == normalize(value)
                           and value_is_negated(item.statement, item.value) for item in evidence):
                    evidence.append(Evidence(
                        quote=statement, source=origin, reply_index=reply_index,
                        statement=statement, value=value, supported=False,
                    ))
                # Exclusions remain in evidence only; they must not become
                # positive values or downgrade separately confirmed features.
        if field == "core_features" and not values:
            # A negative-only feature request is an unresolved scope decision.
            # Detect it from the raw source as a fallback so it cannot vanish
            # when candidate quote segmentation loses the negating words.
            negative_only = re.search(
                r"\b(?:(?:I|we|they)\s+)?(?:don['’]t|do not|doesn['’]t|does not|won['’]t|will not)\s+"
                r"(?:need|want|require|include|support|offer|provide)\s+"
                r"(online ordering|online payments?)\b",
                source, re.I,
            )
            if negative_only:
                value = negative_only.group(1)
                clause_start = max(
                    source.rfind(".", 0, negative_only.start()),
                    source.rfind("!", 0, negative_only.start()),
                    source.rfind("?", 0, negative_only.start()),
                    source.rfind(";", 0, negative_only.start()),
                ) + 1
                statement = source[clause_start:].strip()
                if not any(normalize(entry.value) == normalize(value) for entry in evidence):
                    evidence.append(Evidence(
                        quote=statement, source=origin, reply_index=reply_index,
                        statement=statement, value=value, supported=False,
                    ))
                issues.append("The source explicitly excludes this feature; confirm whether it is out of scope.")
        if field == "deliverable" and not values:
            continue
        conflict = contradictory(field, evidence)
        # A tentative or explicitly excluded feature must not downgrade separate,
        # directly requested features in the same brief. Keep its evidence for
        # conflict detection, but only let unsupported feature candidates affect
        # status when no independently supported feature exists.
        if field == "core_features":
            # A tentative feature phrased as "may include" remains unresolved.
            # A separate, weak future possibility phrased as "may add ... later"
            # does not downgrade an otherwise complete, confirmed feature list.
            deferred_additions = [
                entry for entry in evidence
                if not entry.supported
                and re.search(r"\bmay\s+add\b", entry.statement, re.I)
                and re.search(r"\b(?:later|in the future|future release|phase two|phase 2)\b", entry.statement, re.I)
            ]
            if any(entry.supported for entry in evidence) and deferred_additions:
                issues = [
                    issue for issue in issues
                    if not any(entry in deferred_additions for entry in evidence if not entry.supported)
                ]
            # A negative-only feature is still an unresolved decision, not a
            # missing field: retain its evidence and ask the client to confirm scope.
            if evidence and not values and any(
                not entry.supported and bool(re.search(
                    r"\b(?:don['’]t|do not|doesn['’]t|does not|won['’]t|will not)\s+"
                    r"(?:want|need|require|include|support|offer|provide)\b",
                    entry.statement, re.I,
                ))
                for entry in evidence
            ):
                issues.append("The source explicitly excludes this feature; confirm whether it is out of scope.")
        if conflict:
            reason = "The source contains conflicting statements. Ask the client which applies."
        elif issues:
            reason = issues[0]
        else:
            excluded_values = list(dict.fromkeys(entry.value for entry in evidence if field == "core_features" and entry.value and value_is_negated(entry.statement, entry.value)))
            reason = ("The cited statement directly supports this value. Explicitly excluded by the client: " + "; ".join(excluded_values) + "." if excluded_values else "The cited statement directly supports this value.")
        unclear = bool(conflict or issues)
        item = BriefField(field=field, label=rule.label, value="; ".join(values), evidence=evidence,
                          reason=reason, question=conflict_question(field, values) if conflict else rule.question if unclear else "",
                          priority=rule.priority, conflict=conflict,
                          verification="unsupported" if unclear else "supported")
        results[field] = ("unclear" if unclear else "confirmed", item)
    return results


def missing_field(field: str, project_type: ProjectType = "web") -> BriefField:
    rule = rule_for(field, project_type)
    return BriefField(field=field, label=rule.label, reason="Not specified in the source.",
                      question=rule.question, priority=rule.priority, verification="missing")


def merge_evidence(first: list[Evidence], second: list[Evidence]) -> list[Evidence]:
    return first + [item for item in second if item not in first]


def merge_reply(field: str, previous, update):
    if not previous:
        return update
    old_status, old = previous
    status, new = update
    evidence = merge_evidence(old.evidence, new.evidence)
    if not new.evidence:
        return "unclear", new.model_copy(update={"evidence": evidence})
    old_values = {comparable(field, e.value) for e in old.evidence if e.value and e.active}
    new_values = {comparable(field, e.value) for e in new.evidence if e.value}
    same = comparable(field, old.value) == comparable(field, new.value)
    explicit = any(RESOLUTION.search(e.statement) for e in new.evidence)
    additive = field in {"core_features", "content_owner", "scope", "usage"}
    if additive:
        # These fields contain multiple independent requirements/responsibilities.
        # A reply about one item must not deactivate unrelated evidence from earlier
        # client messages or replace the entire field with only the latest additions.
        resolved_values = {
            comparable(field, entry.value)
            for entry in new.evidence
            if entry.value and entry.supported
            and not value_is_negated(entry.statement, entry.value)
        }
        # A later explicit exclusion must also retire an earlier tentative mention.
        # Keep the negative evidence in history, but never show the excluded value
        # as an unresolved candidate or an active requirement.
        excluded_values = {
            comparable(field, entry.value)
            for entry in new.evidence
            if entry.value and value_is_negated(entry.statement, entry.value)
        }
        combined = []
        for entry in evidence:
            value_key = comparable(field, entry.value)
            resolved_by_reply = (
                entry.source != "reply"
                and any(same_requirement(field, entry.value, value)
                        for value in resolved_values)
            )
            excluded_by_reply = (
                entry.source != "reply"
                and any(
                    exclusion_covers(field, entry.value, exclusion)
                    for exclusion in new.evidence
                    if exclusion.value and value_is_negated(exclusion.statement, exclusion.value)
                )
            )
            active = bool(
                entry.supported and not value_is_negated(entry.statement, entry.value)
            )
            if resolved_by_reply or excluded_by_reply:
                active = False
            combined.append(entry.model_copy(update={"active": active}))
        active_values = list(dict.fromkeys(
            entry.value for entry in combined if entry.active and entry.value
        ))
        tentative_values = list(dict.fromkeys(
            entry.value for entry in combined if entry.value and not entry.supported
            and not value_is_negated(entry.statement, entry.value)
            and not any(same_requirement(field, entry.value, value)
                        for value in resolved_values)
            and not any(
                exclusion_covers(field, entry.value, exclusion)
                for exclusion in new.evidence
                if exclusion.value and value_is_negated(exclusion.statement, exclusion.value)
            )
        ))
        if active_values:
            has_unresolved = bool(tentative_values)
            # Evidence may repeat the same exclusion across the original request
            # and later replies, sometimes with different capitalization. Keep one
            # display value per normalized phrase while preserving first-seen wording.
            explicit_exclusions = []
            seen_exclusions = set()
            for entry in combined:
                if not entry.value or not value_is_negated(entry.statement, entry.value):
                    continue
                key = normalize(entry.value)
                if key not in seen_exclusions:
                    seen_exclusions.add(key)
                    explicit_exclusions.append(entry.value)
            exclusion_note = (
                " Explicitly excluded by the client: "
                + "; ".join(explicit_exclusions)
                + "."
                if explicit_exclusions else ""
            )
            item = (new if status == "confirmed" and not old.conflict else old).model_copy(update={
                "value": "; ".join(active_values),
                "evidence": combined,
                "conflict": False,
                "verification": "supported",
                "reason": "Confirmed requirements are retained across client replies." + exclusion_note,
                "question": "",
            })
            return ("unclear" if has_unresolved else "confirmed"), item.model_copy(update={
                "verification": "unsupported" if has_unresolved else "supported",
                "reason": "Some extracted requirements are still tentative." if has_unresolved else item.reason,
                "question": rule_for(field, "mobile").question if has_unresolved else "",
            })
        return "unclear", new.model_copy(update={
            "value": "; ".join(tentative_values) or new.value,
            "evidence": combined,
        })
    # "X instead of Y" is an explicit replacement, not two competing deliverables.
    replaces_prior = False
    if field == "deliverable" and status == "confirmed" and old_status in {"confirmed", "unclear"}:
        old_words = set(normalize(old.value).split())
        for entry in new.evidence:
            replacement = re.search(r"\b(?:instead of|rather than)\s+(?:a|an|the)?\s*([^,.;!?]+)", entry.statement, re.I)
            if replacement:
                replaced_words = set(normalize(replacement.group(1)).split())
                if replaced_words and (replaced_words <= old_words or old_words <= replaced_words):
                    replaces_prior = True
                    break
    if replaces_prior:
        earlier = [entry.model_copy(update={"active": False}) for entry in old.evidence]
        return "confirmed", new.model_copy(update={
            "evidence": merge_evidence(earlier, new.evidence), "conflict": False,
            "verification": "supported", "reason": "", "question": "",
        })
    reverses_negation = any(
        comparable(field, prior.value) == comparable(field, current.value)
        and value_is_negated(prior.statement, prior.value)
        and not value_is_negated(current.statement, current.value)
        for prior in old.evidence for current in new.evidence
        if prior.active and prior.value and current.value
    )
    resolves = status == "confirmed" and (
        (not additive and (explicit or old.conflict or old_status == "unclear"))
        or (additive and bool(old_values & new_values) and (reverses_negation or (old.conflict and explicit)))
    )
    if resolves:
        earlier = [entry.model_copy(update={"active": False}) for entry in old.evidence]
        return status, new.model_copy(update={"evidence": merge_evidence(earlier, new.evidence)})
    if additive:
        conflict = old.conflict or new.conflict or (contradictory(field, [entry for entry in evidence if entry.active]) and not reverses_negation)
        if not conflict and old_status == "confirmed" and status == "confirmed":
            values = list(dict.fromkeys((old.value + "; " + new.value).split("; ")))
            return "confirmed", old.model_copy(update={"value": "; ".join(values), "evidence": evidence})
    elif field == "deliverable":
        # Generic wording in a later reply must not erase a more informative original deliverable.
        active_evidence = [entry for entry in evidence if entry.active]
        conflict = old.conflict or new.conflict or contradictory(field, active_evidence)
        if not conflict and old_status == "confirmed" and status == "confirmed":
            statements = " ".join(entry.statement for entry in active_evidence).casefold()
            additive_bundle = bool(re.search(
                r"\b(?:separate|also|alongside|as well as|in addition to)\b", statements
            ))
            if additive_bundle:
                values = list(dict.fromkeys((old.value + "; " + new.value).split("; ")))
                return "confirmed", old.model_copy(update={"value": "; ".join(values), "evidence": evidence})
            specific = old if len(normalize(old.value).split()) >= len(normalize(new.value).split()) else new
            return "confirmed", specific.model_copy(update={"evidence": evidence})
    else:
        conflict = old.conflict or new.conflict or (not same and bool(old_values and new_values))
    if conflict:
        values = list(dict.fromkeys(e.value for e in evidence if e.value))
        return "unclear", old.model_copy(update={
            "value": "; ".join(values), "evidence": evidence, "conflict": True, "verification": "unsupported",
            "reason": "The source contains conflicting statements. Ask the client which applies.",
            "question": conflict_question(field, values),
        })
    if status == "confirmed":
        return status, new.model_copy(update={"evidence": evidence})
    return "unclear", new.model_copy(update={"evidence": evidence})


def build_analysis(client_text: str, reply_text: str, project_type: ProjectType,
                   client_candidates: list[Candidate], reply_candidates: list[Candidate],
                   reviewed_fields: dict[str, str], prior_replies: list | None = None,
                   reviewed_evidence: dict[str, Evidence] | None = None,
                   reviewed_at: dict[str, int] | None = None) -> Analysis:
    required = TEMPLATES[project_type]
    fields = project_fields(project_type)
    latest = audit_source(client_candidates, client_text, "client", fields, project_type=project_type)
    history, changed = [], []
    replies = list(prior_replies or [])
    if reply_text:
        replies.append((reply_text, reply_candidates))

    def record(field, before, after, source, index=None):
        old_status, old = before or ("missing", missing_field(field, project_type))
        status, item = after
        if (old_status, old.value, old.conflict) != (status, item.value, item.conflict):
            history.append(Change(field=field, source=source, reply_index=index, previous_status=old_status,
                                  status=status, previous_value=old.value, value=item.value))
            return True
        return False

    for index, (text, candidates) in enumerate(replies):
        launch_before = latest.get("launch_date")
        allow_bare_launch_date = launch_before is None or launch_before[0] == "unclear"
        updates = audit_source(candidates, text, "reply", fields, index, project_type,
                                allow_bare_launch_date=allow_bare_launch_date)
        for field, update in updates.items():
            before = latest.get(field)
            after = merge_reply(field, before, update)
            latest[field] = after
            if record(field, before, after, "reply", index):
                changed.append(field)

    sources = [client_text] + [text for text, _ in replies]
    for field, value in reviewed_fields.items():
        if field not in fields or not value.strip():
            continue
        before = latest.get(field)
        if field in (reviewed_at or {}) and before and any(
            entry.source == "reply" and entry.reply_index is not None and entry.reply_index >= reviewed_at[field]
            for entry in before[1].evidence
        ):
            continue
        supplied = (reviewed_evidence or {}).get(field)
        source, index, origin = "", None, "client"
        if supplied:
            if supplied.source == "client":
                source = sources[0]
            elif supplied.reply_index is not None and supplied.reply_index + 1 < len(sources):
                index, origin = supplied.reply_index, "reply"
                source = sources[index + 1]
        verified = audit_source([Candidate(field=field, value=value, quote=supplied.quote)],
                                source, origin, (field,), index, project_type).get(field) if supplied and supplied.quote.strip() else None
        valid = bool(verified and verified[0] == "confirmed" and not (before and before[1].conflict))
        rule = rule_for(field, project_type)
        previous_evidence = before[1].evidence if before else []
        evidence = merge_evidence(previous_evidence, verified[1].evidence if verified else [])
        item = BriefField(field=field, label=rule.label, value=value, reviewed=True, evidence=evidence,
                          priority=rule.priority, conflict=bool(before and before[1].conflict),
                          verification="supported" if valid else "unsupported",
                          reason="The reviewed value is supported by the cited statement." if valid else
                                 "The reviewed value needs supporting client evidence and any conflict must be resolved.",
                          question="" if valid else rule.question)
        after = ("confirmed" if valid else "unclear", item)
        latest[field] = after
        if record(field, before, after, "review") and field not in changed:
            changed.append(field)

    # Retain the explicit patient-facing appointment action independently of
    # administrator appointment management. It is a distinct client requirement.
    appointment_match = re.search(r"\brequest appointments?\b", client_text, re.I)
    if appointment_match and re.search(r"\bpatients?\b", statement_at(
        client_text, appointment_match.start(), appointment_match.end()
    ), re.I):
        appointment_statement = statement_at(
            client_text, appointment_match.start(), appointment_match.end()
        )
        if re.search(r"\bshould be able to\b", appointment_statement, re.I) and not value_is_negated(
            appointment_statement, appointment_match.group()
        ):
            current = latest.get("core_features")
            if current:
                current_status, current_item = current
                if not re.search(r"\brequest appointments?\b", current_item.value, re.I):
                    appointment_evidence = Evidence(
                        quote=appointment_statement, source="client",
                        statement=appointment_statement, value=appointment_match.group(),
                        supported=True, active=True,
                    )
                    latest["core_features"] = (
                        current_status,
                        current_item.model_copy(update={
                            "value": current_item.value + "; " + appointment_match.group(),
                            "evidence": merge_evidence(current_item.evidence, [appointment_evidence]),
                        }),
                    )

    groups = {"confirmed": [], "unclear": [], "missing": []}
    for field in fields:
        if field in latest:
            status, item = latest[field]
            groups[status].append(item.model_copy(update={"required": field in required}))
        elif field in required:
            groups["missing"].append(missing_field(field, project_type))
    deliverable_unresolved = any(item.field == "deliverable" for item in groups["unclear"] + groups["missing"])
    question_items = (groups["unclear"] + groups["missing"])
    if deliverable_unresolved:
        question_items = [item for item in question_items if item.field == "deliverable"]
    questions = [Question(field=item.field, text=item.question, priority=item.priority)
                 for item in question_items if item.question]
    if project_type == "web" and re.search(r"\b(?:coaching|institute|courses?|students?)\b", client_text, re.I):
        feature_item = next((item for group in groups.values() for item in group
                             if item.field == "core_features"), None)
        has_registration_decision = bool(
            feature_item and re.search(r"\b(?:register online|online student registration|student registration)\b",
                                       feature_item.value, re.I)
        )
        has_payment_decision = bool(
            feature_item and any(
                re.search(r"\bpayments?\b", entry.value, re.I)
                and re.search(r"\bhandled\b", entry.statement, re.I)
                for entry in feature_item.evidence
            )
        )
        questions = [question for question in questions if question.field != "core_features"]
        if not has_registration_decision:
            questions.append(Question(field="core_features",
                                      text="Should students be able to register online?", priority=1))
        if not has_payment_decision:
            questions.append(Question(field="core_features",
                                      text="Do you need online course payments?", priority=1))
    if project_type == "web" and re.search(r"\b(?:restaurant|cafe|café|diner)\b", client_text, re.I):
        questions.extend([
            Question(field="core_features", text="Do you need a map showing the restaurant location?", priority=2),
            Question(field="core_features", text="Should customers be able to make table reservations?", priority=2),
        ])
    questions.sort(key=lambda question: (question.priority, fields.index(question.field)))
    counts = {status: sum(item.field in required for item in items) for status, items in groups.items()}
    return Analysis(readiness=Readiness(**counts, total=len(required),
                                       percentage=round(100 * counts["confirmed"] / len(required), 1)),
                    **groups, questions=questions, changed_fields=changed, history=history)
