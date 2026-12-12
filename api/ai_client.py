"""
One switchable AI client for the app. Every AI task (the research memo, governance policy reading) calls chat() here,
so changing where the AI runs is a settings change, not a code change.

Settings (environment variables):
  AI_PROVIDER   lmstudio | ollama | openai | gemini | custom
                Left blank: gemini when GEMINI_API_KEY is set (the live site's current setup), otherwise lmstudio.
  AI_BASE_URL   The OpenAI-compatible address, e.g. a university GPU server. Optional for the named providers.
  AI_MODEL      Model name. Optional for lmstudio/ollama: the first model the server lists is used.
  AI_API_KEY    Key for the server, if it needs one (LM Studio and Ollama don't).
  AI_MEMO_MODEL Model for the AI Memo only. Blank: "ilstu-coder" on ISU's server (free to ISU), otherwise AI_MODEL.

LM Studio, Ollama, vLLM (what most university GPU servers run) and OpenAI all speak the same "chat completions"
format, so one code path covers all of them. Gemini keeps Google's own library, which the live site already uses.
"""
import json
import os
import re
import time

import httpx

PRESETS = {
    "lmstudio": {"base_url": "http://localhost:1234/v1"},
    "ollama": {"base_url": "http://localhost:11434/v1"},
    "openai": {"base_url": "https://api.openai.com/v1", "key_env": "OPENAI_API_KEY", "model": "gpt-5-mini"},
    "gemini": {"key_env": "GEMINI_API_KEY", "models": ["gemini-3.8-flash", "gemini-3.6-flash"]},
    "custom": {},
}
# Local models on a laptop CPU can take minutes on a long prompt
TIMEOUT = float(os.environ.get("AI_TIMEOUT", "600"))


class AIError(Exception):
    def __init__(self, message, busy=False):
        super().__init__(message)
        self.busy = busy  # a rate limit: worth trying again later


def settings():
    provider = (os.environ.get("AI_PROVIDER") or "").strip().lower()
    if not provider:
        provider = "custom" if os.environ.get("AI_BASE_URL") else "gemini" if os.environ.get("GEMINI_API_KEY") else "lmstudio"
    if provider not in PRESETS:
        raise AIError(f"Unknown AI_PROVIDER '{provider}'. Use one of: {', '.join(PRESETS)}.")
    p = PRESETS[provider]
    base_url = (os.environ.get("AI_BASE_URL") or p.get("base_url") or "").rstrip("/")
    api_key = os.environ.get("AI_API_KEY") or os.environ.get(p.get("key_env", ""), "")
    model = os.environ.get("AI_MODEL") or p.get("model", "")
    return {"provider": provider, "base_url": base_url, "api_key": api_key, "model": model}


def memo_model():
    """The model the AI Memo uses. ISU's free coding model by default on ISU's server, so the long memo doesn't
    spend ISU's paid Claude budget; AI_MEMO_MODEL overrides it. None means the normal AI_MODEL."""
    s = settings()
    if s["provider"] == "gemini":
        return None
    return os.environ.get("AI_MEMO_MODEL") or ("ilstu-coder" if "ilstu.edu" in s["base_url"] else None)


def describe(list_models=False):
    """Where the AI runs, for the /api/ai-status page. Never includes the key. With list_models, also the models the
    server offers, so a faster or non-thinking one can be picked for AI_MODEL."""
    s = settings()
    out = {"provider": s["provider"], "base_url": s["base_url"] or None, "model": s["model"] or None,
           "has_key": bool(s["api_key"]), "memo_model": memo_model() or s["model"] or None}
    if list_models and s["base_url"]:
        try:
            r = httpx.get(f"{s['base_url']}/models", headers=_headers(s), timeout=10)
            r.raise_for_status()
            out["available_models"] = [m["id"] for m in r.json().get("data", [])]
        except (httpx.HTTPError, ValueError, KeyError) as e:
            out["available_models"] = f"couldn't list ({type(e).__name__})"
    return out


def chat(prompt, system=None, json_mode=False, max_tokens=None, model=None, timeout=None):
    """Sends one prompt and returns {"text", "usage", "model", "provider"}. Temperature 0, so the same filing gives
    the same answer each time. model overrides AI_MODEL, and timeout (seconds) AI_TIMEOUT, for this one call."""
    s = settings()
    if model:
        s["model"] = model
    if s["provider"] == "gemini":
        return _gemini(s, prompt, system)
    if not s["base_url"]:
        raise AIError("AI_BASE_URL is not set.")
    return _openai_compatible(s, prompt, system, json_mode, max_tokens, timeout or TIMEOUT)


def _headers(s):
    return {"Authorization": f"Bearer {s['api_key']}"} if s["api_key"] else {}


def first_model(s):
    """The first model the server lists. In LM Studio that's the model currently loaded."""
    try:
        r = httpx.get(f"{s['base_url']}/models", headers=_headers(s), timeout=10)
        r.raise_for_status()
        models = [m["id"] for m in r.json().get("data", []) if "embed" not in m["id"].lower()]
    except httpx.HTTPError as e:
        raise AIError(f"Can't reach the AI server at {s['base_url']} ({e}). Is it running?")
    if not models:
        raise AIError(f"The AI server at {s['base_url']} has no model loaded.")
    return models[0]


def _openai_compatible(s, prompt, system, json_mode, max_tokens, timeout=TIMEOUT):
    model = s["model"] or first_model(s)
    # Claude through a proxy (ISU's LiteLLM -> Bedrock): Sonnet 5.5 rejects temperature 0, and LiteLLM turns
    # reasoning_effort into a thinking budget that newer Claude models reject. Send it the plain request.
    plain = s["provider"] == "openai" or "claude" in model.lower()
    if not plain:
        # Qwen-style models "think" first by default, which spends the token budget before the answer. "/no_think"
        # is Qwen's in-prompt switch: plain text, so no server can reject it (ISU's LiteLLM proxy fails on the
        # chat_template_kwargs field with a 500), and other models ignore it.
        prompt = f"{prompt}\n\n/no_think"
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": model, "messages": messages}
    if not plain:
        body["temperature"] = 0
    if max_tokens:
        body["max_tokens"] = max_tokens
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if not plain:
        # The standard way to ask a reasoning model to think less; part of the OpenAI format, so proxies accept it
        body["reasoning_effort"] = "low"
    started = time.time()
    try:
        r = httpx.post(f"{s['base_url']}/chat/completions", json=body, headers=_headers(s), timeout=timeout)
        optional = [k for k in ("response_format", "reasoning_effort") if k in body]
        if optional and (r.status_code == 400 or r.status_code >= 500):
            # Some servers reject json_object or reasoning_effort; the prompt asks for JSON anyway
            for k in optional:
                body.pop(k)
            r = httpx.post(f"{s['base_url']}/chat/completions", json=body, headers=_headers(s), timeout=timeout)
    except httpx.HTTPError as e:
        raise AIError(f"Can't reach the AI server at {s['base_url']} ({e}). Is it running?")
    if r.status_code == 429:
        raise AIError("The AI server is busy (rate limit). Try again in a minute.", busy=True)
    if r.status_code >= 400:
        raise AIError(f"The AI server returned {r.status_code}: {r.text[:300]}")
    data = r.json()
    usage = data.get("usage") or {}
    choice = data["choices"][0]
    msg = choice.get("message") or {}
    text = msg.get("content") or ""
    if not text.strip():
        # Some servers put a thinking model's whole output in a separate field and leave content empty
        text = msg.get("reasoning_content") or msg.get("reasoning") or ""
    return {
        "text": text,
        "usage": {"input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens")} if usage else None,
        "model": data.get("model") or model,
        "provider": s["provider"],
        "finish": choice.get("finish_reason"),
        "seconds": round(time.time() - started, 1),
    }


def parse_json(text):
    """The JSON object in a model's reply. Handles what models wrap around it: a <think> block (closed or cut off),
    ```json fences, and sentences before or after. Takes the last complete object, since a model that thinks out
    loud may write draft objects before its final one."""
    text = re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.DOTALL)
    text = re.sub(r"```(?:json)?", "", text)
    decoder, found, pos = json.JSONDecoder(), None, text.find("{")
    while pos != -1:
        try:
            obj, end = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            pos = text.find("{", pos + 1)
            continue
        if isinstance(obj, dict):
            found = obj
        pos = text.find("{", end)  # past this object, so its nested objects aren't taken for the answer
    if found is None:
        raise ValueError("no JSON in the reply")
    return found


def reply_json(reply):
    """parse_json on a chat() reply, with a plain reason when it fails."""
    try:
        return parse_json(reply["text"])
    except ValueError:
        if reply.get("finish") == "length":
            raise ValueError("the model ran out of its word limit before finishing")
        if not (reply["text"] or "").strip():
            raise ValueError("the model sent back an empty reply")
        raise


def _gemini(s, prompt, system):
    if not s["api_key"]:
        raise AIError("GEMINI_API_KEY is not set on the API server.")
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=s["api_key"])
    config = types.GenerateContentConfig(system_instruction=system) if system else None
    models = [s["model"]] if s["model"] else PRESETS["gemini"]["models"]
    response, last_error, started = None, None, time.time()
    # A 503 is retried once; a 429 moves to the next model instead of retrying (same rule as app.py)
    for model_name in models:
        for attempt in range(2):
            try:
                response = client.models.generate_content(model=model_name, contents=prompt, config=config)
                break
            except Exception as err:
                last_error = err
                if attempt == 0 and ("503" in str(err) or "UNAVAILABLE" in str(err)):
                    time.sleep(3)
                    continue
                break
        if response:
            break
    if not response:
        if "429" in str(last_error) or "RESOURCE_EXHAUSTED" in str(last_error):
            raise AIError("The AI writer is busy (free-tier limit). Try again in a minute.", busy=True)
        raise AIError(f"Failed to generate: {last_error}")
    usage = None
    if getattr(response, "usage_metadata", None):
        usage = {"input": response.usage_metadata.prompt_token_count, "output": response.usage_metadata.candidates_token_count}
    return {"text": response.text, "usage": usage, "model": model_name, "provider": "gemini",
            "seconds": round(time.time() - started, 1)}
