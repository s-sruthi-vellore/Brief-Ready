"""Project templates and conservative text patterns used by both extractors."""

import re
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class FieldRule:
    label: str
    question: str
    priority: int
    pattern: str
    context: str = ""


NUMBER = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve)"
MONEY_AMOUNT = r"(?:\\b\\d[\\d,]*(?:\\.\\d+)?\\s*(?:lakhs?|lacs?)\\b|[$£€₹]\s*\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?|\b(?:USD|GBP|EUR|INR|Rs\.?)\s*\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?|\b\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?\s*(?:INR|USD|GBP|EUR)\b)"
RANGE_END = r"(?:(?:[$£€₹]|USD|GBP|EUR|INR)\s*)?\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?"
RULES = {
    "deliverable": FieldRule("Deliverable", "What exactly should we deliver?", 1,
        r"\b(?:(?:modern|responsive|new|simple|online|e-commerce|ecommerce|bakery|restaurant|booking|portfolio|business|retail|educational|healthcare|logistics|mobile|brand)\s+){0,3}(?:dental clinic site|clinic website|clinic site|website|web site|web app(?:lication)?|web portal|landing page|online store|admin dashboard|mobile app(?:lication)?|app(?:lication)?|logo|brand identity|branding kit)\b"),
    "core_features": FieldRule("Core features", "Which features or assets are required for the first release?", 1,
        r"\b(?:view cakes|browse cakes|check prices|view (?:the )?menu|restaurant timings?|opening hours?|business hours?|table reservations?|reserve tables?|order online|view available courses|browse available courses|read about teachers|teacher information|contact us|contact the institute|register online|online student registration|student registration|online ordering|online payments?|online course payments?|payment processing|payments?(?=\s+will\s+be\s+handled)|home delivery|admin panels?|manage cakes(?: and prices)?|track (?:their|the) orders?|track orders?|order tracking|real[- ]time (?:truck )?tracking|track(?:ing)? trucks in real time|standard reporting|reporting dashboard|analytics dashboard|user (?:login|registration|accounts?)|log[- ]?in|booking system|appointment booking|product listings?|customer logins?|shopping cart|product search|add items? to (?:their|the) cart|add (?:products?|items?) to (?:their|the) cart|push notifications?|maps?|logo design|business cards?|social media templates?|menu management|search functionality|search(?: for)? (?:products?|items?)|inventory management|manage inventory|customer accounts?|file uploads?|browse products?|product browsing|add (?:items? )?to (?:the )?cart|place orders?|order placement|track deliveries|delivery tracking|order status notifications?|order confirmation notifications?|update order status|manage delivery information|delivery information management|notifications?|view available doctors|available doctors|consultation timings?|request appointments?|request an appointment|appointment requests?|doctor accounts?|separate accounts?|view (?:their )?schedules?|manage doctors, patients and appointments|manage doctors|manage patients|manage appointments|approve or reject appointment requests?|email notifications?|product management|order management|manage products|manage orders|inventory|upi|cash on delivery|card payments?|debit cards?|credit cards?)\b"),
    "compatibility": FieldRule("Device compatibility", "Which devices or screen sizes must the website support?", 2,
        r"\b(?:mobile phones?|mobile devices?|mobile[- ]friendly|works? on (?:mobile phones?|mobile devices?|mobile|phones?|tablets?)|responsive(?: design| layout| website)?|desktop and mobile|mobile and desktop)\b"),
    "design_style": FieldRule("Design style", "Can you share brand guidelines or a design reference?", 3,
        r"\b(?:simple design|[a-z]+(?:\s+and\s+[a-z]+)?\s+theme|colou?r (?:scheme|palette)|modern|minimalist|minimal|sleek|clean|bold|elegant|beautiful|friendly|professional|playful|luxury|traditional|(?:brand|design) guidelines|https?://[^\s,;]+)\b"),
    "launch_date": FieldRule("Completion timeline", "What completion date or timeline should we plan for?", 1,
        rf"\b(?:{NUMBER}[- ](?:business[- ])?(?:days?|weeks?|months?)|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)(?:,?\s+\d{{4}})?|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?|\d{{4}})(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)\b",
        r"\b(?:launch|deadline|deliver(?:y)?|due|finish|complet(?:e|ed|ion)|go live|go-live|release|within|by)\b"),
    "budget": FieldRule("Budget", "What budget or budget range should we work within?", 1,
        rf"(?:(?:around|about|approximately|up to|under|at most)\s+)?(?:\bbetween\s+{MONEY_AMOUNT}\s+and\s+{RANGE_END}|{MONEY_AMOUNT}(?:\s*(?:to|[-–—])\s*{RANGE_END})?)",
        r"\b(?:budget|cost|costs|spend|spending|price|pricing|funding|allocate|allocated|cap|maximum|max)\b"),
    "content_owner": FieldRule("Content ownership", "Who will supply the copy, images, and brand assets?", 2,
        r"\b(?:we|I|you|our team|your team|the client|client|the agency|agency|the designer|designer)\s+(?:will|shall|must|should|can|need to|are to)\s+(?:provide|supply|write|create|produce|deliver|own|handle|prepare|be responsible for)\s+[^,.;!?]+|\b(?:content|copy|text|photos?|images?|assets?)\s+(?:I|we|hum|client|agency)\s+(?:will\s+)?(?:provide|supply|write|create|produce|deliver|handle)(?:\s+kar(?:enge|unga|ungi))?\b|\b(?:we|our team|I)\s+expect\s+(?:your|the)\s+team\s+to\s+(?:write|create|prepare|produce|provide)\s+[^,.;!?]+"),
    "page_count": FieldRule("Page count", "How many pages should the website include?", 2,
        rf"\b{NUMBER}\s+(?:web\s+)?pages?\b"),
    "platform": FieldRule("Target platforms", "Should the app support iOS, Android, or both?", 2,
        r"\b(?:both (?:iOS and Android|Android and iOS)|iOS and Android|Android and iOS|both platforms|iOS|Android|cross[- ]platform)\b"),
    "usage": FieldRule("Brand usage", "Where will the brand assets be used?", 2,
        r"\b(?:packaging|print materials|digital marketing|social media|website and print|retail signage|signage|product labels)\b",
        r"\b(?:for|used|usage|across|on|in)\b"),
    "scope": FieldRule("Scope", "Which work is included in and excluded from the scope?", 1,
        r"\bscope\s+(?:includes?|excludes?|is limited to|covers?)\s+[^.;!?\n]+",
        r"\bscope\b"),
}

TEMPLATES = {
    "web": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "page_count"),
    "mobile": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "platform"),
    "branding": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "usage"),
}
OPTIONAL_FIELDS = ("scope", "compatibility")

PROJECT_COPY = {
    "mobile": {
        "core_features": ("App features", "Which features are essential for the first app release?"),
        "design_style": ("App design direction", "What visual style or design reference should the app follow?"),
        "content_owner": ("Content and assets", "Who will provide the app copy, images, and other assets?"),
    },
    "branding": {
        "core_features": ("Brand assets", "Which brand assets are needed: logo, colours, typography, guidelines, or templates?"),
        "design_style": ("Brand personality and style", "What brand personality and visual direction should the identity convey?"),
        "content_owner": ("Existing brand materials", "Who will provide existing brand materials, copy, and reference assets?"),
        "usage": ("Brand usage", "Where will the identity be used: digital, print, packaging, signage, or social media?"),
    },
}


def rule_for(field, project_type):
    """Return project-specific labels and clarification prompts."""
    rule = RULES[field]
    label, question = PROJECT_COPY.get(project_type, {}).get(field, (rule.label, rule.question))
    return replace(rule, label=label, question=question)


def project_fields(project_type):
    return TEMPLATES[project_type] + OPTIONAL_FIELDS

STYLE_REFERENCE = re.compile(r"https?://[^\s,;]+|\b(?:brand|design) guidelines\b|\b(?:simple design|[a-z]+(?:\s+and\s+[a-z]+)?\s+theme|colou?r (?:scheme|palette))\b", re.I)
CONTENT_WORDS = re.compile(r"\b(?:content|copy|text|photos?|photography|images?|assets?|logo|branding|menu|descriptions?)\b", re.I)
FEATURE_LIST = re.compile(r"\b(?:features?|functionality)\s*(?:will include|includes?|are|:)\s*([^.;!?\n]+)", re.I)


def explicit_features(text: str):
    """Yield named features from an explicitly labelled feature list."""
    for match in FEATURE_LIST.finditer(text):
        for value in re.split(r",\s*|\s+and\s+", match.group(1)):
            value = value.strip()
            if 1 < len(value) <= 120:
                yield value


def field_matches(field: str, text: str):
    """Find literal candidates; semantic context is audited against the full quote later.

    Do not discard negative, tentative, or reference mentions here. The quote checker
    needs those candidates to classify them as unclear/excluded rather than silently
    turning them into missing fields. In particular, it validates a candidate against
    candidate.value alone, so context-dependent filters here cause false negatives.
    """
    rule = RULES[field]
    for match in re.finditer(rule.pattern, text, re.I):
        if field == "deliverable" and match.group().casefold() in {"app", "application"} and text.strip().casefold() != match.group().casefold():
            if not re.search(r"\b(?:need|want|create|design|build|deliver|produce|make)\s+(?:a |an |the )?$", text[:match.start()], re.I):
                continue
        if field == "deliverable" and match.group().casefold() == "logo" and text.strip().casefold() != "logo":
            if not re.search(r"\b(?:need|want|create|design|build|deliver|produce|make)\s+(?:a |an |the )?$", text[:match.start()], re.I):
                continue
        if field == "content_owner" and not CONTENT_WORDS.search(match.group()):
            continue
        if field == "platform" and match.group().casefold() in {"android", "ios"}:
            if re.search(r"\b(?:android\s+and\s+ios|ios\s+and\s+android|both\s+platforms)\b", text, re.I):
                continue
        yield match
