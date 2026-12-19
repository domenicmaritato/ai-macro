from __future__ import annotations

import requests

from .errors import OllamaError


def chat(cfg: dict, model: str, messages: list, json_mode: bool = False,
         timeout: int = 180) -> str:
    """Send a chat request to the local Ollama server and return the reply text."""
    url = cfg["ollama_url"].rstrip("/") + "/api/chat"
    body = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0},
    }
    if json_mode:
        body["format"] = "json"
    try:
        r = requests.post(url, json=body, timeout=timeout)
    except requests.exceptions.ConnectionError:
        raise OllamaError(
            f"Can't reach Ollama at {cfg['ollama_url']}. Open the Ollama app "
            "(or run `ollama serve` in a terminal) and try again.")
    except requests.exceptions.Timeout:
        raise OllamaError("Ollama took too long to answer. The model may still be "
                          "loading, or the computer is too slow for it. Try again.")
    if r.status_code == 404:
        raise OllamaError(f"Ollama doesn't have the model '{model}'. "
                          f"Install it with:  ollama pull {model}")
    if not r.ok:
        raise OllamaError(f"Ollama error {r.status_code}: {r.text[:200]}")
    try:
        return r.json()["message"]["content"]
    except (KeyError, ValueError):
        raise OllamaError("Ollama sent back something unexpected.")
