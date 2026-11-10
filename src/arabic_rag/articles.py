"""Split legal text (Labor Law, regulations) into one chunk per article.

Legal questions are answered by a specific article, and a good answer cites it
("نظام العمل، المادة 77"). Splitting on article headings keeps each article whole
and gives every chunk its article label as metadata.

Headings seen in Saudi legal text: "المادة الأولى", "المادة (77)", "المادة 77",
"المادة السابعة والسبعون". A heading sits on its own line, optionally ending with ":".
"""
from dataclasses import dataclass
import re

ARTICLE_HEAD = re.compile(
    r"^[ \t]*(المادة[ \t]+(?:\([ \t]*[0-9٠-٩]+[ \t]*\)|[0-9٠-٩]+|[^\n:0-9]{2,40}?))[ \t]*:?[ \t]*$",
    re.MULTILINE,
)


@dataclass
class Article:
    label: str  # the heading as written, e.g. "المادة (77)"
    text: str  # article body, heading excluded


def split_articles(text: str) -> list[Article]:
    """Return one Article per heading; text before the first heading is dropped."""
    heads = list(ARTICLE_HEAD.finditer(text))
    out = []
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[m.end():end].strip()
        if body:
            out.append(Article(label=m.group(1).strip(), text=body))
    return out
