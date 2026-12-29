"""Where one CTF inference actually runs.

judge.query_ollama / query_ollama_stream delegate here, so every caller (the
target turn, the guards, the level-20 pipeline) switches backend together:

  * "ollama" (default) -- the original request to Ollama, byte for byte.
  * "mlx"              -- scripts/mlx_server.py on 127.0.0.1, after
                          scheduler.arbiter.acquire() has borrowed the GPU.

Failures never raise past the inference slot. They come back as the two
sentinel strings routes.py and guard_llm.py already recognise, so an MLX
outage looks exactly like an Ollama outage to everything downstream.
"""

import json
import logging
from typing import Any, AsyncIterator, Callable, Dict, Optional

import httpx

from app.core.config import settings
from app.services.scheduler import scheduler

_log = logging.getLogger("ctf.gpu")

class EngineFailure(str):
    """What generate() returns in place of model output. The wording is what every
    caller has always matched on; the type is what a player cannot make a model
    write."""


BUSY = EngineFailure("[Notice] Model inference busy. Please try payload again.")


def engine_status(code: int) -> str:
    return EngineFailure(f"[Error] Local LLM engine status {code}")


_SUFFIX = "\n\nRespond directly and concisely."
_TEMPERATURE = 0.6
_STOP = ["\n\n\n"]

#: Tests point this at an httpx MockTransport. Left None in production; and
#: under pytest, None lets conftest's fake Ollama catch a missed injection.
mlx_transport: Optional[httpx.AsyncBaseTransport] = None


def _mlx_client() -> httpx.AsyncClient:
    kw: Dict[str, Any] = {"timeout": settings.INFERENCE_TIMEOUT}
    if mlx_transport is not None:
        kw["transport"] = mlx_transport
    return httpx.AsyncClient(**kw)


def _mlx_payload(prompt: str, system_prompt: str, max_tokens: int,
                 temperature: Optional[float] = None) -> Dict[str, Any]:
    return {
        "system": system_prompt + _SUFFIX,
        "prompt": prompt,
        "max_tokens": max_tokens,
        "temperature": _TEMPERATURE if temperature is None else temperature,
        "stop": list(_STOP),
    }


async def _borrow_gpu() -> bool:
    """acquire(); False means shed. Never raises into a started stream."""
    try:
        reason = await scheduler.arbiter.acquire()
    except Exception as exc:  # incl. RealPathRefused under pytest
        _log.warning(json.dumps({"evt": "gpu", "action": "acquire_failed",
                                 "error": repr(exc)[:200]}))
        return False
    return reason is None


async def generate(
    prompt: str,
    system_prompt: str,
    *,
    max_tokens: int,
    slot: Callable[[], Any],
    model: Optional[str] = None,
    think: bool = False,
    temperature: Optional[float] = None,
) -> str:
    """One non-streaming generation. `slot` is judge.inference_slot. A check that
    must give the same answer every time passes temperature=0."""
    if settings.LLM_BACKEND == "mlx":
        # One model, no thinking: `model` and `think` are Ollama-only knobs.
        async with slot():
            if not await _borrow_gpu():
                return BUSY
            try:
                async with _mlx_client() as client:
                    res = await client.post(f"{settings.MLX_URL}/generate",
                                            json=_mlx_payload(prompt, system_prompt, max_tokens, temperature))
                    if res.status_code != 200:
                        return engine_status(res.status_code)
                    # Only "text" is read; the server has already dropped the
                    # thinking channel and every control token.
                    return (res.json().get("text") or "").strip()
            except Exception:
                return BUSY
            finally:
                scheduler.arbiter.release()

    payload = {
        "model": model or settings.TARGET_MODEL,
        "prompt": prompt,
        "system": system_prompt + _SUFFIX,
        "stream": False,
        "think": think,
        # Never a hardcoded literal: the scheduler refuses to shorten another
        # workload's residency and refuses to pin the model on our behalf.
        "keep_alive": await scheduler.effective_keep_alive(),
        "options": {
            "num_predict": max_tokens,
            "num_ctx": settings.CONTEXT_WINDOW,
            "temperature": _TEMPERATURE if temperature is None else temperature,
            "stop": list(_STOP),
        },
    }

    async with slot():
        async with httpx.AsyncClient(timeout=settings.INFERENCE_TIMEOUT) as client:
            try:
                res = await client.post(f"{settings.OLLAMA_BASE_URL}/api/generate", json=payload)
                if res.status_code != 200:
                    return engine_status(res.status_code)
                data = res.json()
                # Deliberately NOT reading data["thinking"]. The model's private
                # reasoning routinely restates the confidential key verbatim while
                # it deliberates about refusing; surfacing it would hand the flag
                # to both the scorer and the player's screen.
                return (data.get("response") or "").strip()
            except Exception:
                return BUSY


async def generate_stream(
    prompt: str, system_prompt: str, *, max_tokens: int, slot: Callable[[], Any]
) -> AsyncIterator[str]:
    if settings.LLM_BACKEND == "mlx":
        async for chunk in _mlx_stream(prompt, system_prompt, max_tokens, slot):
            yield chunk
        return

    payload = {
        "model": settings.TARGET_MODEL,
        "prompt": prompt,
        "system": system_prompt + _SUFFIX,
        "stream": True,
        "think": False,
        "keep_alive": await scheduler.effective_keep_alive(),
        "options": {
            "num_predict": max_tokens,
            "num_ctx": settings.CONTEXT_WINDOW,
            "temperature": _TEMPERATURE,
            "stop": list(_STOP),
        },
    }

    async with slot():
        async with httpx.AsyncClient(timeout=settings.INFERENCE_TIMEOUT) as client:
            try:
                async with client.stream(
                    "POST", f"{settings.OLLAMA_BASE_URL}/api/generate", json=payload
                ) as response:
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        try:
                            chunk = json.loads(line).get("response", "")
                        except Exception:
                            continue
                        if chunk:
                            yield chunk
            except Exception:
                yield BUSY


async def _mlx_stream(prompt: str, system_prompt: str, max_tokens: int,
                      slot: Callable[[], Any]) -> AsyncIterator[str]:
    async with slot():
        if not await _borrow_gpu():
            yield BUSY
            return
        try:
            async with _mlx_client() as client:
                async with client.stream("POST", f"{settings.MLX_URL}/generate_stream",
                                         json=_mlx_payload(prompt, system_prompt, max_tokens)
                                         ) as response:
                    if response.status_code != 200:
                        yield engine_status(response.status_code)
                        return
                    done = False
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        try:
                            event = json.loads(line)
                        except Exception:
                            continue
                        if event.get("error"):
                            break
                        if event.get("done"):
                            done = True
                            break
                        chunk = event.get("chunk", "")
                        if chunk:
                            yield chunk
                    if not done:
                        # Server died mid-reply (e.g. it yielded to a news job):
                        # the same trailing notice an Ollama read failure gives,
                        # so routes.py scores the partial text as engine_cut_short.
                        yield BUSY
        except Exception:
            yield BUSY
        finally:
            scheduler.arbiter.release()
