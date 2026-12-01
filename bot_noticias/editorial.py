"""Selección editorial local a partir de datos publicados por las fuentes."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from functools import lru_cache
import hashlib
import re
from typing import TYPE_CHECKING, Iterable, Sequence
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

if TYPE_CHECKING:
    from .news import NewsItem


@lru_cache(maxsize=8192)
def normalize_title(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


_STOP = set("""a al ante bajo con contra de del desde durante el ella en entre es esta este estos
    ha han hay la las lo los mas muy o para pero por que se sin sobre son su sus tras un una uno unos
    y ya como cual cuando donde hasta este esto hoy noticia noticias nuevo nueva nuevas nuevos
    oficial oficiales anuncian anuncia anuncio anuncia presenta presentan lanza confirma confirman
    confirmo tiene tendra conoce todos todo revela detalles primer primera the of and""".split())
_ALIASES = {
    "lanzamiento": "estreno", "lanzara": "estreno", "salida": "estreno",
    "inscripciones": "inscripcion", "inscribirse": "inscripcion",
    "becas": "beca", "convocatorias": "convocatoria", "actualizaciones": "actualizacion",
    "dia": "fecha", "plazas": "cupos",
}
_GENERIC = set("""modelo juego videojuego software desarrollo estreno fecha convocatoria beca
    inscripcion actualizacion herramienta plataforma version ia ciudad colombia barranquilla
    inteligencia artificial tecnologia programa noticias precio precios""".split())
_ENTITIES = (
    (r"\b(?:grand theft auto|gta)\s*(?:vi|6)\b", "gtaseis"),
    (r"\b(?:grand theft auto|gta)\s*(?:v|5)\b", "gtacinco"),
    (r"\b(?:playstation\s*5|ps\s*5)\b", "ps5"),
)


@lru_cache(maxsize=4096)
def _terms(title: str) -> frozenset[str]:
    text = normalize_title(title)
    for pattern, term in _ENTITIES:
        text = re.sub(pattern, term, text)
    return frozenset(_ALIASES.get(t, t) for t in text.split() if t not in _STOP and len(t) > 1)


@lru_cache(maxsize=4096)
def _article_url(url: str) -> str:
    parts = urlsplit(url)
    if not parts.hostname or not parts.path.strip("/"):
        return ""
    params = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
              if not k.lower().startswith("utm_") and k not in {"fbclid", "gclid"}]
    return parts.hostname.removeprefix("www.") + parts.path.rstrip("/") + "?" + urlencode(sorted(params))


def same_story(left: NewsItem, right: NewsItem) -> bool:
    ltitle, rtitle = normalize_title(left.title), normalize_title(right.title)
    if ltitle == rtitle:
        return True
    url = _article_url(left.url)
    if url and url == _article_url(right.url):
        return True
    a, b = _terms(left.title), _terms(right.title)
    shared = a & b
    gta_games = {"gtacinco", "gtaseis"}
    if (a & gta_games) != (b & gta_games) and a & gta_games and b & gta_games:
        return False
    if shared & gta_games:
        bare = gta_games | {"rockstar", "games", "juego", "videojuego"}
        if ((_release_date(left.title) and (_release_date(right.title) or b <= bare))
                or (_release_date(right.title) and a <= bare)):
            return True
    if _same_local_call(left, right, ltitle, rtitle):
        return True
    if any(normalize_title(t) == rtitle for t in left.related_headlines):
        return True
    if any(normalize_title(t) == ltitle for t in right.related_headlines):
        return True
    # Un lugar, un producto o «fecha de estreno» por sí solos no identifican un hecho.
    return (len(shared) >= 3 and bool(shared - _GENERIC)
            and len(shared) / len(a | b) >= 0.52)


def _same_local_call(left: NewsItem, right: NewsItem, a: str, b: str) -> bool:
    """Cruza la cobertura de una convocatoria aunque un medio omita el nombre del aliado."""
    if not all("barranquilla" in t and re.search(r"\bbecas?\b", t)
               and re.search(r"\b(software|tecnologia|programacion)\b", t) for t in (a, b)):
        return False
    if not left.published or not right.published or abs(left.published - right.published).total_seconds() > 72 * 3600:
        return False
    pct_a = re.search(r"\b(\d{1,3})\s*%", left.title)
    pct_b = re.search(r"\b(\d{1,3})\s*%", right.title)
    if not pct_a or not pct_b or pct_a[1] != pct_b[1]:
        return False
    for pattern in (r"\b20\d{2}\b", r"\b(?:riwi|sena|uninorte|coursera|icetex)\b"):
        aa, bb = set(re.findall(pattern, a)), set(re.findall(pattern, b))
        if aa and bb and aa.isdisjoint(bb):
            return False
    return True


@lru_cache(maxsize=4096)
def _release_date(title: str) -> bool:
    words = _terms(title)
    return bool(words & {"estreno", "llega", "llegara", "retrasa", "aplaza"}) and (
        "fecha" in words or bool(re.search(_MONTH, normalize_title(title)))
        or bool(words & {"retrasa", "aplaza"}))


_MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
_MONTH = "(?:" + "|".join(_MONTHS) + ")"
_FACTS = (
    ("fecha", rf"\b\d{{1,2}}\s+de\s+{_MONTH}(?:\s+de\s+20\d{{2}})?\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b"),
    ("cupos", r"\b[\d.]+\s+(?:cupos|becas|plazas)\b"),
    ("versión", r"\b(?:versi[oó]n\s+|v)(\d+\.\d+(?:\.\d+)?)\b"),
    ("estado", r"\b(?:cancelad[oa]|cancela|aplazad[oa]|aplaza|restablecid[oa]|restablece|reabren|reabre)\b"),
)


@lru_cache(maxsize=4096)
def _facts(title: str, excerpt: str) -> dict[tuple[str, str], str]:
    text = title + ". " + excerpt
    facts = {}
    for kind, pattern in _FACTS:
        for match in re.finditer(pattern, text, re.I):
            value = match.group(0)
            prefix = normalize_title(text[max(0, match.start()-45):match.start()])
            if re.search(r"\b(?:rumor|podria|supuestamente|sin confirmar)\b.{0,35}$", prefix):
                continue
            if kind == "estado" and re.search(r"\b(?:no|nunca|descarta)\b.{0,20}$", prefix):
                continue
            key = normalize_title(match.group(1) if match.lastindex else value)
            if kind == "fecha":
                if "-" in value:
                    year, month, day = value.split("-")
                else:
                    day, month_name, *year_part = re.split(r"\s+de\s+", value.casefold())
                    month = _MONTHS.index(month_name) + 1
                    year = year_part[0] if year_part else ""
                key = f"{int(month):02}-{int(day):02}/{year}"
            elif kind == "cupos":
                key = re.sub(r"\D", "", value)
            elif kind == "estado":
                key = key[:5]
            facts[kind, key] = value
    return facts


def new_fact(item: NewsItem, previous: Sequence[NewsItem]) -> str:
    if not previous or not item.published or any(
        old.published and old.published > item.published for old in previous
    ):
        return ""
    if re.search(r"\b(rumor|filtracion|podria|supuest[oa])\b", normalize_title(item.title)):
        return ""
    current = _facts(item.title, item.description + " " + item.practical_detail)
    known = {}
    for old in previous:
        known.update(_facts(old.title, old.description + " " + old.practical_detail))
    for (kind, key), value in current.items():
        if (kind, key) in known:
            continue
        if kind == "fecha":
            day, year = key.split("/")
            old_dates = {k: v for (t, k), v in known.items() if t == "fecha"}
            if any(k.split("/")[0] == day and (not year or k.endswith("/")) for k in old_dates):
                continue
            if (len(old_dates) == 1 and sum(t == "fecha" for t, _ in current) == 1
                    and _release_date(item.title) and any(_release_date(o.title) for o in previous)):
                return f"El estreno pasa del {next(iter(old_dates.values()))} al {value}."
        return f"La fuente ahora indica «{value}»."
    return ""


_PRIMARY = {"barranquilla.gov.co", "playstation.com", "rockstargames.com", "github.blog",
            "python.org", "developer.mozilla.org", "mintic.gov.co", "sena.edu.co"}
_PRESS = {"caracol.com.co", "elheraldo.co", "reuters.com", "apnews.com", "elespectador.com",
          "bbc.com", "xataka.com"}


def _source_value(item: NewsItem) -> int:
    host = item.publisher_host or urlsplit(item.url).hostname or ""
    for domains, score in ((_PRIMARY, 4), (_PRESS, 2)):
        if any(host == domain or host.endswith("." + domain) for domain in domains):
            return score
    return 0


_IMPACT = re.compile(r"\b(becas?|cupos|convocatoria|inscripciones|lanzamiento|estreno|"
                     r"disponible|publica|publico|anuncia|confirma|actualiza|parche|corrige|"
                     r"version|alerta|suspension|cierre|reforma|elecciones|emergencia)\b")
_FILLER = re.compile(r"\b(horoscopo|viral|rumor(?:es)?|no vas a creer|no podras creer|"
                     r"todo lo que (?:debes|tienes que) saber|mejores memes)\b")
_EVERGREEN = re.compile(r"^(?:como (?:elegir|usar|cambiar|hacer)|que es|los \d+ mejores|"
                        r"(?:trucos|consejos) para)\b")
_LOCAL_OPPORTUNITY = re.compile(r"\b(becas?|cupos|convocatorias?|inscripciones|practicas|pasantias)\b")


def relevance(item: NewsItem, now: datetime) -> float:
    heading = normalize_title(item.title)
    detail = normalize_title(item.title + " " + item.description)
    age = max(0, (now - item.published).total_seconds() / 3600)
    score = 2.5 - age / 24 + _source_value(item) + bool(item.description)
    score += 2 * bool(_IMPACT.search(heading))
    if item.topic in {"ia", "programacion", "tecnologia", "sistemas", "videojuegos"}:
        score += 2
    if item.topic in {"barranquilla", "sistemas", "colombia"} and _LOCAL_OPPORTUNITY.search(detail):
        score += 3
        if "barranquilla" in detail and re.search(r"\b(software|programacion|tecnologia|sistemas|ia)\b", detail):
            score += 5
    if _FILLER.search(heading) or (_EVERGREEN.search(heading) and not _IMPACT.search(heading)):
        score -= 10
    return score


def _preferred(item: NewsItem, other: NewsItem) -> NewsItem:
    """Una actualización prevalece sobre una copia anterior de mejor fuente."""
    if item.published != other.published:
        later, earlier = sorted((item, other), key=lambda n: n.published, reverse=True)
        if new_fact(later, [earlier]):
            return later
    return max((item, other), key=lambda n: (
        _source_value(n), urlsplit(n.url).hostname != "news.google.com",
        bool(n.description), n.published,
    ))


def choose_stories(items: Iterable[NewsItem], history: Sequence[NewsItem], excluded: set[str],
                   now: datetime, limit: int) -> list[NewsItem]:
    candidates: list[NewsItem] = []
    for item in items:
        if not item.published or relevance(item, now) < 3:
            continue
        previous = [old for old in history if same_story(item, old)]
        if previous:
            fact = new_fact(item, previous)
            if not fact:
                continue
            edition = hashlib.sha256(f"{item.fingerprint}|{fact}".encode()).hexdigest()
            item = replace(item, update_note=fact, fingerprint=edition)
        if item.fingerprint in excluded:
            continue
        for i, existing in enumerate(candidates):
            if same_story(item, existing):
                candidates[i] = _preferred(item, existing)
                break
        else:
            candidates.append(item)
    chosen = []
    counts: dict[str, int] = {}
    scores = {n: relevance(n, now) for n in candidates}
    while candidates and len(chosen) < limit:
        best = max(candidates, key=lambda n: (scores[n] - 3 * counts.get(n.topic, 0), n.published))
        candidates.remove(best)
        chosen.append(best)
        counts[best.topic] = counts.get(best.topic, 0) + 1
    return chosen
