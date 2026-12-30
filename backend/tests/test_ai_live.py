"""Optional: reads the sample invoices with the real AI. Costs a few cents. Run with

docker compose exec -e RUN_AI_TESTS=1 api pytest tests/test_ai_live.py
"""

import json
import os
from pathlib import Path

import pytest

from app.ai.client import get_invoice_ai

FIXTURES = Path(__file__).parents[1] / "fixtures"

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_AI_TESTS"), reason="set RUN_AI_TESTS=1")


@pytest.mark.parametrize(
    ("name", "media_type"),
    [("invoice_hebrew.pdf", "application/pdf"), ("invoice_photo.jpg", "image/jpeg")],
)
def test_reads_the_samples(name, media_type):
    ai = get_invoice_ai()
    assert ai, "ANTHROPIC_API_KEY is not set"
    path = FIXTURES / name
    expected = json.loads(path.with_suffix(".json").read_text())
    got = ai.read_invoice(path.read_bytes(), media_type).output.model_dump(mode="json")
    for key in ("document_type", "invoice_number", "invoice_date", "prices_include_vat"):
        assert got[key] == expected[key], key
    numbers = ("is_wine", "quantity", "unit_cost", "line_total")

    def values(line):
        return [None if line[n] is None else float(line[n]) for n in numbers]

    wines = [[values(x) for x in reading["lines"] if x["is_wine"]] for reading in (got, expected)]
    assert wines[0] == wines[1]
