"""Fixture PDFs in tests/fixtures were rendered with scripts/make_pdf.render from tiny
markdown files: no_headings.pdf (two paragraphs and a list, no headings) and blank.pdf
(a page with no text, like a scanned PDF)."""

import re
from pathlib import Path

import pytest

from about_rag.config import Settings
from about_rag.extractor import Line, body_size, extract_markdown, to_markdown

PDF = Settings(_env_file=None).raw_data_dir / "about_saeem.pdf"
FIXTURES = Path(__file__).parent / "fixtures"


def line(text: str, size: float = 10.0, top: float = 0.0, page: int = 1) -> Line:
    return Line(text=text, size=size, top=top, bottom=top + size, page=page)


@pytest.fixture(scope="module")
def text() -> str:
    return extract_markdown(PDF)


def test_headings_are_found_by_font_size(text):
    headings = re.findall(r"^## (.+)$", text, re.MULTILINE)
    assert "Quick Facts About Saeem" in headings
    assert "Saeem's Career Timeline" in headings
    assert "Podium — Real-Time Leaderboard System (Go)" in headings


def test_bullets_become_list_items(text):
    assert "- Full name: Saeem Mehmood Sadiq" in text


def test_numbered_items_stay_on_their_own_lines(text):
    assert "\n\n5. InvoZone: Software Engineer (Hybrid), December 2020 – May 2022" in text


def test_wrapped_lines_are_joined_into_one_paragraph(text):
    assert "He has worked across real-time systems, iGaming, ticketing platforms" in text


def test_body_size_is_the_most_common_size():
    lines = [line("one two three"), line("four five six seven"), line("Big Heading", 14.0)]
    assert body_size(lines) == 10.0


def test_to_markdown_marks_large_lines_as_headings_and_joins_wrapped_text():
    lines = [
        line("Experience", 14.0, top=0),
        line("Saeem led a team", top=20),
        line("of ten engineers.", top=31),
        line("• Wrote tests", top=50),
    ]
    assert to_markdown(lines) == (
        "## Experience\n\nSaeem led a team of ten engineers.\n\n- Wrote tests\n"
    )


def test_pdf_without_headings_still_extracts_paragraphs_and_bullets():
    text = extract_markdown(FIXTURES / "no_headings.pdf")
    assert "## " not in text
    assert text.startswith("Jane Doe is a data engineer based in Berlin.")
    assert "- Built an ETL pipeline for sales data" in text


def test_pdf_without_text_is_rejected():
    with pytest.raises(ValueError, match="no extractable text"):
        extract_markdown(FIXTURES / "blank.pdf")
