"""Job titles: the kind of work, the level, and how close two titles are."""

import re

# In order: the first pattern that fits decides. (kind of work, wider field, pattern)
_KINDS = [
    ("hr", "hr", r"\bhr\b|human resource|talent|recruit"),
    ("security", "tech", r"security|\bsoc\b|penetration|ethical hack"),
    ("teaching", "teaching", r"lecturer|teacher|tutor|instructor|learning advis"),
    ("marketing", "marketing", r"marketing|martech|\bseo\b|social media|campaign|\bbrand|content writ|copywrit"),
    ("finance", "finance", r"accountant|accounting|\baccounts\b|bookkeep|financ|audit|\btax\b|payroll"),
    ("sales", "sales", r"\bsales\b|business development|account (?:manager|executive)|customer (?:service|support|success)|deal desk|telesales"),
    ("product", "product", r"product (?:manager|owner|portfolio)|business (?:systems |operations )?analyst|functional analyst|project (?:manage|coordinat)|scrum|delivery manager"),
    ("quality", "tech", r"\bqa\b|quality assurance|\btest(?:er|ing)?\b|\bsdet\b"),
    ("data", "tech", r"\bdata\b|machine learning|\bml\b|\bai\b|\bbi\b|analytics"),
    ("infrastructure", "tech", r"devops|\bsre\b|reliability|cloud|network|systems? (?:engineer|admin)|infrastructure|platform engineer|database admin"),
    ("support", "tech", r"it support|technical support|help ?desk|service desk|support (?:engineer|specialist|technician)|technician|\bit (?:executive|assistant|officer|services)|centrali[sz]ed services"),
    ("software", "tech", r"software|developer|programmer|full[- ]?stack|back[- ]?end|front[- ]?end|\bweb\b|mobile app|android|\bios\b|integration engineer|deployed engineer|technical lead|tech lead"),
    ("business systems", "tech", r"\bifs\b|\berp\b|\bsap\b|\beam\b|solutions? architect|servicenow"),
    ("design", "design", r"design|\bui\b|\bux\b|video|creative|animator|illustrator|photograph"),
    ("administration", "administration", r"\badmin|office assistant|secretary|receptionist|clerk|data entry|maintenance officer"),
]  # fmt: skip
_COMPILED = [(kind, field, re.compile(pattern, re.I)) for kind, field, pattern in _KINDS]
_LEVELS = [
    (0, "an entry-level", r"\b(intern(?:ship)?|trainee|graduate|apprentice|entry[- ]level)\b"),
    (6, "a lead or management", r"\b(lead|principal|head|director|chief|vp|vice president|architect|manager)\b"),
    (4, "a senior", r"\b(senior|sr|snr|l3|level 3|level 4)\b"),
    (0, "a junior", r"\b(junior|jr|assistant|associate|l1|level 1)\b"),
]  # fmt: skip
_FILLER = frozenset(
    "senior,sr,snr,junior,jr,lead,principal,intern,internship,trainee,"
    "graduate,associate,staff,head,chief,the,a,an,of,and,for,in,to,at,"
    "level,l1,l2,l3,i,ii,iii,remote,contract,hybrid,full,part,time".split(",")
)
_GENERIC = frozenset(
    "engineer,manager,executive,officer,assistant,analyst,specialist,consultant,"
    "developer,coordinator,administrator".split(",")
)


def kind_of_work(title: str) -> tuple[str, str] | None:
    """(kind, wider field), or None when the title does not say."""
    return next(((kind, field) for kind, field, rule in _COMPILED if rule.search(title)), None)


def usual_years(title: str) -> tuple[int, str] | None:
    """Experience usually expected for the level in a title. Only a rule of thumb."""
    for years, name, rule in _LEVELS:
        if re.search(rule, title, re.I):
            return years, name
    return None


def _words(title: str) -> set[str]:
    words = re.findall(r"[^\W_]+(?:[+#]+)?", re.sub(r"\([^)]*\)", " ", title).casefold())
    return {word for word in words if word not in _FILLER}


def closeness(wanted: str, title: str) -> float | None:
    """From 0 (unrelated) to 1 (the same job). None when the titles cannot be compared."""
    first, second = _words(wanted), _words(title)
    if first and first <= second and not first <= _GENERIC:
        return 1.0
    one, two = kind_of_work(wanted), kind_of_work(title)
    if one is None or two is None:
        if (first & second) - _GENERIC:
            return 0.5
        # A known kind of work was wanted, and nothing in this title points to it.
        return None if one is None else 0.2
    if one[0] == two[0]:
        return 0.8
    return 0.4 if one[1] == two[1] else 0.0
