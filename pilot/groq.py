"""Opt-in Groq transport. A provider selection contains an ID, never a credential."""
from dataclasses import dataclass
import http.client
import json
import os
import re
import ssl

from .cases import ROOT


MODELS = ("openai/gpt-oss-20b", "openai/gpt-oss-120b")
HOST = "api.groq.com"
SECRET = re.compile(r"gsk_[A-Za-z0-9_-]{20,}")
MAX_RESPONSE = 256 * 1024


class ModelError(Exception):
    """Only display sanitized messages to the CLI, browser and reports."""


class GroqError(ModelError):
    pass


@dataclass(frozen=True)
class Groq:
    name: str

    def __post_init__(self):
        if self.name not in MODELS:
            raise ValueError("Select a supported Groq model.")


def target(data, local):
    """Plain model strings always select local Ollama, even if they resemble a hosted ID."""
    provider = data.get("provider", "ollama")
    if provider == "ollama" and not data.get("cloud_model") and not data.get("cloud_consent"):
        return local
    if provider != "groq" or data.get("cloud_consent") is not True:
        raise ValueError("Choose Groq explicitly and confirm sending the visible task to the cloud.")
    return Groq(data.get("cloud_model"))


def label(model):
    return "Groq · " + model.name if isinstance(model, Groq) else model


def worker_env():
    return {k: v for k, v in os.environ.items() if k.upper() != "GROQ_API_KEY"}


def _key():
    """Read only on a deliberate Groq call. Never source the file or mutate os.environ."""
    path = ROOT / ".env"
    try:
        if path.is_symlink():
            raise ValueError
        if path.exists():
            if not path.is_file() or path.stat().st_size > 16384 or path.stat().st_nlink != 1:
                raise ValueError
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            values = [s.split("=", 1)[1].strip() for s in lines
                      if re.match(r"^\s*(?:export\s+)?GROQ_API_KEY\s*=", s)]
            if len(values) > 1:
                raise ValueError
            value = values[0] if values else ""
            if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
                value = value[1:-1]
        else:
            value = os.environ.get("GROQ_API_KEY", "").strip()
        if not SECRET.fullmatch(value):
            raise ValueError
        return value
    except (OSError, ValueError):
        raise GroqError("Set a single valid GROQ_API_KEY in the private .env file beside run.py.") from None


def _error(status, retry):
    if status == 429:
        wait = f" Wait {retry} seconds." if re.fullmatch(r"\d{1,6}", retry or "") else " Try again later."
        return "Groq rate limit reached." + wait
    return {
        400: "Groq rejected the request. Check model support and shorten the input.",
        401: "Groq rejected the key. Replace GROQ_API_KEY in .env and check again.",
        403: "Groq denied access. Check the account and its model permissions.",
        404: "Groq model unavailable. Choose another supported model.",
        413: "Groq request too large. Shorten the visible task.",
        422: "Groq could not produce a structured result. Try a different model."
    }.get(status, f"Groq returned HTTP {status}. No automatic retry or fallback.")


def _request(body=None):
    key = _key()
    if body is not None and SECRET.search(body):
        raise GroqError("Remove credentials from the visible inputs before using Groq.")
    # Fixed TLS origin. http.client does not follow redirects or use environment proxies.
    conn = None
    try:
        conn = http.client.HTTPSConnection(HOST, timeout=45, context=ssl.create_default_context())
        headers = {"Authorization": "Bearer " + key, "User-Agent": "PatchPilot/3",
                   "Content-Type": "application/json"}
        if body is None:
            conn.request("GET", "/openai/v1/models", headers=headers)
        else:
            conn.request("POST", "/openai/v1/chat/completions", body.encode("utf-8"), headers)
        res = conn.getresponse()
        if res.status != 200:
            raise GroqError(_error(res.status, res.getheader("Retry-After")))
        raw = res.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise GroqError("Groq response exceeded the size limit.")
        return json.loads(raw)
    except TimeoutError:
        raise GroqError("Groq timed out. Check the connection or select local Ollama.") from None
    except (http.client.HTTPException, OSError, ValueError, RecursionError):
        raise GroqError("Could not read a valid response from Groq. Check your connection.") from None
    finally:
        if conn is not None:
            conn.close()


def check_access(model):
    if not isinstance(model, Groq):
        raise ValueError("Select a Groq model to check its availability.")
    response = _request()
    items = response.get("data") if isinstance(response, dict) else None
    if not isinstance(items, list):
        raise GroqError("Groq returned an unreadable model list.")
    if not any(isinstance(m, dict) and m.get("id") == model.name for m in items):
        raise GroqError("The selected model is missing from your Groq model list.")
    return {"ready": True, "model": model.name}


def complete(payload):
    """Translate the shared visible-only task into a tool-free Chat Completions request."""
    model = payload["model"]
    if not isinstance(model, Groq):
        raise ValueError("Missing Groq selection.")
    options = payload["options"]
    body = {"model": model.name, "messages": payload["messages"], "stream": False,
            "temperature": options["temperature"], "max_completion_tokens": 2048,
            "reasoning_effort": "low"}
    if "format" in payload:
        schema = {**payload["format"], "additionalProperties": False}
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "repair_result", "strict": True, "schema": schema}}
    response = _request(json.dumps(body))
    try:
        choice = response["choices"][0]
        message = choice["message"]
        value = message["content"]
        if (choice.get("finish_reason") != "stop" or message.get("tool_calls")
                or not isinstance(value, str) or not value.strip() or SECRET.search(value)):
            raise ValueError
        value.encode("utf-8")
        return value.strip()
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        raise GroqError("Groq returned an incomplete or invalid reply. No proposal was accepted.") from None
