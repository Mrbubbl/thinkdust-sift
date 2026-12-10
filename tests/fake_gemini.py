"""A stand-in for the Gemini SDK client used by the regression tests (no network, no key).

Behaviour is steered with environment variables read on every call:
  FAKE_GEMINI_FAIL=quota   every Decisions request fails with 429 (daily quota)
  FAKE_GEMINI_FAIL=embed   the embedding model answers 404 (forces the full frame scan)
  FAKE_GEMINI_FAIL=embedquota  image embeddings answer 429 (the query still works)
  FAKE_GEMINI_FAIL=embedquota_all  every embedding answers 429
  Images count as snow when they are almost white.
  FAKE_GEMINI_SPEECH=1     every clip is answered as having speech
Clips whose text mentions "snow" (or 雪) match searches about snow; everything else does not.
"""
from __future__ import annotations

import hashlib
import os
import re
from types import SimpleNamespace

CALLS = {"decisions": 0, "embed": 0, "upload": 0}


class FakeError(Exception):
    def __init__(self, code, message):
        super().__init__(f"{code} {message}")
        self.code = code


def _snowy(text: str) -> bool:
    low = text.lower()
    return "snow" in low or "雪" in text


def _texts(blocks):
    out = []
    for b in blocks:
        if isinstance(b, dict) and b.get("type") == "text":
            out.append(b["text"])
    return out


class _Decisions:
    async def create(self, model, input, questions):
        CALLS["decisions"] += 1
        if os.environ.get("FAKE_GEMINI_FAIL") == "quota":
            raise FakeError(429, "RESOURCE_EXHAUSTED: quota exceeded for today")
        texts = _texts(input)
        numbered, current = {}, None
        for b in input:  # a clip's text record, then its screenshots
            if isinstance(b, dict) and b.get("type") == "text":
                m = re.match(r"#(\d+)\s", b["text"])
                if m:
                    current = int(m.group(1))
                    numbered[current] = b["text"]
            elif isinstance(b, dict) and b.get("type") == "image" and current is not None:
                import base64, io
                from PIL import Image, ImageStat
                bright = sum(ImageStat.Stat(Image.open(io.BytesIO(base64.b64decode(b["data"]))).convert("L")).mean)
                if bright > 240:
                    numbered[current] += " snow"
        whole = " ".join(texts)
        answers = {}
        for qid, q in questions.items():
            seed = int(hashlib.sha1((qid + whole[:200]).encode()).hexdigest()[:6], 16) / 0xFFFFFF
            if q["type"] == "noul":
                m = re.match(r"m(\d+)$", qid)
                if m and numbered:
                    query = q["instructions"]
                    hit = _snowy(numbered.get(int(m.group(1)), "")) and _snowy(query)
                    value = 0.92 if hit else 0.08
                else:
                    value = round(0.2 + 0.6 * seed, 3)
                answers[qid] = SimpleNamespace(noul=value, confidence=0.9, choice=None, score=None)
            elif q["type"] == "choice":
                options = list(q["criteria"])
                pick = options[int(seed * len(options)) % len(options)]
                if os.environ.get("FAKE_GEMINI_SPEECH"):  # every clip "has someone talking in Chinese"
                    pick = next((o for o in options if "speech" in o), options[0])
                answers[qid] = SimpleNamespace(noul=None, confidence=0.8, choice=pick, score=None)
            else:
                top = len(q["criteria"]) - 1
                answers[qid] = SimpleNamespace(noul=None, confidence=0.8, choice=None, score=round(seed * top, 2))
        return SimpleNamespace(answers=answers, usage=SimpleNamespace(total_input_tokens=1000))


class _Files:
    async def upload(self, file, config=None):
        CALLS["upload"] += 1
        return SimpleNamespace(name="files/fake", uri="https://fake/files/fake", state=SimpleNamespace(name="ACTIVE"),
                               mime_type="video/mp4")

    async def get(self, name):
        return SimpleNamespace(name=name, uri="https://fake/files/fake", state=SimpleNamespace(name="ACTIVE"),
                               mime_type="video/mp4")

    async def delete(self, name):
        return None


class _Models:
    async def embed_content(self, model, contents, config=None):
        CALLS["embed"] += 1
        if os.environ.get("FAKE_GEMINI_FAIL") == "embed":
            raise FakeError(404, "models/gemini-embedding-2 is not found")
        has_image = any(getattr(c, "inline_data", None) for c in contents)
        if os.environ.get("FAKE_GEMINI_FAIL") == "embedquota_all" or (os.environ.get("FAKE_GEMINI_FAIL") == "embedquota" and has_image):
            raise FakeError(429, "RESOURCE_EXHAUSTED: embedding quota")
        text = " ".join(c for c in contents if isinstance(c, str))
        for c in contents:  # an image counts as "snow" when it is almost white
            data = getattr(getattr(c, "inline_data", None), "data", None)
            if data:
                import io
                from PIL import Image, ImageStat
                bright = sum(ImageStat.Stat(Image.open(io.BytesIO(data)).convert("L")).mean)
                text += f" image{int(bright)}" + (" snow" if bright > 240 else "")
        dim = getattr(config, "output_dimensionality", None) or 768
        vec = [0.0] * dim
        if _snowy(text):
            vec[0] = 1.0
        else:
            vec[1] = 1.0
        h = hashlib.sha1(text.encode()).digest()
        for i in range(8):
            vec[2 + i] = h[i] / 2550.0
        return SimpleNamespace(embeddings=[SimpleNamespace(values=vec)])

    async def list(self):
        async def gen():
            yield SimpleNamespace(name="models/gemini-decision-1")
        return gen()


class FakeAio:
    def __init__(self):
        self.decisions = _Decisions()
        self.files = _Files()
        self.models = _Models()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def aclose(self):
        return None


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.aio = FakeAio()


def install():
    from google import genai
    genai.Client = FakeClient
    import sift
    sift.MAX_RETRIES = 0  # a fake 429 should not wait minutes for retries
    os.environ.setdefault("GEMINI_API_KEY", "AIzaFAKE-regression-test-key-000000000000")
