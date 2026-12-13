"""Breakout claim checks read the page a post links to (hand-checks 2026-12-10 and 2026-12-13)."""
from io import BytesIO

import httpx

from jobs import claimcheck
from jobs.claimcheck import asks_a_question, build_sources, check
from jobs.tests.conftest import mk

ARTICLE = b"<html><head><title>Why pixel art games still sell</title></head><body><p>By following strict design rules, small teams ship faster.</p></body></html>"


def _pdf(text: str) -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    w = PdfWriter()
    page = w.add_blank_page(612, 792)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode())
    page[NameObject("/Contents")] = w._add_object(stream)
    w.add_metadata({"/Title": "Frontier AI Safety Act"})
    buf = BytesIO()
    w.write(buf)
    return buf.getvalue()


def client(routes: dict[str, tuple[str, bytes]]) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        ctype, body = routes.get(str(req.url), ("text/plain", b""))
        return httpx.Response(200 if body else 404, headers={"content-type": ctype}, content=body)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_hn_link_to_an_article_is_fetched_as_primary():
    """#21 and #25 (Dec 13): an HN story linking a Substack post or news story never fetched the page."""
    url = "https://someone.substack.com/p/pixel-art"
    post = mk("hn", "1", "Pixel art games still sell", f"{url}\n", url="https://news.ycombinator.com/item?id=1")
    rows = build_sources(post, client({url: ("text/html; charset=utf-8", ARTICLE)}))
    assert [r.kind for r in rows] == ["post", "primary"]
    assert rows[1].title == "Why pixel art games still sell" and "strict design rules" in rows[1].text


def test_linked_bill_pdf_is_read_and_counts_as_primary():
    """#3 (Dec 10): the bill PDF the post linked was never read."""
    url = "https://www.congress.gov/119/bills/s1234/BILLS-119s1234is.pdf"
    post = mk("x", "2", None, f"New bill would restrict open weights {url}", url="https://x.com/a/status/2")
    rows = build_sources(post, client({url: ("application/pdf", _pdf("Sec. 2. Publication of model weights."))}))
    assert rows[1].kind == "primary" and rows[1].title == "Frontier AI Safety Act"
    assert "Publication of model weights" in rows[1].text


def test_vendor_advisory_is_primary():
    url = "https://msrc.microsoft.com/update-guide/vulnerability/CVE-2026-1234"
    post = mk("x", "3", None, f"Huge .NET flaw {url} and https://example.com/blog", url="https://x.com/a/status/3")
    page = b"<html><title>CVE-2026-1234</title><body>Remote code execution in .NET Framework</body></html>"
    rows = build_sources(post, client({url: ("text/html", page), "https://example.com/blog": ("text/html", page)}))
    assert [r.kind for r in rows] == ["post", "primary", "discussion"]


class Never:
    enabled = True

    def respond(self, *a, **kw):
        raise AssertionError("a question should not cost a call")


def test_ask_hn_question_costs_no_call():
    post = mk("hn", "4", "Ask HN: Is anyone using local LLMs at work?", "Curious what people run.")
    assert asks_a_question(post)
    out = check(Never(), claimcheck.Budget(0, 85), post, [])
    assert out.verdict == "unverified" and out.claim_rows == []
    assert not asks_a_question(mk("hn", "5", "Ask HN: thoughts on https://x.dev", "see https://x.dev"))
    assert not asks_a_question(mk("hn", "6", "Show HN: a tool", "A tool."))
