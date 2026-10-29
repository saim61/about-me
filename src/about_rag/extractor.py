"""Read a PDF straight into markdown-like text, in memory, ready for the chunker.

Headings are recognised by font size: a line noticeably larger than the body text (the
most common size) becomes a "## " heading. Bullet glyphs become "- " list items, wrapped
lines are joined back together, and a larger vertical gap starts a new paragraph.
Nothing is written to disk, so a new resume needs no intermediate file.
"""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

HEADING_RATIO = 1.1
BULLETS = ("•", "●", "▪", "◦", "■")
NUMBERED = re.compile(r"^\d{1,2}[.)]\s")


@dataclass(frozen=True)
class Line:
    text: str
    size: float
    top: float
    bottom: float
    page: int


def read_lines(path: Path) -> list[Line]:
    """Every text line of the PDF in reading order, with its font size and position."""
    lines: list[Line] = []
    with pdfplumber.open(path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            words = page.extract_words(extra_attrs=["size"], use_text_flow=True)
            current: list[dict] = []
            for word in words:
                if current and word["top"] > current[0]["bottom"] - 1:
                    lines.append(_line(current, page_number))
                    current = []
                current.append(word)
            if current:
                lines.append(_line(current, page_number))
    return lines


def _line(words: list[dict], page: int) -> Line:
    return Line(
        text=" ".join(w["text"] for w in words),
        size=max(w["size"] for w in words),
        top=min(w["top"] for w in words),
        bottom=max(w["bottom"] for w in words),
        page=page,
    )


def body_size(lines: list[Line]) -> float:
    """The font size used by the most words: the document's normal text."""
    sizes = Counter()
    for line in lines:
        sizes[round(line.size, 1)] += len(line.text.split())
    return sizes.most_common(1)[0][0] if sizes else 0.0


def to_markdown(lines: list[Line]) -> str:
    body = body_size(lines)
    blocks: list[str] = []
    previous: Line | None = None
    for line in lines:
        gap = line.top - previous.bottom if previous and previous.page == line.page else 0.0
        if line.size >= body * HEADING_RATIO:
            if blocks and blocks[-1].startswith("## ") and gap < body:
                blocks[-1] += " " + line.text
            else:
                blocks.append("## " + line.text)
        elif line.text.startswith(BULLETS):
            blocks.append("- " + line.text[1:].strip())
        elif NUMBERED.match(line.text):
            blocks.append(line.text)
        elif blocks and not blocks[-1].startswith("## ") and gap < body * 0.6:
            blocks[-1] += " " + line.text
        else:
            blocks.append(line.text)
        previous = line
    return "\n\n".join(blocks) + "\n"


def extract_markdown(path: Path) -> str:
    """The PDF at `path` as markdown-like text: headings, bullets, and paragraphs."""
    lines = read_lines(path)
    if not lines:
        raise ValueError(f"{path.name} has no extractable text (scanned PDF? needs OCR)")
    return to_markdown(lines)
