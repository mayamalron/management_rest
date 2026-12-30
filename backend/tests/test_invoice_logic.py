"""Arithmetic, file checks, wine matching and the AI client: no database, no network."""

import io
import json
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import anthropic
import pytest
from PIL import Image

from app.ai.client import AIReply, ClaudeAI
from app.ai.errors import AIError
from app.ai.schemas import ExtractedInvoice, LineMatch, MatchResult
from app.models import DocumentType, Invoice, InvoiceLine, Wine, WineColor
from app.services import invoice_files
from app.services import invoice_math as calc
from app.services.invoice_files import InvalidFile, read_file
from app.services.wine_matching import LineToMatch, match_lines, normalize

FIXTURES = Path(__file__).parents[1] / "fixtures"
D = Decimal


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("₪1,234.50", D("1234.50")),
        ("12", D(12)),
        ("50-", D(-50)),
        ("-56.64", D("-56.64")),
        ("6 x 2", None),
        ("1e5", None),
        ("99999999999", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_number(text, value):
    assert calc.parse_number(text) == value


def _invoice(totals, **fields) -> Invoice:
    values = {"document_type": DocumentType.invoice, "prices_include_vat": False} | fields
    lines = [InvoiceLine(line_total=None if t is None else D(t)) for t in totals]
    return Invoice(lines=lines, **values)


def test_costs_are_before_vat():
    assert calc.net_cost(D("62.00"), _invoice([])) == D("62.00")
    with_vat = _invoice([], prices_include_vat=True)
    assert calc.net_cost(D("70.80"), with_vat) == D("60.00")  # 18% unless printed otherwise
    with_vat.vat_rate = D(17)
    assert calc.net_cost(D("70.80"), with_vat) == D("60.51")
    assert calc.net_cost(None, with_vat) is None


@pytest.mark.parametrize(
    ("invoice", "expected"),
    [
        (_invoice([100, 50], subtotal_amount=D(150)), []),
        (_invoice([100, 50], subtotal_amount=D("150.10")), []),
        (_invoice([100, 50], subtotal_amount=D(170)), ["lines_dont_add_up"]),
        (_invoice([118], subtotal_amount=D(100), total_amount=D(118), vat_amount=D(18)),
         ["lines_dont_add_up"]),
        (_invoice([118], prices_include_vat=True, subtotal_amount=D(100), total_amount=D(118),
                  vat_amount=D(18)), []),
        (_invoice([100, -10], subtotal_amount=D(90)), ["has_discount"]),
        (_invoice([100, None], subtotal_amount=D(150)), ["lines_without_total"]),
        (_invoice([100]), ["no_total"]),
        (_invoice([100], prices_include_vat=None, subtotal_amount=D(100)), ["vat_unknown"]),
        (_invoice([100], subtotal_amount=D(100), vat_amount=D(18), total_amount=D(150)),
         ["vat_doesnt_add_up"]),
        (_invoice([100], subtotal_amount=D(100), document_type=DocumentType.credit_note),
         ["is_credit_note"]),
    ],
)  # fmt: skip
def test_warnings(invoice, expected):
    assert calc.warnings(invoice) == expected


def test_line_check_allows_rounded_unit_prices():
    assert calc.line_adds_up(D(12), D("8.33"), D("100.00"))
    assert not calc.line_adds_up(D(12), D(62), D("774.00"))
    assert calc.line_adds_up(None, D(62), D(774))


def test_suggested_price():
    assert calc.suggest_price(D(62), D(3)) == D(185)
    few = [(D(200), D(50))] * 4
    assert calc.typical_markup(few) == D(3)
    assert calc.typical_markup([*few, (D(100), D(50)), (D(100), D(0))]) == D(4)


# --- Files -------------------------------------------------------------------------------


def _image(fmt: str, size=(300, 200), **options) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, fmt, **options)
    return out.getvalue()


def test_sample_files_become_page_images():
    pdf = read_file((FIXTURES / "invoice_hebrew.pdf").read_bytes())
    assert (pdf.media_type, len(pdf.pages)) == ("application/pdf", 1)
    assert Image.open(io.BytesIO(pdf.pages[0])).height == 2200
    assert read_file((FIXTURES / "invoice_photo.jpg").read_bytes()).media_type == "image/jpeg"


@pytest.mark.parametrize(
    ("fmt", "media_type"), [("PNG", "image/png"), ("HEIF", "image/heic"), ("JPEG", "image/jpeg")]
)
def test_images_are_recognised_by_content(fmt, media_type):
    file = read_file(_image(fmt))
    assert file.media_type == media_type
    assert Image.open(io.BytesIO(file.pages[0])).format == "JPEG"


def test_phone_photos_are_turned_upright():
    exif = Image.Exif()
    exif[0x0112] = 6  # taken with the phone held sideways
    page = read_file(_image("JPEG", (300, 200), exif=exif)).pages[0]
    assert Image.open(io.BytesIO(page)).size == (200, 300)


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"", "file_type_unsupported"),
        (b"<html><script>1</script>", "file_type_unsupported"),
        (_image("GIF"), "file_type_unsupported"),
        (b"%PDF-1.7 nothing here", "file_damaged"),
        (_image("PNG")[:80], "file_damaged"),
    ],
)
def test_bad_files_are_refused(data, code):
    with pytest.raises(InvalidFile) as e:
        read_file(data)
    assert e.value.code == code


def test_too_large_documents_are_refused(monkeypatch):
    monkeypatch.setattr(invoice_files, "MAX_PAGES", 0)
    with pytest.raises(InvalidFile, match="file_too_many_pages"):
        read_file((FIXTURES / "invoice_hebrew.pdf").read_bytes())
    monkeypatch.setattr(invoice_files, "MAX_PIXELS", 1000)
    with pytest.raises(InvalidFile, match="file_damaged"):
        read_file(_image("PNG"))


# --- Matching ----------------------------------------------------------------------------


def _wine(producer, name, color=WineColor.white, vintage=None, size=750) -> Wine:
    return Wine(
        id=uuid.uuid4(), producer=producer, name=name, color=color, vintage=vintage,
        bottle_size_ml=size,
    )  # fmt: skip


def _line(raw, producer=None, name=None, vintage=None, color="white", size=None) -> LineToMatch:
    return LineToMatch(raw, producer, name, vintage, color, size)


class MatchingAI:
    def __init__(self, *matches: LineMatch, error: str | None = None) -> None:
        self.matches, self.error, self.asked = matches, error, None

    def match_wines(self, lines, wines):
        self.asked = lines
        if self.error:
            raise AIError(self.error)
        return AIReply(MatchResult(matches=list(self.matches)), {"output": "raw"})


WINES = [_wine("ונציטיני", "סואבה קלאסיקו"), _wine("ג'רמי הושה", "מוסקדה"), _wine("שאטו", "לבן")]


def test_normalize():
    assert normalize(" Ch\u00e2teau  L'Exemple, 2021 ") == "chateau lexemple 2021"
    assert normalize("ג׳רמי") == normalize("ג'רמי") == "גרמי"


def test_same_name_is_matched_without_the_ai():
    ai = MatchingAI()
    found, raw = match_lines([_line("x", "ג׳רמי הושה", "מוסקדה")], WINES, {}, ai)
    assert (found[0].wine_id, found[0].confidence) == (WINES[1].id, 1)
    assert raw is None and ai.asked is None


def test_what_was_confirmed_before_wins():
    before = {normalize("MUSCADET-HUCHET"): WINES[1].id}
    found, _ = match_lines([_line("muscadet huchet", "a", "b")], WINES, before, MatchingAI())
    assert found[0].wine_id == WINES[1].id


def test_the_ai_decides_the_rest():
    ai = MatchingAI(
        LineMatch(line=0, wine=0, confidence="high"),
        LineMatch(line=1, wine=None, confidence="high"),
        LineMatch(line=2, wine=99, confidence="high"),  # not a wine of ours
        LineMatch(line=7, wine=1, confidence="high"),  # not a line of ours
    )
    lines = [_line("Venturini Soave", "Venturini", "Soave"), _line("new", "n", "n"), _line("z")]
    found, raw = match_lines(lines, WINES, {}, ai)
    assert found[0].wine_id == WINES[0].id and found[0].confidence == D("0.9")
    assert found[1:] == [None, None] and raw == {"output": "raw"}


def test_another_color_size_or_vintage_is_not_a_sure_match():
    ours = [_wine("יקב", "בלאן", vintage=2020)]
    for other in ({"color": "red"}, {"size": 1500}, {"vintage": 2021}):
        found, _ = match_lines([_line("x", "יקב", "בלאן", **other)], ours, {}, MatchingAI())
        assert found == [None]
    ai = MatchingAI(LineMatch(line=0, wine=0, confidence="high"))
    found, _ = match_lines([_line("x", "יקב", "בלאן", vintage=2021)], ours, {}, ai)
    assert found[0].confidence == D("0.6")


def test_similar_wines_are_not_guessed():
    twins = [_wine("יקב", "בלאן 1"), _wine("יקב", "בלאן 2")]
    ai = MatchingAI()
    assert match_lines([_line("x", "יקב", "בלאן")], twins, {}, ai)[0] == [None]
    assert ai.asked


def test_matching_survives_an_ai_failure():
    lines = [_line("x", "ונציטני", "סואבה קלסיקו"), _line("Muscadet", "Huchet", "Muscadet")]
    found, raw = match_lines(lines, WINES, {}, MatchingAI(error="ai_unavailable"))
    assert found[0].wine_id == WINES[0].id and found[1] is None
    assert raw == {"error": "ai_unavailable"}


# --- Claude client -----------------------------------------------------------------------


class FakeStream:
    def __init__(self, result):
        self.result = result

    def __enter__(self):
        if isinstance(self.result, Exception):
            raise self.result
        return self

    def __exit__(self, *_):
        return False

    def get_final_message(self):
        return self.result


def _claude(monkeypatch, result) -> tuple[ClaudeAI, dict]:
    ai, sent = ClaudeAI("test-key", "some-model"), {}

    def stream(**request):
        sent.update(request)
        return FakeStream(result)

    monkeypatch.setattr(ai.client.messages, "stream", stream)
    return ai, sent


def _message(output, stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        parsed_output=output,
        model="some-model",
        _request_id="req",
        usage=SimpleNamespace(input_tokens=1, output_tokens=2),
    )


READING = ExtractedInvoice(**json.loads((FIXTURES / "invoice_hebrew.json").read_text()))


@pytest.mark.parametrize(
    ("media_type", "kind"), [("application/pdf", "document"), ("image/jpeg", "image")]
)
def test_claude_gets_the_file_and_the_schema(monkeypatch, media_type, kind):
    ai, sent = _claude(monkeypatch, _message(READING))
    reply = ai.read_invoice(b"file", media_type)
    assert reply.output == READING and reply.raw["output"]["invoice_number"] == "10234"
    block = sent["messages"][0]["content"][0]
    assert (block["type"], block["source"]["data"]) == (kind, "ZmlsZQ==")
    assert (sent["model"], sent["output_format"]) == ("some-model", ExtractedInvoice)


def _status_error(cls, status):
    import httpx2

    response = httpx2.Response(status, request=httpx2.Request("POST", "http://x"))
    return cls("no", response=response, body=None)


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (_message(None, "refusal"), "ai_bad_output"),
        (_message(READING, "max_tokens"), "ai_bad_output"),
        (ValueError("cut JSON"), "ai_bad_output"),
        (_status_error(anthropic.AuthenticationError, 401), "ai_auth_failed"),
        (_status_error(anthropic.RateLimitError, 429), "ai_unavailable"),
        (_status_error(anthropic.InternalServerError, 500), "ai_unavailable"),
    ],
)
def test_claude_failures_have_codes(monkeypatch, result, code):
    ai, _ = _claude(monkeypatch, result)
    with pytest.raises(AIError) as e:
        ai.read_invoice(b"x", "image/jpeg")
    assert e.value.code == code


def test_real_request_has_a_valid_schema(monkeypatch):
    """Through the SDK up to the network, to catch parameters it doesn't accept."""
    import httpx2

    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx2.Response(401, json={"type": "error", "error": {"type": "x", "message": "x"}})

    ai = ClaudeAI("test-key", "some-model")
    http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))
    ai.client = anthropic.Anthropic(api_key="test-key", http_client=http)
    for call in (
        lambda: ai.read_invoice(b"x", "image/jpeg"),
        lambda: ai.match_wines({}, {}),
        lambda: ai.advise_price("{}"),
    ):
        with pytest.raises(AIError, match="ai_auth_failed"):
            call()
    assert len(bodies) == 3
    for body in bodies:
        assert body["output_config"]["format"]["type"] == "json_schema"
        assert body["output_config"]["format"]["schema"]["additionalProperties"] is False
        assert "output_format" not in body
