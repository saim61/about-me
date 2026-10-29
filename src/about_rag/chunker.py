"""Split documents into chunks for embedding and retrieval.

PDFs are read straight into markdown-like text by `extractor.py`; no intermediate file
is written. Two strategies are kept side by side so they can be compared in evaluation:

- `chunk_by_headings`: structural. One chunk per section, heading included. A section
  longer than `max_words` is split at paragraph boundaries, each part keeping the
  heading, so a resume with long sections or no detectable headings still chunks well.
- `chunk_fixed_size`: a sliding window of N words with overlap, ignoring structure.

Inspect the output with: uv run python -m about_rag.chunker [--strategy fixed]
"""

import argparse
import re
import statistics
from dataclasses import dataclass
from pathlib import Path

from about_rag.config import get_settings
from about_rag.extractor import extract_markdown

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
TOKEN = re.compile(r"\S+")
MAX_WORDS = 60
ORDERED_LIST_LIMIT = 4
NUMBERED = re.compile(r"^\d{1,2}[.)]\s")


@dataclass(frozen=True)
class Chunk:
    """A piece of a document plus the metadata needed to trace it back."""

    text: str
    source: str
    index: int
    section: str | None = None

    @property
    def token_count(self) -> int:
        return len(TOKEN.findall(self.text))


def source_files() -> list[Path]:
    """The PDFs that make up the knowledge base."""
    return sorted(get_settings().raw_data_dir.glob("*.pdf"))


def _units(body: str) -> list[str]:
    """Paragraphs, except that a numbered list and its lead-in line form one unit.

    A numbered list is an order ("1. latest job ... 5. first job"); split in half, neither
    half can answer "what came first?".
    """
    units: list[str] = []
    for paragraph in (p.strip() for p in body.split("\n\n")):
        if not paragraph:
            continue
        previous = units[-1].split("\n\n")[-1] if units else ""
        if NUMBERED.match(paragraph) and (NUMBERED.match(previous) or previous.endswith(":")):
            units[-1] += "\n\n" + paragraph
        else:
            units.append(paragraph)
    return units


def _split_body(body: str, max_words: int) -> list[str]:
    """Group units into parts of at most `max_words`.

    A numbered list may exceed the limit (up to ORDERED_LIST_LIMIT times it) to stay whole;
    any other unit that is too long is cut by words.
    """
    parts: list[str] = []
    current: list[str] = []
    count = 0
    for unit in _units(body):
        words = TOKEN.findall(unit)
        if len(words) > max_words:
            if current:
                parts.append("\n\n".join(current))
                current, count = [], 0
            if "\n\n" in unit and len(words) <= ORDERED_LIST_LIMIT * max_words:
                parts.append(unit)
            else:
                parts.extend(
                    " ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)
                )
            continue
        paragraph = unit
        if current and count + len(words) > max_words:
            # A lead-in like "His jobs, most recent first:" belongs with what follows it.
            carried = [current.pop()] if current[-1].endswith(":") else []
            if current:
                parts.append("\n\n".join(current))
            current = carried
            count = sum(len(TOKEN.findall(p)) for p in carried)
        current.append(paragraph)
        count += len(words)
    if current:
        parts.append("\n\n".join(current))
    return parts


def chunk_by_headings(text: str, source: str, max_words: int = MAX_WORDS) -> list[Chunk]:
    """One chunk per section, from a heading up to the next heading.

    The heading stays inside the chunk so its words are embedded too. Sections with a
    heading but no body are dropped. Any heading level counts as a boundary.
    """
    headings = list(HEADING.finditer(text))

    sections: list[tuple[str | None, str, str]] = []
    preamble = text[: headings[0].start()] if headings else text
    if preamble.strip():
        sections.append((None, "", preamble.strip()))

    for i, match in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        body = text[match.end() : end].strip()
        if body:
            sections.append((match.group(2), match.group(0).strip(), body))

    chunks: list[Chunk] = []
    for title, heading_line, body in sections:
        for part in _split_body(body, max_words):
            chunk_text = f"{heading_line}\n\n{part}" if heading_line else part
            chunks.append(Chunk(chunk_text, source, len(chunks), title))
    return chunks


def chunk_fixed_size(text: str, source: str, size: int = 100, overlap: int = 20) -> list[Chunk]:
    """Windows of `size` words; each window repeats the last `overlap` words.

    Chunks are sliced from the original text, so line breaks and markdown survive.
    """
    if size <= 0:
        raise ValueError("size must be positive")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and smaller than size")

    tokens = list(TOKEN.finditer(text))
    chunks: list[Chunk] = []
    start = 0
    while start < len(tokens):
        end = min(start + size, len(tokens))
        chunk_text = text[tokens[start].start() : tokens[end - 1].end()]
        chunks.append(Chunk(text=chunk_text, source=source, index=len(chunks)))
        if end == len(tokens):
            break
        start = end - overlap
    return chunks


def chunk_file(path: Path, strategy: str = "structural", **options: int) -> list[Chunk]:
    """Extract a PDF and chunk it with the given strategy."""
    text = extract_markdown(path)
    if strategy == "structural":
        return chunk_by_headings(text, source=path.name, **options)
    if strategy == "fixed":
        return chunk_fixed_size(text, source=path.name, **options)
    raise ValueError(f"unknown strategy: {strategy}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Print the chunks of every PDF in data/raw.")
    parser.add_argument("--strategy", choices=["structural", "fixed"], default="structural")
    parser.add_argument("--size", type=int, default=100, help="fixed: words per chunk")
    parser.add_argument("--overlap", type=int, default=20, help="fixed: words shared")
    args = parser.parse_args()
    options = {"size": args.size, "overlap": args.overlap} if args.strategy == "fixed" else {}

    for path in source_files():
        chunks = chunk_file(path, args.strategy, **options)
        for chunk in chunks:
            print(f"\n===== #{chunk.index} | {chunk.section} | {chunk.token_count} words =====")
            print(chunk.text)

        counts = [c.token_count for c in chunks]
        print(f"\n----- {path.name}: {len(chunks)} chunks ({args.strategy}) -----")
        print(
            f"words per chunk: min {min(counts)}, median {statistics.median(counts)}, "
            f"max {max(counts)}"
        )


if __name__ == "__main__":
    main()
