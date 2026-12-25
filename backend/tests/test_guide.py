"""Synthetic prompts and fake providers only. No recordings or network needed."""
import json
import unittest
from unittest.mock import patch
from app import main
from app.ai import guide, provider


class GuideTests(unittest.IsolatedAsyncioTestCase):
    def test_regression_questions(self):
        examples = {
            "Explain RR in simple words": "rate",
            "What does ECG measure?": "ecg",
            "Why does my TFT disagree with the web display?": "demo",
            "I need help connecting ESP32 to wifi": "connection",
            "माझी हृदयगती म्हणजे काय": "rate",
            "मेरा सिग्नल क्वालिटी स्कोर क्या है": "quality",
            "How many milliseconds per sample at 500 Hz?": "timing",
            "What time is it now": "clock",
            "Where do I download a recording": "replay",
            "raw vs filtered waveform": "filter",
            "what is the capital of italy": None,
            "why do i have chest pain": None,
        }
        for prompt, intent in examples.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(guide.classify(prompt), intent)

    async def test_local_mode_avoids_provider_and_database(self):
        with patch.object(main,"connect_db") as db, patch.object(main,"get_provider") as model:
            result = await main.ai_chat(main.ChatRequest(message="What is BPM?", guide_only=True, include_device=True))
            self.assertEqual(result["engine"], "Built-in guide")
            self.assertIn("beats per minute", result["text"])
            db.assert_not_called()
            model.assert_not_called()

    async def test_notice_before_inference(self):
        with patch.object(main,"get_provider") as model:
            result = await main.ai_chat(main.ChatRequest(message="chest pain right now"))
            self.assertEqual(result["engine"], "Safety notice")
            model.assert_not_called()

    async def test_generation_failure(self):
        with patch.object(main,"provider_is_configured",return_value=True), patch.object(main,"get_provider") as model:
            model.return_value.complete.side_effect = provider.AIProviderError("failed")
            result = await main.ai_chat(main.ChatRequest(message="What is RR interval?"))
            self.assertIn("milliseconds",result["text"])
            self.assertEqual(result["engine"], "Built-in guide")

    def test_native_local_request(self):
        with patch.dict("os.environ",AI_ENABLED="true",AI_BASE_URL="http://127.0.0.1:11434/v1/chat/completions",
                        AI_MODEL="gemma4:e2b",AI_API_STYLE="chat_completions"), patch("urllib.request.build_opener") as make:
            handle = make.return_value.open.return_value.__enter__.return_value
            handle.read.return_value = b'{"message":{"content":"hello"}}'
            self.assertEqual(provider.get_provider().complete("instructions","{}"),"hello")
            req = make.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,"http://127.0.0.1:11434/api/chat")
            self.assertFalse(json.loads(req.data)["think"])
