# backend/app/services/ingestion/html_text.py
"""Readable text from HTML using only the standard library.

Also collects links that point at other governing documents (terms, privacy,
refund, cookie policies…). Hidden obligations often live one click away from
the page a user actually sees, so Lexa surfaces those links as "referenced
documents" the user may want to add.
"""
from html.parser import HTMLParser
import re
from urllib.parse import urljoin

_SKIP = {"script", "style", "noscript", "svg", "template", "head", "iframe", "canvas"}
_BLOCK = {
    "p", "div", "section", "article", "header", "footer", "main", "aside", "li", "ul", "ol",
    "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "br", "hr", "blockquote", "pre",
    "dd", "dt", "dl", "form", "label", "fieldset", "legend", "summary", "details", "nav",
}
_POLICY_HINT = re.compile(
    r"\b(terms|conditions|privacy|policy|policies|refund|cancell?ation|cookie|legal|"
    r"agreement|eula|licen[cs]e|disclaimer|subscription|billing|consent|gdpr|dpdp)\b",
    re.IGNORECASE,
)


class _Extractor(HTMLParser):
    def __init__(self, base_url: str | None):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.parts: list[str] = []
        self.skip_depth = 0
        self.title = ""
        self._in_title = False
        self._link_href: str | None = None
        self._link_text: list[str] = []
        self.links: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in _SKIP:
            self.skip_depth += 1
            return
        if tag in _BLOCK:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("• ")
        if tag == "a":
            href = dict(attrs).get("href")
            if href and not href.startswith(("javascript:", "mailto:", "#")):
                self._link_href = urljoin(self.base_url or "", href)
                self._link_text = []

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in _SKIP:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if tag in _BLOCK:
            self.parts.append("\n")
        if tag == "a" and self._link_href:
            text = " ".join("".join(self._link_text).split())
            if text and (_POLICY_HINT.search(text) or _POLICY_HINT.search(self._link_href)):
                self.links.append({"text": text[:120], "url": self._link_href})
            self._link_href = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self.skip_depth:
            return
        self.parts.append(data)
        if self._link_href is not None:
            self._link_text.append(data)


def html_to_text(html: str, base_url: str | None = None) -> tuple[str, str, list[dict]]:
    """Return (title, text, referenced_policy_links)."""
    parser = _Extractor(base_url)
    parser.feed(html)
    parser.close()
    raw = "".join(parser.parts)
    lines = [" ".join(line.split()) for line in raw.splitlines()]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    seen, links = set(), []
    for link in parser.links:
        if link["url"] not in seen:
            seen.add(link["url"])
            links.append(link)
    return " ".join(parser.title.split()), text, links[:20]
