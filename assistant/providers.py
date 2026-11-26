"""Proveedores de modelo intercambiables.

El resto del codigo solo llama a provider.generate(system, user, seed). Detras puede haber
Ollama (local, gratis), otro servicio, o un proveedor falso para probar el pipeline sin modelo.
"""
import os
import time

import httpx


class ProviderError(Exception):
    """El modelo no esta disponible o no respondio a tiempo."""


class OllamaProvider:
    def __init__(self, model=None, host=None, timeout=300, num_predict=700):
        self.model = model or os.environ.get("AI_MODEL", "qwen3:8b")
        self.host = host or os.environ.get("OLLAMA_URL", "http://localhost:11434")
        self.timeout = timeout
        self.num_predict = num_predict

    def generate(self, system: str, user: str, seed: int = 0, temperature: float = 0.0) -> dict:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "think": False,
            "format": "json",
            "keep_alive": "30m",
            "options": {"temperature": temperature, "seed": seed, "num_predict": self.num_predict},
        }
        t0 = time.time()
        try:
            r = httpx.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
            r.raise_for_status()
        except httpx.TimeoutException as e:
            raise ProviderError(f"tiempo de espera agotado ({self.timeout}s)") from e
        except httpx.HTTPError as e:
            raise ProviderError(f"no se pudo usar Ollama: {e}") from e
        d = r.json()
        return {
            "text": d.get("message", {}).get("content", ""),
            "seconds": round(time.time() - t0, 2),
            "eval_count": d.get("eval_count"),
            "model": self.model,
        }


def _http_post(url, payload, headers, timeout, what):
    try:
        r = httpx.post(url, json=payload, headers=headers, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except httpx.TimeoutException as e:
        raise ProviderError(f"tiempo de espera agotado ({timeout}s)") from e
    except httpx.HTTPStatusError as e:
        # no se incluye la clave ni el cuerpo completo en el mensaje
        raise ProviderError(f"{what} respondio HTTP {e.response.status_code}") from e
    except httpx.HTTPError as e:
        raise ProviderError(f"no se pudo usar {what}: {type(e).__name__}") from e


class GeminiProvider:
    """Google Gemini por API REST (requiere GEMINI_API_KEY). NOTA: el modelo gratuito puede
    enviar los datos a Google; con los casos SINTETICOS de este laboratorio no hay problema,
    pero no uses datos reales."""

    def __init__(self, model=None, api_key=None, timeout=120, max_tokens=4096):
        # Modelo por defecto: el que la documentacion de Google recomienda para proyectos nuevos al 25-nov-2026.
        # Los nombres cambian: verifiquelo en Google AI Studio y fijelo con AI_MODEL.
        self.model = model or os.environ.get("AI_MODEL", "gemini-3.5-flash-lite")
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.base = os.environ.get("GEMINI_URL", "https://generativelanguage.googleapis.com/v1beta")
        self.timeout = timeout
        self.max_tokens = max_tokens

    def generate(self, system, user, seed=0, temperature=0.0):
        if not self.api_key:
            raise ProviderError("falta la variable GEMINI_API_KEY")
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": temperature, "seed": seed, "maxOutputTokens": self.max_tokens,
                "responseMimeType": "application/json",
            },
        }
        t0 = time.time()
        d = _http_post(f"{self.base}/models/{self.model}:generateContent", payload,
                       {"x-goog-api-key": self.api_key}, self.timeout, "Gemini")
        try:
            text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError, TypeError):
            raise ProviderError("Gemini no devolvio texto (posible bloqueo o limite de uso)")
        return {"text": text, "seconds": round(time.time() - t0, 2),
                "eval_count": (d.get("usageMetadata") or {}).get("candidatesTokenCount"), "model": self.model}


class OpenAICompatProvider:
    """Cualquier servicio con API tipo OpenAI (OpenAI, Groq, OpenRouter, LM Studio, vLLM...).
    Variables: OPENAI_API_KEY, OPENAI_BASE_URL (por defecto https://api.openai.com/v1), AI_MODEL."""

    def __init__(self, model=None, api_key=None, base_url=None, timeout=120, max_tokens=1500):
        self.model = model or os.environ.get("AI_MODEL", "gpt-4o-mini")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.base = (base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.timeout = timeout
        self.max_tokens = max_tokens

    def generate(self, system, user, seed=0, temperature=0.0):
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature, "seed": seed, "max_tokens": self.max_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        t0 = time.time()
        d = _http_post(f"{self.base}/chat/completions", payload, headers, self.timeout, "el servicio OpenAI-compatible")
        try:
            text = d["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise ProviderError("respuesta sin texto del servicio OpenAI-compatible")
        return {"text": text, "seconds": round(time.time() - t0, 2),
                "eval_count": (d.get("usage") or {}).get("completion_tokens"), "model": self.model}


def make_provider(name=None):
    """AI_PROVIDER = ollama (por defecto) | gemini | openai"""
    name = (name or os.environ.get("AI_PROVIDER", "ollama")).lower()
    if name == "ollama":
        return OllamaProvider()
    if name == "gemini":
        return GeminiProvider()
    if name in ("openai", "openai_compat"):
        return OpenAICompatProvider()
    raise ValueError(f"proveedor desconocido: {name} (usa ollama, gemini u openai)")


class FakeProvider:
    """Proveedor simulado para pruebas: devuelve respuestas preparadas (texto) o lanza excepciones."""

    model = "fake"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate(self, system, user, seed=0, temperature=0.0):
        self.calls.append({"system": system, "user": user, "seed": seed, "temperature": temperature})
        item = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(item, Exception):
            raise item
        return {"text": item, "seconds": 0.0, "eval_count": None, "model": "fake"}
