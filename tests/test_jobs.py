"""Pruebas de integración sin red: envío, deduplicación y jobs programados."""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import unittest
from zoneinfo import ZoneInfo

from telegram import Chat, InlineKeyboardButton, InlineKeyboardMarkup, Message, User

from bot_noticias.bot import callbacks, listen_command, replay_digest, send_alerts_job, send_weekly_job, send_digest, schedule_user
from bot_noticias.config import Config
from bot_noticias.database import Database
from bot_noticias.news import NewsItem, NewsResult, fingerprint_for
from bot_noticias.summaries import narration_from_message


def make_item(index: int) -> NewsItem:
    title = f"Anuncio oficial de herramienta nueva {index}"
    return NewsItem(
        "ia", title, f"https://example.com/{index}", "Diario",
        datetime.now(timezone.utc) - timedelta(minutes=15),
        "Detalles de prueba del RSS.", fingerprint_for(title),
    )


class ScheduledJobsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tempdir = TemporaryDirectory()
        self.db = Database(Path(self.tempdir.name) / "news.sqlite3")
        self.db.subscribe(1, 1, "08:00")
        self.config = Config(
            "token-de-prueba", ZoneInfo("America/Bogota"), "America/Bogota",
            "08:00", self.db.path, frozenset({1})
        )
        ids = count(1)
        self.bot = SimpleNamespace(send_message=AsyncMock(
            side_effect=lambda *args, **kwargs: SimpleNamespace(message_id=next(ids))
        ))
        self.app = SimpleNamespace(bot_data={"db": self.db, "config": self.config})
        self.context = SimpleNamespace(application=self.app, bot=self.bot, job=SimpleNamespace(data=1))

    async def asyncTearDown(self):
        self.tempdir.cleanup()

    async def test_daily_digest_records_history(self):
        one = make_item(1)
        with patch("bot_noticias.bot.get_news", new_callable=AsyncMock, return_value=NewsResult([one], 1, 0)):
            await send_digest(self.context, 1, ["ia"], scheduled=True)
        self.bot.send_message.assert_awaited_once()
        self.assertEqual(self.db.news_count(1), 1)
        self.assertTrue(self.db.was_delivered(1, one.fingerprint))
        self.assertEqual(self.db.latest_delivery(1)["kind"], "daily")

    async def test_button_and_reply_read_that_message_after_restart_with_current_voice(self):
        one, two = make_item(1), make_item(2)
        with patch("bot_noticias.bot.get_news", new_callable=AsyncMock,
                   side_effect=[NewsResult([one, two], 1, 0), NewsResult([make_item(3)], 1, 0)]):
            await send_digest(self.context, 1, ["ia"])
            await send_digest(self.context, 1, ["ia"])
        first, second = [c.kwargs for c in self.bot.send_message.await_args_list]
        button = first["reply_markup"].inline_keyboard[0][0]
        self.assertEqual(button.text, "🎧 Escuchar este resumen")
        self.app.bot_data["db"] = Database(self.db.path)
        self.db.set_audio_setting(1, "voice_key", "gonzalo")
        self.db.set_audio_setting(1, "rate_key", "rapida")
        self.db.set_audio_setting(1, "audio_mode", "rapido")
        original = SimpleNamespace(message_id=1)
        callback = SimpleNamespace(message=original, data=button.callback_data, answer=AsyncMock())
        update = SimpleNamespace(effective_chat=Chat(1, "private"), effective_user=User(1, "Robert", False),
                                 callback_query=callback, message=SimpleNamespace(reply_to_message=original))
        with patch("bot_noticias.bot.get_news", new_callable=AsyncMock) as fetch, patch(
            "bot_noticias.bot.send_narration", new_callable=AsyncMock
        ) as voice:
            await callbacks(update, self.context)
            await listen_command(update, self.context)
            update.message.reply_to_message = None
            await listen_command(update, self.context)
        fetch.assert_not_awaited()
        scripts = [c.args[2] for c in voice.await_args_list]
        self.assertEqual(scripts, [narration_from_message(m["text"]) for m in (first, first, second)])
        self.assertTrue(all(c.kwargs == {"voice_name": "es-CO-GonzaloNeural", "rate": "+15%"}
                            for c in voice.await_args_list))
        self.assertEqual(self.db.news_count(1), 3)

    async def test_old_original_can_be_read_without_accepting_another_senders_message(self):
        self.bot.id = 77
        def telegram_message(sender_id):
            return Message(100, datetime.now(timezone.utc), Chat(1, "private"),
                           from_user=User(sender_id, "Emisor", True), text="Noticias para ti\n1. Primera noticia",
                           reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Escuchar", callback_data="news:replay")]]))
        with patch("bot_noticias.bot.send_narration", new_callable=AsyncMock) as voice:
            await replay_digest(self.context, 1, telegram_message(77))
            await replay_digest(self.context, 1, telegram_message(88))
        voice.assert_awaited_once()
        self.assertIn("Primera noticia", voice.await_args.args[2])
        self.assertEqual(self.bot.send_message.await_count, 1)

    async def test_concurrent_requests_do_not_publish_same_story_twice(self):
        article = make_item(1)
        with patch("bot_noticias.news.fetch_topic", return_value=[article]):
            await asyncio.gather(*(send_digest(self.context, 1, ["ia"], general_fallback=False) for _ in range(2)))
        messages = [c.kwargs.get("text", "") for c in self.bot.send_message.await_args_list]
        self.assertEqual(sum(article.title in m for m in messages), 1)
        self.assertEqual(self.db.news_count(1), 1)

    async def test_unsent_stories_can_be_retried_and_history_is_per_chat(self):
        one = replace(make_item(1), related_headlines=("Cobertura del mismo lanzamiento en otro diario",))
        self.db.subscribe(2, 2, "09:00")
        with patch("bot_noticias.news.fetch_topic", return_value=[one]):
            self.bot.send_message.side_effect = OSError("envío de prueba fallido")
            with self.assertRaises(OSError):
                await send_digest(self.context, 1, ["ia"])
            self.assertEqual(self.db.news_count(1), 0)
            self.assertIsNone(self.db.digest_audio(1))
            self.bot.send_message.side_effect = None
            self.bot.send_message.return_value = SimpleNamespace(message_id=9)
            await send_digest(self.context, 1, ["ia"])
        restored = Database(self.db.path)
        self.assertEqual(restored.story_history(1)[0].related_headlines, one.related_headlines)
        self.assertIsNone(restored.digest_audio(2, 9))
        self.assertFalse(restored.story_history(2))

    async def test_alerts_are_opt_in_and_not_repeated(self):
        self.db.set_feature(1, "alerts_enabled", True)
        one = make_item(1)
        with patch("bot_noticias.bot.in_quiet_hours", return_value=False), patch(
            "bot_noticias.bot.get_news", new_callable=AsyncMock,
            return_value=NewsResult([one], 1, 0)
        ) as fetch:
            await send_alerts_job(self.context)
            await send_alerts_job(self.context)
        self.assertEqual(self.bot.send_message.await_count, 1)
        self.assertEqual(fetch.await_count, 2)
        self.assertTrue(self.db.was_delivered(1, one.fingerprint))
        self.assertEqual(self.db.latest_delivery(1)["kind"], "alert")

    async def test_alerts_obey_quiet_hours(self):
        self.db.set_feature(1, "alerts_enabled", True)
        with patch("bot_noticias.bot.in_quiet_hours", return_value=True), patch(
            "bot_noticias.bot.get_news", new_callable=AsyncMock
        ) as fetch:
            await send_alerts_job(self.context)
        fetch.assert_not_awaited()

    async def test_weekly_only_once(self):
        self.db.set_feature(1, "weekly_enabled", True)
        self.db.record_news(1, [make_item(i) for i in range(3)])
        await send_weekly_job(self.context)
        await send_weekly_job(self.context)
        self.assertEqual(self.bot.send_message.await_count, 1)
        self.assertEqual(self.db.latest_delivery(1)["kind"], "weekly")

    async def test_scheduled_jobs_respect_allowed_users(self):
        class Queue:
            def __init__(self):
                self.names = []
            def get_jobs_by_name(self, name):
                return []
            def run_daily(self, callback, when, **kwargs):
                self.names.append(kwargs["name"])
        queue = Queue()
        self.db.subscribe(2, 2, "08:00")
        self.db.set_feature(2, "weekly_enabled", True)
        self.db.set_feature(2, "alerts_enabled", True)
        self.app.job_queue = queue
        schedule_user(self.app, 2)
        self.assertEqual(queue.names, [])
        with patch("bot_noticias.bot.in_quiet_hours", return_value=False), patch(
            "bot_noticias.bot.get_news", new_callable=AsyncMock,
            return_value=NewsResult([make_item(1)], 1, 0)
        ):
            await send_alerts_job(self.context)
        self.assertEqual(self.bot.send_message.await_count, 0)


if __name__ == "__main__":
    unittest.main()
