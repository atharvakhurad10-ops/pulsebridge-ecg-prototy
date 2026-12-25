"""Minimal provider adapters for Responses and chat-completions wire formats.

Provider URL, model, API style, and key are runtime configuration. Different
provider API shapes can be implemented behind this interface without changing
the routes.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlparse


class AIProviderError(RuntimeError):
    pass


class TextProvider:
    def complete(self, instructions: str, prompt: str) -> str:
        raise NotImplementedError


class LocalOllama(TextProvider):
    """Use the native loopback endpoint and avoid system proxy settings."""
    def __init__(self, base_url: str, model: str):
        self.url = f"http://127.0.0.1:{urlparse(base_url).port}/api/chat"
        self.model = model

    def complete(self, instructions: str, prompt: str) -> str:
        # Keep the system instructions and question, trim old history first.
        user = json.loads(prompt)
        while user.get("previous") and len(json.dumps(user, ensure_ascii=False)) > 4600:
            user["previous"].pop(0)
        payload = {
            "model": self.model, "stream": False, "think": False, "keep_alive": "10m",
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": json.dumps(user, ensure_ascii=False)}],
            "options": {"temperature": 0.15, "num_ctx": 4096, "num_predict": 360, "num_gpu": 0},
        }
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(self.url, data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with client.open(request, timeout=75) as response:
                result = json.load(response)
            answer = result.get("message", {}).get("content")
            if isinstance(answer, str) and answer.strip() and result.get("done_reason") != "length":
                return answer.strip()
            raise AIProviderError("Incomplete local answer")
        except (OSError, ValueError, AttributeError) as error:
            raise AIProviderError("Local model unavailable") from error


class ResponsesAPIProvider(TextProvider):
    def __init__(self, base_url: str, model: str, api_key: str, api_style: str = "responses", timeout: float = 90.0):
        self.api_style = api_style
        self.url = base_url.rstrip("/")
        suffix = "/v1/chat/completions" if api_style == "chat_completions" else "/responses"
        if not self.url.endswith(suffix):
            self.url += suffix
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def complete(self, instructions: str, prompt: str) -> str:
        if self.api_style == "chat_completions":
            data = {"model": self.model, "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt}], "max_tokens": 700}
        else:
            data = {"model": self.model, "instructions": instructions,
                    "input": prompt, "max_output_tokens": 700}
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(self.url, data=json.dumps(data).encode("utf-8"), method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Never include the submitted prompt or credential in API logs/errors.
            raise AIProviderError(f"AI provider returned HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AIProviderError(f"AI provider request failed ({type(exc).__name__})") from None

        if self.api_style == "chat_completions":
            choices = payload.get("choices", [])
            if choices:
                message = choices[0].get("message", {})
                text = message.get("content")
                if isinstance(text, str) and text.strip():
                    return text.strip()
        if isinstance(payload.get("output_text"), str) and payload["output_text"].strip():
            return payload["output_text"].strip()
        parts: list[str] = []
        for item in payload.get("output", []):
            for content in item.get("content", []):
                if content.get("type") in {"output_text", "text"} and content.get("text"):
                    parts.append(content["text"])
        result = "\n".join(parts).strip()
        if not result:
            raise AIProviderError("AI provider returned no text")
        return result


def provider_is_configured() -> bool:
    style = os.getenv("AI_API_STYLE", "responses").lower()
    base_url = os.getenv("AI_BASE_URL", "")
    host = urlparse(base_url).hostname
    local_endpoint = host in {"localhost", "127.0.0.1", "::1"}
    key_ok = bool(os.getenv("AI_API_KEY")) or (style == "chat_completions" and local_endpoint)
    return (os.getenv("AI_ENABLED", "false").lower() == "true"
            and style in {"responses", "chat_completions"}
            and key_ok and bool(os.getenv("AI_BASE_URL")) and bool(os.getenv("AI_MODEL")))


def get_provider() -> TextProvider:
    if not provider_is_configured():
        raise AIProviderError("AI is not enabled or provider settings are incomplete")
    base = urlparse(os.environ["AI_BASE_URL"])
    if (base.hostname in {"localhost", "127.0.0.1"} and base.scheme == "http"
            and base.port == 11434 and os.getenv("AI_API_STYLE") == "chat_completions"):
        return LocalOllama(os.environ["AI_BASE_URL"], os.environ["AI_MODEL"])
    return ResponsesAPIProvider(os.environ["AI_BASE_URL"], os.environ["AI_MODEL"],
                                os.getenv("AI_API_KEY", ""), os.getenv("AI_API_STYLE", "responses").lower())
