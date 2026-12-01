"""Lectura de RSS de medios y fuentes oficiales, con selección editorial por chat."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
import html
from html.parser import HTMLParser
import logging
import re
from typing import Iterable, Sequence
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from .editorial import choose_stories, normalize_title

log = logging.getLogger(__name__)

# Se mantienen búsquedas simples para que Google News RSS devuelva resultados en español.
TOPICS = OrderedDict([
    ("ia", ("🤖", "Inteligencia artificial", '"inteligencia artificial" OR OpenAI OR Anthropic OR Gemini')),
    ("programacion", ("💻", "Programación y desarrollo web", '"desarrollo de software" OR Python OR JavaScript OR React OR GitHub')),
    ("tecnologia", ("📱", "Tecnología", 'tecnología OR dispositivos OR Microsoft OR Apple OR Google')),
    ("videojuegos", ("🎮", "Videojuegos, PlayStation y GTA", '"PlayStation" OR "PS5" OR "GTA VI" OR "videojuegos"')),
    ("ciberseguridad", ("🛡️", "Ciberseguridad", '"ciberseguridad" OR "vulnerabilidad" OR "ransomware"')),
    ("colombia", ("🇨🇴", "Colombia", 'Colombia noticias actualidad')),
    ("barranquilla", ("📍", "Barranquilla y Atlántico", '"Barranquilla" OR "Gobernación del Atlántico"')),
    ("sistemas", ("🎓", "Ingeniería de Sistemas", '("ingeniería de sistemas" OR "desarrollo de software" OR "ciencia de datos") (becas OR convocatoria OR formación OR prácticas OR investigación)')),
    ("mundo", ("🌍", "Mundo", 'internacional noticias actualidad')),
    ("ciencia", ("🔬", "Ciencia", 'ciencia OR espacio OR investigación científica')),
    ("economia", ("💰", "Economía", 'economía OR inflación OR mercado financiero')),
])

DEFAULT_TOPICS = ("ia", "programacion", "tecnologia", "videojuegos", "colombia", "barranquilla", "sistemas")

# En estos canales el enlace es el del artículo, incluso cuando Google solo ofrece una redirección.
DIRECT_FEEDS = {
    "ia": ("Xataka", "https://www.xataka.com/tag/inteligencia-artificial/rss2.xml"),
    "mundo": ("BBC News Mundo", "https://feeds.bbci.co.uk/mundo/rss.xml"),
    "videojuegos": ("PlayStation Latinoamérica", "https://blog.latam.playstation.com/feed/"),
    "barranquilla": ("Alcaldía de Barranquilla", "https://barranquilla.gov.co/feed/"),
}


@dataclass(frozen=True)
class NewsItem:
    topic: str
    title: str
    url: str
    source: str
    published: datetime | None
    description: str
    fingerprint: str
    related_headlines: tuple[str, ...] = ()
    publisher_host: str = ""
    update_note: str = ""
    practical_detail: str = ""


def clean_text(raw: str | None, max_chars: int = 220) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]*>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    units = text.encode("utf-16-le")
    if len(units) > 2 * max_chars:
        prefix = units[:2 * (max_chars - 1)].decode("utf-16-le", errors="ignore")
        text = prefix.rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
    return text


def fingerprint_for(title: str) -> str:
    return hashlib.sha256(normalize_title(title).encode("utf-8")).hexdigest()



class _RSSDescriptionParser(HTMLParser):
    """Separa párrafos y enlaces dentro del HTML incluido en un RSS."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[str] = []
        self.links: list[str] = []
        self._paragraph: list[str] | None = None
        self._link: list[str] | None = None
        self._hidden = ""
        self.addresses: list[tuple[str, str]] = []
        self._href = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._hidden:
            return
        if tag in {"script", "style", "noscript"}:
            self._hidden = tag
        elif tag == "p":
            self._paragraph = []
        elif tag == "a":
            self._link = []
            self._href = dict(attrs).get("href") or ""

    def handle_data(self, data: str) -> None:
        if self._hidden:
            return
        if self._paragraph is not None:
            self._paragraph.append(data)
        if self._link is not None:
            self._link.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._hidden:
            if tag == self._hidden:
                self._hidden = ""
            return
        if tag == "p" and self._paragraph is not None:
            self.paragraphs.append(" ".join(self._paragraph))
            self._paragraph = None
        elif tag == "a" and self._link is not None:
            label = " ".join(self._link)
            self.links.append(label)
            self.addresses.append((label, self._href))
            self._link = None


def rss_details(raw: str | None, title: str, source: str, *,
                parser: _RSSDescriptionParser | None = None) -> tuple[str, tuple[str, ...]]:
    """No trata listas de enlaces de Google News como resúmenes de artículos."""
    if not raw:
        return "", ()
    markup = html.unescape(raw)
    if parser is None:
        parser = _RSSDescriptionParser()
        parser.feed(markup)
    normalized_title = normalize_title(title)
    is_link_list = "<li" in markup.lower() or "<ol" in markup.lower()
    candidates = parser.paragraphs if parser.paragraphs else ([] if is_link_list else [markup])
    excerpt = ""
    for candidate in candidates:
        candidate_text = clean_text(candidate, 250)
        normalized = normalize_title(candidate_text)
        if candidate_text and normalized_title not in normalized and normalized not in normalized_title:
            excerpt = candidate_text
            break

    if not is_link_list:
        return excerpt, ()
    related: list[str] = []
    seen = {normalized_title}
    for candidate in parser.links:
        headline = clean_text(candidate, 150)
        normalized = normalize_title(headline)
        if not normalized or len(headline) < 12:
            continue
        if normalized_title in normalized or normalized in normalized_title:
            continue
        if source and headline.casefold().endswith(" - " + source.casefold()):
            headline = headline[:-(len(source) + 3)].strip()
            normalized = normalize_title(headline)
        if normalized not in seen:
            seen.add(normalized)
            related.append(headline)
        if len(related) == 2:
            break
    return excerpt, tuple(related)


_PRACTICAL_PATTERNS = (
    r"\b(?:hasta el|plazo hasta el|inscripciones hasta el)\s+\d{1,2}\s+de\s+\w+(?:\s+de\s+20\d{2})?",
    r"\b(?:de\s+)?lunes a viernes(?:,?\s+(?:durante\s+)?(?:\d+|ocho|seis|cuatro) horas(?: diarias| al día)?)?",
    r"\b\d+\s+meses de (?:formación|entrenamiento|estudio|práctica)\b",
    r"\bentre (?:los )?\d+ y (?:los )?\d+ años\b",
    r"\bdisponible(?:s)? (?:el|desde el|a partir del) \d{1,2} de \w+(?: de 20\d{2})?\b",
    r"\b(?:disponible|llega|saldrá) (?:en|para|a) (?:PS[45]|PlayStation [45]|PC|Xbox Series X\|S|Nintendo Switch(?: 2)?)\b",
)


def _practical_detail(text: str, paragraphs: list[str]) -> str:
    parts = [m.group(0) for pattern in _PRACTICAL_PATTERNS if (m := re.search(pattern, text, re.I))]
    if parts:
        return clean_text(" · ".join(parts[:2]), 140)
    # Busca una consecuencia que el medio explicó en una frase completa y breve.
    for paragraph in paragraphs:
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
            if not 35 <= len(sentence) <= 140 or not sentence.endswith("."):
                continue
            if re.search(r"\b(permite[n]?|permitir[aá]n?|afecta[n]?|reduce[n]?|requiere[n]?|"
                         r"pasa de|pas[oó] de|creci[oó]|aument[oó]|cay[oó])\b", sentence, re.I):
                return sentence
    return ""


def _original_link(parser: _RSSDescriptionParser, title: str, host: str, fallback: str) -> str:
    """No confundir la portada del medio o los enlaces relacionados con el artículo."""
    if not host or host == "news.google.com":
        return fallback
    for label, url in parser.addresses:
        try:
            parts = urlparse(url)
            if (parts.scheme == "https" and parts.hostname
                    and parts.hostname.removeprefix("www.") == host.removeprefix("www.")
                    and parts.path.strip("/") and normalize_title(label) == normalize_title(title)):
                return url
        except ValueError:
            continue
    return fallback


def rss_url(topic: str) -> str:
    if topic not in TOPICS:
        raise ValueError("Categoría desconocida")
    query = f"({TOPICS[topic][2]}) when:3d"
    params = urlencode({"q": query, "hl": "es", "gl": "CO", "ceid": "CO:es"})
    return f"https://news.google.com/rss/search?{params}"


def parse_rss(xml_data: bytes, topic: str, feed_name: str = "Google News") -> list[NewsItem]:
    root = ET.fromstring(xml_data)
    articles: list[NewsItem] = []
    for node in root.findall("./channel/item")[:30]:
        raw_title = clean_text(node.findtext("title"), 250)
        link = (node.findtext("link") or "").strip()
        try:
            parsed_link = urlparse(link)
            publisher_host = parsed_link.hostname or ""
        except ValueError:
            continue
        if parsed_link.scheme != "https" or not publisher_host:
            continue
        source = clean_text(node.findtext("source"), 70) or feed_name
        source_node = node.find("source")
        if publisher_host == "news.google.com" and source_node is not None:
            try:
                publisher_host = urlparse(source_node.get("url", "")).hostname or ""
            except ValueError:
                publisher_host = ""
        title = raw_title
        if source != "Google News" and title.lower().endswith(" - " + source.lower()):
            title = title[: -(len(source) + 3)].strip()
        if not title:
            continue
        raw_date = node.findtext("pubDate")
        published = None
        if raw_date:
            try:
                published = parsedate_to_datetime(raw_date)
                if published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
                published = published.astimezone(timezone.utc)
            except (TypeError, ValueError, IndexError):
                pass
        raw = node.findtext("description") or ""
        parser = _RSSDescriptionParser()
        parser.feed(html.unescape(raw))
        desc, related = rss_details(raw, title, source, parser=parser)
        if parsed_link.hostname == "news.google.com":
            link = _original_link(parser, title, publisher_host, link)
        paragraphs = []
        full = node.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
        if feed_name != "Google News":
            body = parser
            if full:
                body = _RSSDescriptionParser()
                body.feed(full)
            paragraphs = [clean_text(p, 800) for p in body.paragraphs if len(p.strip()) > 35]
            if paragraphs and (not desc or desc.endswith(("...", "…"))):
                desc = clean_text(paragraphs[0], 250)
        evidence = ". ".join([title, desc, *paragraphs])
        articles.append(
            NewsItem(topic, title, link, source, published, desc, fingerprint_for(title), related,
                     publisher_host, practical_detail=_practical_detail(evidence, paragraphs))
        )
    return articles


def _read_feed(url: str, topic: str, name: str) -> list[NewsItem]:
    request = Request(
        url,
        headers={"User-Agent": "NewsBotTelegram/1.0 (+RSS; personal)", "Accept": "application/rss+xml, application/xml, text/xml"},
    )
    with urlopen(request, timeout=12) as response:
        content = response.read(1_500_001)
    if len(content) > 1_500_000:
        raise ValueError("RSS excedió el tamaño máximo permitido")
    return parse_rss(content, topic, name)


def fetch_topic(topic: str) -> list[NewsItem]:
    feeds = [("Google News", rss_url(topic))]
    if topic in DIRECT_FEEDS:
        feeds.insert(0, DIRECT_FEEDS[topic])
    items = []
    successes = 0
    for name, url in feeds:
        try:
            items.extend(_read_feed(url, topic, name))
            successes += 1
        except (OSError, ValueError, ET.ParseError) as exc:
            log.warning("No se pudo leer %s para %s: %s", name, topic, exc)
    if not successes:
        raise OSError(f"No respondió ninguna fuente de {topic}")
    return items


@dataclass(frozen=True)
class NewsResult:
    items: list[NewsItem]
    feeds_ok: int
    feeds_failed: int
    general_fallback: bool = False


async def get_news(
    topics: Iterable[str],
    limit: int = 5,
    excluded_fingerprints: set[str] | None = None,
    max_age_hours: int = 72,
    *,
    history: Sequence[NewsItem] = (),
    general_fallback: bool = False,
) -> NewsResult:
    """Busca en los temas elegidos. La consulta general solo se hace si resulta necesaria."""
    selected = list(dict.fromkeys(topic for topic in topics if topic in TOPICS))
    if not selected:
        return NewsResult([], 0, 0)

    gate = asyncio.Semaphore(4)

    async def fetch_one(topic: str):
        async with gate:
            try:
                return await asyncio.to_thread(fetch_topic, topic)
            except Exception as exc:
                log.warning("No se pudo leer RSS de %s: %s", topic, exc)
                return None

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max_age_hours)
    excluded = excluded_fingerprints or set()

    async def collect(keys: list[str]) -> NewsResult:
        results = await asyncio.gather(*(fetch_one(topic) for topic in keys))
        valid = (n for result in results for n in result or ()
                 if n.published and cutoff <= n.published <= now + timedelta(minutes=10))
        ok = sum(result is not None for result in results)
        return NewsResult(choose_stories(valid, history, excluded, now, limit), ok, len(keys) - ok)

    personal = [t for t in selected if t != "mundo"] if general_fallback else selected
    result = await collect(personal or selected)
    if not general_fallback or result.items or not personal:
        return result
    general = await collect([t for t in ("colombia", "mundo") if t not in personal])
    return NewsResult(general.items, result.feeds_ok + general.feeds_ok,
                      result.feeds_failed + general.feeds_failed, bool(general.items))
