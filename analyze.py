"""Find the most viral moments: LLM-based (Anthropic / OpenAI / Gemini) with a rule-based fallback."""
import json
import re
import urllib.error
import urllib.request
from typing import List, Optional

from . import config
from .errors import PipelineError

SYSTEM_PROMPT = """You are a short-form video editor who has studied thousands of viral TikToks, YouTube Shorts and Reels.
Given a timestamped transcript of a long video, pick the moments most likely to go viral as standalone clips.
Look for: a strong opening hook (surprising claim, question, bold statement, story start), emotional peaks, humor,
controversy, vivid stories, and clear self-contained takeaways. Each clip must make sense with no outside context,
start at the beginning of a sentence, and end at a natural stopping point (ideally a payoff or punchline).
Respond with JSON only."""

USER_TEMPLATE = """Transcript (each line is "[start_seconds-end_seconds] text"):
{transcript}

Pick up to {n} clips. Each clip should be about {target} seconds long (between {lo} and {hi} seconds). Clips must not overlap.
Return ONLY this JSON, no markdown:
{{"clips":[{{"start":<seconds>,"end":<seconds>,"title":"<catchy title under 60 chars>","score":<0-100 integer>,"reason":"<one short sentence on why it works, e.g. 'Strong opening hook'>"}}]}}
Score honestly: 90+ only for exceptional moments; most good clips are 60-85. start/end must come from the transcript timestamps."""


# ---------------------------------------------------------------- LLM transport
def _post_json(url: str, headers: dict, payload: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="ignore")[:300]
        if e.code in (401, 403):
            raise PipelineError("The LLM API key was rejected. Check the key in your .env file.", "llm_auth")
        if e.code == 429:
            raise PipelineError("The LLM API rate limit or quota was hit. Wait a moment or check your plan.", "llm_rate_limit")
        raise PipelineError(f"LLM request failed ({e.code}): {body}", "llm_failed")
    except (urllib.error.URLError, TimeoutError) as e:
        raise PipelineError(f"Couldn't reach the LLM API: {e}", "llm_failed")


def check_llm_config(provider: Optional[str] = None) -> str:
    provider = (provider or config.LLM_PROVIDER).lower()
    keys = {"anthropic": config.ANTHROPIC_API_KEY, "openai": config.OPENAI_API_KEY, "gemini": config.GEMINI_API_KEY}
    if provider == "heuristic":
        return provider
    if provider not in keys:
        raise PipelineError(f"Unknown LLM_PROVIDER '{provider}'. Use anthropic, openai, gemini or heuristic.", "llm_config")
    if not keys[provider]:
        raise PipelineError(
            f"Missing API key: set {provider.upper()}_API_KEY in your .env file "
            "(or set LLM_PROVIDER=heuristic to try the app without an LLM).", "missing_api_key")
    return provider


def call_llm(provider: str, system: str, user: str) -> str:
    if provider == "anthropic":
        d = _post_json("https://api.anthropic.com/v1/messages",
                       {"x-api-key": config.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01"},
                       {"model": config.ANTHROPIC_MODEL, "max_tokens": 2000, "system": system,
                        "messages": [{"role": "user", "content": user}]})
        return "".join(b.get("text", "") for b in d.get("content", []))
    if provider == "openai":
        d = _post_json("https://api.openai.com/v1/chat/completions",
                       {"Authorization": f"Bearer {config.OPENAI_API_KEY}"},
                       {"model": config.OPENAI_MODEL, "response_format": {"type": "json_object"},
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        return d["choices"][0]["message"]["content"]
    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent?key={config.GEMINI_API_KEY}"
        d = _post_json(url, {}, {"systemInstruction": {"parts": [{"text": system}]},
                                 "contents": [{"role": "user", "parts": [{"text": user}]}],
                                 "generationConfig": {"responseMimeType": "application/json"}})
        return d["candidates"][0]["content"]["parts"][0]["text"]
    raise PipelineError(f"Unknown provider {provider}", "llm_config")


def parse_json_loose(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                pass
    raise PipelineError("The LLM returned a response that couldn't be parsed. Try again.", "llm_failed")


# ---------------------------------------------------------------- transcript helpers
def _format_lines(segments: list) -> List[str]:
    return [f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}" for s in segments]


def _chunk(lines: List[str], max_chars: int = 60000) -> List[str]:
    chunks, cur, size = [], [], 0
    for ln in lines:
        if size + len(ln) > max_chars and cur:
            chunks.append("\n".join(cur))
            cur, size = [], 0
        cur.append(ln)
        size += len(ln) + 1
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def _snap(words: list, start: float, end: float, duration: float, lo: float, hi: float):
    """Snap to word boundaries and enforce duration limits."""
    starts = [w["start"] for w in words]
    # latest word start <= start (+small tolerance), earliest word end >= end
    s = max((t for t in starts if t <= start + 0.25), default=starts[0])
    e = min((w["end"] for w in words if w["end"] >= end - 0.25), default=words[-1]["end"])
    if e - s > hi:  # trim to last word ending within hi
        e = max((w["end"] for w in words if s < w["end"] <= s + hi), default=s + hi)
    if e - s < lo:
        e = min(duration, s + lo)
    return round(max(0.0, s), 2), round(min(duration, e), 2)


def _finalize(cands: list, words: list, duration: float, target: int, n: int) -> list:
    lo, hi = target * 0.5, target * 1.25
    out = []
    for c in sorted(cands, key=lambda c: -c["score"]):
        try:
            s, e = _snap(words, float(c["start"]), float(c["end"]), duration, lo, hi)
        except (KeyError, ValueError, TypeError):
            continue
        if e - s < 5:
            continue
        if any(min(e, o["end"]) - max(s, o["start"]) > 0.3 * min(e - s, o["end"] - o["start"]) for o in out):
            continue  # overlaps a higher-scored clip
        out.append({"start": s, "end": e, "duration": round(e - s, 2),
                    "title": str(c.get("title") or "Untitled clip")[:80],
                    "score": int(max(0, min(100, round(float(c.get("score", 50)))))),
                    "reason": str(c.get("reason") or "")[:160]})
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------- heuristic fallback
HOOK_WORDS = {"secret", "never", "always", "mistake", "truth", "nobody", "everyone", "why", "how", "worst", "best",
              "crazy", "insane", "shocking", "actually", "biggest", "stop", "need", "money", "free", "wrong", "because"}


def heuristic_candidates(transcript: dict, target: int) -> list:
    segs, words = transcript["segments"], transcript["words"]
    cands = []
    for i, s in enumerate(segs):
        j, end = i, s["end"]
        while j + 1 < len(segs) and end - s["start"] < target:
            j += 1
            end = segs[j]["end"]
        text = " ".join(x["text"] for x in segs[i:j + 1])
        dur = max(end - s["start"], 1)
        lower = text.lower()
        toks = re.findall(r"[a-z']+", lower)
        first = segs[i]["text"].lower()
        hook = 20 if ("?" in segs[i]["text"] or first.split()[:1] == ["what"] or any(k in first for k in HOOK_WORDS)) else 0
        energy = min(len(toks) / dur / 3.0, 1.0) * 25  # words per second
        emphasis = min(text.count("!") * 4 + text.count("?") * 3, 15)
        numbers = min(len(re.findall(r"\d+", text)) * 3, 9)
        power = min(sum(t in HOOK_WORDS for t in toks) * 3, 15)
        score = 35 + hook + energy + emphasis + numbers + power
        reason = ("Opens with a hook" if hook else "High-energy pacing" if energy > 15 else
                  "Dense, information-rich delivery" if power > 5 else "Self-contained segment")
        title = re.sub(r"\s+", " ", segs[i]["text"]).strip(" .,-")[:56] or "Highlight"
        cands.append({"start": s["start"], "end": end, "title": title, "score": min(score, 92), "reason": reason})
    return cands


# ---------------------------------------------------------------- public API
def find_viral_clips(transcript: dict, duration: float, target: int, n: int = 4, provider: Optional[str] = None) -> list:
    provider = check_llm_config(provider)
    words = transcript["words"]
    if provider == "heuristic":
        cands = heuristic_candidates(transcript, target)
    else:
        cands = []
        lo, hi = int(target * 0.6), int(target * 1.25)
        for chunk in _chunk(_format_lines(transcript["segments"])):
            raw = call_llm(provider, SYSTEM_PROMPT, USER_TEMPLATE.format(transcript=chunk, n=n, target=target, lo=lo, hi=hi))
            cands.extend(parse_json_loose(raw).get("clips", []))
    clips = _finalize(cands, words, duration, target, n)
    if not clips:
        raise PipelineError("Couldn't find any usable clips in this video. Try a longer video or a different target duration.", "no_clips")
    return clips
