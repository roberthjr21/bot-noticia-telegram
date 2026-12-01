"""Casos de selección con publicaciones y fechas ficticias."""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from html import unescape
import re
import unittest
from unittest.mock import patch

from bot_noticias.editorial import choose_stories, new_fact, same_story
from bot_noticias.news import NewsItem, fingerprint_for, get_news, parse_rss
from bot_noticias.summaries import brief_details, format_news_message, narration_from_message


def article(topic, title, *, host="ejemplo.test", age=1, excerpt=""):
    fingerprint = fingerprint_for(title)
    return NewsItem(topic, title, f"https://{host}/{fingerprint}", host,
                    datetime.now(timezone.utc) - timedelta(hours=age), excerpt, fingerprint)


class EditorialTests(unittest.TestCase):
    def test_local_opportunity_and_official_source_in_top_five(self):
        local = article("barranquilla", "Barranquilla y Riwi abren becas del 100 % en desarrollo de software",
                        host="barranquilla.gov.co", age=16, excerpt="Hay 30 cupos para estudiantes.")
        coverage = article("sistemas", "Becas del 100% en Barranquilla para estudiar programación",
                           host="caracol.com.co", age=12)
        others = [article("videojuegos", game) for game in
                  ("Estreno de Astro", "Debut de Lumen", "Parche para Helena", "Votad por Tierra", "Regresa Niebla")]
        others.append(article("ia", "Un laboratorio publica modelos de visión"))
        selected = choose_stories([coverage, *others, local], [], set(), datetime.now(timezone.utc), 5)
        self.assertEqual(len(selected), 5)
        self.assertEqual(selected[0], local)
        self.assertNotIn(coverage, selected)
        different = replace(coverage, title="El SENA ofrece becas del 100% en Barranquilla para estudiar programación")
        self.assertFalse(same_story(local, different))

    def test_reprints_material_update_and_stale_or_speculative_copy(self):
        old = article("videojuegos", "Rockstar confirma la fecha de lanzamiento de GTA VI",
                      host="rockstargames.com", age=20, excerpt="El estreno será el 8 de diciembre de 2026.")
        reprint = article("videojuegos", "GTA 6 ya tiene fecha de estreno",
                          excerpt="El estreno será el 08 de diciembre.")
        now = datetime.now(timezone.utc)
        self.assertEqual(choose_stories([reprint], [old], set(), now, 5), [])
        self.assertFalse(new_fact(replace(reprint, description="Fecha de estreno: 2026-12-08."), [old]))
        changed = replace(old, description="El estreno será el 15 de diciembre de 2026.", published=reprint.published)
        editions = choose_stories([reprint, changed], [old], {old.fingerprint}, now, 5)
        self.assertEqual(len(editions), 1)
        self.assertIn("del 8 de diciembre de 2026 al 15 de diciembre de 2026", editions[0].update_note)
        self.assertNotEqual(editions[0].fingerprint, old.fingerprint)
        self.assertEqual(choose_stories([old, changed], [old, editions[0]], set(), now, 5), [])
        self.assertFalse(new_fact(replace(changed, title="Rumor sobre la fecha de GTA VI"), [old]))
        self.assertFalse(new_fact(replace(changed, published=old.published - timedelta(days=1)), [old]))
        self.assertFalse(same_story(old, article("videojuegos", "GTA V tiene nueva fecha de estreno")))
        self.assertFalse(same_story(old, article("videojuegos", "El mapa de GTA VI muestra otros barrios")))

    def test_canonical_links_and_explicit_related_coverage(self):
        one = article("programacion", "Se publica una biblioteca para analizar datos")
        renamed = article("tecnologia", "Nueva herramienta para estudiantes")
        self.assertTrue(same_story(one, replace(renamed, url=one.url + "?utm_source=boletin#inicio")))
        self.assertTrue(same_story(replace(one, related_headlines=(renamed.title,)), renamed))
        self.assertFalse(same_story(replace(one, url="https://medio.test"), replace(renamed, url="https://medio.test")))

    def test_fallback_only_if_no_significant_personal_story(self):
        personal = article("ia", "Publican un modelo de visión")
        world = article("mundo", "Elecciones cambian la mayoría parlamentaria", host="bbc.com")
        with patch("bot_noticias.news.fetch_topic", side_effect={"ia": [personal]}.__getitem__) as fetch:
            result = asyncio.run(get_news(["ia"], general_fallback=True))
        self.assertEqual(result.items, [personal])
        self.assertFalse(result.general_fallback)
        fetch.assert_called_once_with("ia")
        evergreen = article("ia", "Cómo elegir tu fondo de pantalla con inteligencia artificial")
        feeds = {"ia": [personal, evergreen], "colombia": [], "mundo": [world]}
        with patch("bot_noticias.news.fetch_topic", side_effect=feeds.__getitem__) as fetch:
            result = asyncio.run(get_news(["ia"], history=[personal], general_fallback=True))
        self.assertTrue(result.general_fallback)
        self.assertEqual(result.items, [world])
        self.assertEqual({c.args[0] for c in fetch.call_args_list}, set(feeds))
        with patch("bot_noticias.news.fetch_topic", return_value=[personal]) as fetch:
            result = asyncio.run(get_news(["ia"], history=[personal]))
        self.assertFalse(result.items)
        fetch.assert_called_once_with("ia")

    def test_original_article_requires_exact_anchor_and_matching_publisher(self):
        xml = """<rss><channel><item><title>Nuevo programa - Diario</title>
        <link>https://news.google.com/rss/articles/id</link><source url="https://diario.test">Diario</source>
        <description><![CDATA[<ol><li><a href="https://diario.test/">Nuevo programa</a></li>
        <li><a href="https://noeselmedio.test/a">Nuevo programa</a></li>
        <li><a href="https://diario.test/otro">Programa parecido</a></li>
        <li><a href="https://diario.test/articulo">Nuevo programa</a></li></ol>]]></description>
        </item></channel></rss>"""
        self.assertEqual(parse_rss(xml.encode(), "sistemas")[0].url, "https://diario.test/articulo")
        limited = parse_rss(xml.replace("https://diario.test/articulo", "/").encode(), "sistemas")[0]
        self.assertIn("vía Google News", format_news_message([limited], "America/Bogota"))

    def test_opportunity_uses_published_details_and_voting_is_distinct_from_launch(self):
        xml = """<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item>
        <title>Becas de desarrollo de software</title><link>https://barranquilla.gov.co/becas</link>
        <content:encoded><![CDATA[<script>plazo hasta el 1 de enero</script>
        <p>La convocatoria ofrece formación para quienes empiezan en desarrollo web.</p>
        <p>La formación es de lunes a viernes, durante ocho horas diarias por 13 meses de entrenamiento.</p>
        ]]></content:encoded></item></channel></rss>"""
        item = parse_rss(xml.encode(), "barranquilla", "Alcaldía")[0]
        excerpt, why = brief_details(item)
        self.assertIn("desarrollo web", excerpt)
        self.assertIn("lunes a viernes", why)
        self.assertIn("13 meses", why)
        self.assertNotIn("enero", why)
        voting = article("videojuegos", "Votad por el mejor lanzamiento del mes")
        self.assertIn("votar", brief_details(voting)[1])

    def test_five_full_stories_fit_one_telegram_message_and_keep_order_in_audio(self):
        sample = article("programacion", "Texto", excerpt="🚀" * 230)
        items = [replace(sample, title=f"Titular {n} " + "🚀" * 200, source="🚀" * 60,
                         practical_detail="🚀" * 200, update_note="🚀" * 120,
                         url=f"https://ejemplo.test/{n}?" + "x" * 1000) for n in range(5)]
        body = format_news_message(items, "America/Bogota", scheduled=True)
        visible = unescape(re.sub(r"<[^>]*>", "", body))
        self.assertLessEqual(len(visible.encode("utf-16-le")) // 2, 4096)
        speech = narration_from_message(body)
        self.assertEqual(re.findall(r"Titular (\d)", speech), ["0", "1", "2", "3", "4"])
        self.assertEqual(speech.count("Por qué importa"), 5)
        self.assertNotIn("https://", speech)
