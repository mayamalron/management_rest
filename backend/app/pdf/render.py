"""HTML to PDF with headless Chromium."""

import logging
import threading
from dataclasses import dataclass

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

log = logging.getLogger(__name__)

TIMEOUT_MS = 30_000
_one_at_a_time = threading.Lock()  # Chromium is memory-hungry


class RenderError(Exception):
    pass


@dataclass(frozen=True)
class RenderedPdf:
    data: bytes
    page_count: int


def render_pdf(html: str) -> RenderedPdf:
    """Print a self-contained menu document. Its script sets ``window.menuResult`` when ready."""
    try:
        with _one_at_a_time, sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page()
                page.set_default_timeout(TIMEOUT_MS)
                page.route("**/*", lambda route: route.abort())  # nothing may load from outside
                page.emulate_media(media="print")
                page.set_content(html)
                result = page.wait_for_function("window.menuResult").json_value()
                data = page.pdf(prefer_css_page_size=True, print_background=True)
            finally:
                browser.close()
    except PlaywrightError as e:
        log.exception("menu PDF rendering failed")
        raise RenderError from e
    return RenderedPdf(data=data, page_count=result["pages"])
