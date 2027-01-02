import unittest
from unittest.mock import patch
from app import main
from app.ai.support import answer

class AssistantChecks(unittest.IsolatedAsyncioTestCase):
    async def test_instant_answers(self):
        with patch.object(main,"connect_db") as db, patch.object(main,"get_provider") as model:
            for question, expected in [
                ("My TFT has an older screen", "DISPLAY SAMPLE"),
                ("TFT waiting", "115200"),
                ("web stuck at 75 BPM and TFT different", "Compare a TFT sample"),
                ("COM7 is connected", "serial interface"),
                ("Missing samples", "sequence gap"),
                ("Ollama timeout", "Built-in guide"),
                ("TFT white screen", "shield"),
            ]:
                result=await main.ai_chat(main.ChatRequest(message=question,include_device=False))
                self.assertIn(expected,result["text"])
            db.assert_not_called()
            model.assert_not_called()

    async def test_priority(self):
        result=await main.ai_chat(main.ChatRequest(message="chest pain and TFT waiting"))
        self.assertEqual(result["engine"],"Safety notice")
        self.assertFalse(answer("Is 75 BPM normal?"))
        self.assertFalse(answer("What is RR?"))
        self.assertFalse(answer("I am 75 years old"))

