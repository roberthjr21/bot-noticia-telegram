"""Resúmenes trazables: únicamente metadatos y fragmentos RSS, sin inventar hechos."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
from html import escape, unescape
import re
from urllib.parse import urlsplit

from .news import NewsItem, TOPICS, clean_text, normalize_title


def article_summary(item: NewsItem) -> str:
    """Extrae un fragmento de RSS. No atribuye opiniones ni causalidades inexistentes."""
    snippet = clean_text(item.description, 250)
    title = clean_text(item.title, 240)
    if not snippet or snippet.casefold() in title.casefold():
        return ""
    return snippet


def brief_details(item: NewsItem) -> tuple[str, str]:
    """Separa el hecho de una consecuencia o un dato práctico atribuido al medio."""
    excerpt = article_summary(item)
    if item.practical_detail:
        return clean_text(excerpt, 175), item.practical_detail
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡0-9])", excerpt)
    for sentence in sentences[1:]:
        if re.search(r"\b(hasta|plazo|horario|inscripci\w+|requiere|permite|podran|"
                     r"disponible|compatible|corrige|afecta|entre las)\b", normalize_title(sentence)):
            return clean_text(sentences[0], 175), clean_text(sentence, 140)
    evidence = normalize_title(item.title + " " + excerpt)
    if re.search(r"\b(becas?|inscripciones|pasantias|convocatorias?)\b", evidence):
        why = "Puedes revisar en la convocatoria los requisitos y las fechas para postularte."
    elif re.search(r"\b(incidente|brecha|acceso no autorizado)\b", evidence) and item.topic in {"programacion", "ciberseguridad", "tecnologia"}:
        why = "Si usas el servicio, el aviso del proveedor te permite comprobar qué cuentas o proyectos pueden estar afectados."
    elif re.search(r"\b(parche|corrige|vulnerabilidad|actualizacion de seguridad)\b", evidence):
        why = "Te permite comprobar si alguna versión que usas necesita una actualización."
    elif re.search(r"\b(cortes?|cierres?|suspension|desvios?)\b", evidence) and item.topic in {"barranquilla", "colombia"}:
        why = "La zona y el horario del aviso te ayudan a planear el día."
    elif item.topic == "videojuegos" and re.search(r"\b(vota|votad|votar|voten|encuestas abiertas)\b", evidence):
        why = "Puedes votar por tu juego favorito entre los candidatos."
    elif item.topic == "videojuegos" and re.search(r"\b(lanzamiento|estreno|fecha|llega|disponible)\b", evidence):
        why = "La fecha y las plataformas del anuncio te sirven para decidir cuándo jugarlo."
    elif item.topic in {"ia", "tecnologia", "economia"} and re.search(r"\b(exportaciones|importaciones)\b", evidence):
        why = "Las cifras comerciales permiten ver cuánto pesa la demanda de tecnología en la economía del país."
    else:
        why = {
            "sistemas": "Te da un caso para explorar en tus proyectos de Ingeniería de Sistemas.",
            "programacion": "Puedes valorar si este cambio afecta las herramientas de tus proyectos.",
            "ia": "Te ayuda a seguir qué capacidades de IA podrías probar en tus proyectos.",
            "barranquilla": "Te permite consultar cómo te afecta la novedad en Barranquilla o el Atlántico.",
        }.get(item.topic, "")
    if not why:
        # Si el medio no da una consecuencia, no atribuirle una.
        why = "El titular por sí solo no precisa el alcance." if not excerpt else "La fuente amplía el contexto de este hecho."
    return clean_text(excerpt, 175), why


def format_news_message(items: list[NewsItem], timezone_name: str, *, scheduled: bool = False,
                        general_fallback: bool = False) -> str:
    date_label = datetime.now(ZoneInfo(timezone_name)).strftime("%d/%m/%Y")
    heading = "☀️ <b>Tu resumen diario</b>" if scheduled else "🗞 <b>Noticias para ti</b>"
    count_label = "noticia" if len(items) == 1 else "noticias"
    lines = [f"{heading} · {date_label}", f"<i>{len(items)} {count_label} · Zona: {escape(timezone_name)}</i>"]
    if general_fallback:
        lines.append("🌍 Actualidad general")
    for i, item in enumerate(items, 1):
        emoji, category, _ = TOPICS[item.topic]
        badge = "Actualización · " if item.update_note else ""
        lines.append(f"\n<b>{i}. {badge}{escape(clean_text(item.title, 175))}</b>")
        label = " · Solo titular" if not item.description and not item.related_headlines else ""
        lines.append(f"{emoji} {escape(category)} · {escape(clean_text(item.source, 50))}{label}")
        if item.published:
            lines.append(f"<i>Publicado: {item.published.astimezone(ZoneInfo(timezone_name)):%d/%m/%Y %H:%M}</i>")
        if item.update_note:
            lines.append(escape(clean_text(item.update_note, 90)))
        excerpt, why = brief_details(item)
        if excerpt:
            lines.append(f"📝 <b>Fragmento de la fuente:</b> {escape(clean_text(excerpt, 160))}")
        elif item.related_headlines:
            related = escape(clean_text("; ".join(item.related_headlines), 145))
            lines.append(f"🗞 <b>Otros titulares relacionados en RSS:</b> {related}")
        lines.append(f"<b>Por qué importa</b> · {escape(clean_text(why, 130))}")
        link = "Abrir noticia vía Google News" if urlsplit(item.url).hostname == "news.google.com" else "Leer la fuente"
        lines.append(f'<a href="{escape(item.url, quote=True)}">🔗 {link}</a>')
    lines.append("\n<i>Fuentes directas y Google News RSS.</i>")
    return "\n".join(lines)


def narration_from_message(content: str) -> str:
    """Lee lo que se mostró, en el mismo orden, sin enlaces ni controles de Telegram."""
    lines = []
    for raw_line in content.splitlines():
        if raw_line.startswith('<a href='):
            continue
        line = unescape(re.sub(r"<[^>]+>", "", raw_line))
        line = re.sub(r"^[^\w¿¡]+", "", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def format_weekly_message(rows: list[dict], timezone_name: str) -> str:
    lines = ["📅 <b>Tu resumen semanal</b>",
             f"<i>{len(rows)} noticias registradas durante los últimos 7 días · {escape(timezone_name)}</i>"]
    for index, item in enumerate(rows, 1):
        emoji, category, _ = TOPICS.get(item["topic"], ("📰", "Actualidad", ""))
        lines.append(f"\n<b>{index}. {escape(clean_text(item['title'], 230))}</b>")
        lines.append(f"{emoji} {escape(category)} · {escape(item['source'])}")
        if item.get("description"):
            lines.append(f"📝 {escape(clean_text(item['description'], 160))}")
        lines.append(f'<a href="{escape(item["url"], quote=True)}">🔗 Ver noticia</a>')
    lines.append("\n<i>Selección del historial guardado por este bot; no representa toda la actualidad semanal. "
                 "Consulta las fuentes originales.</i>")
    return "\n".join(lines)
