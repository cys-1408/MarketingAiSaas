"""Draft-only content. Keep approved facts verbatim and constrain generated invitations."""

import re


def compose(brief, variant, fact, guideline):
    product = brief["product"]
    rules = (guideline + " " + brief.get("guidelines", "")).lower()
    banned = re.findall(r"(?:avoid|never use|do not use)\s+['\"]([^'\"]+)['\"]", rules)
    flags = []
    if any(term in variant.lower() for term in banned):
        flags.append("restricted phrase")
    if re.search(
        r"\b(best|fastest|guaranteed|free|discount|cheapest|only|always|never|safest|perfect|ultimate|premium|sale|limited|exclusive|save)\b|[%$\d]",
        variant,
        re.I,
    ):
        flags.append("possible unsupported claim")
    if len(variant.split()) > 12:
        flags.append("length")
    if "!" in variant and "exclamation" in rules:
        flags.append("punctuation")
    if not variant.strip():
        flags.append("empty variant")
    kind = brief.get("type")
    prompt = variant.strip() if not flags else "[Invitation withheld for review]"
    templates = {
        "Email subjects": prompt,
        "Email campaign": f"{prompt}\n\n{fact}\n\nExplore {product}",
        "Landing page": f"{product}\n{fact}\n\n{prompt}",
        "Advertising concept": f"Headline · {prompt}\nSupporting copy · {fact}",
        "Social copy": f"{prompt}\n{fact}",
        "Product messaging": f"{product}\n{fact}\n{prompt}",
    }
    return templates.get(kind, f"{fact}\n{prompt}"), (
        "Flagged · " + ", ".join(flags) if flags else "Automated wording checks passed"
    ) + " · human review required"
