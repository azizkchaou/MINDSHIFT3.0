"""Build a demo chat history for AI Wrapped: the real Claude export + synthetic conversations.

    python scripts/make_demo_conversations.py

Reads   exports/conversations.json          (the real export, left untouched)
Writes  exports/demo/conversations.json     (real + synthetic, same Claude export format)

    python scripts/make_demo_conversations.py --public

Writes  app/public/demo/conversations.json  (synthetic only, no real data or account id), the file
the app's "Try it with demo data" button loads, so anyone can try AI Wrapped without an export.

Synthetic conversations carry "synthetic": true, and their assistant messages carry a
"model" field (real Claude exports don't record the model). Fixed seed: same output every run.
"""
from __future__ import annotations

import json
import random
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "exports" / "conversations.json"
OUT = ROOT / "exports" / "demo" / "conversations.json"
PUBLIC_OUT = ROOT / "app" / "public" / "demo" / "conversations.json"

N_CONVERSATIONS = 100
START, END = datetime(2026, 8, 20), datetime(2026, 11, 18)  # inside the dataset's range

# Claude models present in the dataset's latest snapshot.
OPUS, SONNET, HAIKU = "Claude 4.1 Opus", "Claude 4.5 Sonnet", "Claude 4.5 Haiku"

# (weight, title, user prompts, model choices, answer words (min, max), turns (min, max))
# Weights shape the habits Wrapped should find: big models on simple requests, long answers.
SCENARIOS = [
    (14, "Fix a typo", ["Fix the typos in this paragraph: {x}", "Is this sentence correct? {x}"],
     [OPUS, OPUS, SONNET], (120, 450), (1, 2)),
    (12, "Quick question", ["What is the capital of {x}?", "Convert 30 euros to dinars", "What does {x} mean?"],
     [OPUS, SONNET, SONNET], (150, 600), (1, 2)),
    (10, "Write an email", ["Write a short email to my professor about {x}", "Reply politely to this message: {x}"],
     [OPUS, SONNET], (200, 700), (1, 3)),
    (12, "Debug my code", ["My Python script crashes with KeyError in {x}, here is the code...",
                           "Why does my React component re-render forever? {x}"],
     [SONNET, OPUS, SONNET], (400, 1200), (3, 8)),
    (8, "Explain a concept", ["Explain {x} like I'm a student", "What's the difference between {x} and a list?"],
     [OPUS, SONNET, HAIKU], (500, 1400), (1, 4)),
    (8, "Summarize a document", ["Summarize this 20-page report on {x}", "Give me the key points of this paper about {x}"],
     [SONNET, OPUS], (300, 900), (1, 3)),
    (7, "Math homework", ["Solve this integral: {x}", "Prove that {x} is irrational"],
     [OPUS, SONNET], (300, 1000), (1, 3)),
    (8, "Brainstorm ideas", ["Give me 10 ideas for {x}", "Names for a startup about {x}"],
     [OPUS, SONNET, HAIKU], (300, 900), (2, 5)),
    (6, "Translate", ["Translate to French: {x}", "Translate this paragraph into Arabic: {x}"],
     [OPUS, SONNET, HAIKU], (80, 300), (1, 2)),
    (5, "Plan a trip", ["Plan 3 days in {x} on a student budget"],
     [SONNET, OPUS], (500, 1300), (2, 4)),
    (5, "Write a report section", ["Write the introduction of my report on {x}"],
     [OPUS, SONNET], (700, 1500), (2, 5)),
    (5, "SQL query", ["Write a SQL query to get the top 5 customers by {x}"],
     [OPUS, SONNET], (150, 500), (1, 3)),
]
FILLERS = ["Sfax", "climate change", "machine learning", "recursion", "sqrt(2)", "Tunisia",
           "renewable energy", "the internship", "a mobile app", "data cleaning", "photosynthesis",
           "customer revenue", "the exam schedule", "Rome", "transformers", "water scarcity"]
WORDS = ("the model data result step value function answer case example point list then "
         "this that with from into also because so we can use more less first next").split()


def _text(rng: random.Random, n_words: int) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(n_words)).capitalize() + "."


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.000000Z")


def make_conversation(rng: random.Random, account: dict) -> dict:
    weights = [s[0] for s in SCENARIOS]
    _, title, prompts, models, (lo, hi), (tmin, tmax) = rng.choices(SCENARIOS, weights=weights)[0]
    model = rng.choice(models)
    start = START + timedelta(seconds=rng.randrange(int((END - START).total_seconds())))
    messages, parent, t = [], "00000000-0000-4000-8000-000000000000", start
    for _ in range(rng.randint(tmin, tmax)):
        for sender in ("human", "assistant"):
            if sender == "human":
                text = rng.choice(prompts).format(x=rng.choice(FILLERS))
            else:
                text = _text(rng, rng.randint(lo, hi))
            mid = str(uuid.UUID(int=rng.getrandbits(128), version=4))
            msg = {"uuid": mid, "text": text, "content": [{"type": "text", "text": text}],
                   "sender": sender, "created_at": _iso(t), "updated_at": _iso(t),
                   "attachments": [], "files": [], "parent_message_uuid": parent}
            if sender == "assistant":
                msg["model"] = model
            messages.append(msg)
            parent, t = mid, t + timedelta(seconds=rng.randint(10, 240))
    return {"uuid": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
            "name": title, "summary": "", "created_at": _iso(start), "updated_at": _iso(t),
            "account": account, "chat_messages": messages, "synthetic": True}


def main(public: bool = False) -> None:
    real = [] if public else (json.loads(REAL.read_text(encoding="utf-8")) if REAL.exists() else [])
    account = real[0]["account"] if real else {"uuid": "demo-account"}
    rng = random.Random(42)
    synthetic = [make_conversation(rng, account) for _ in range(N_CONVERSATIONS)]
    merged = sorted(real + synthetic, key=lambda c: c["created_at"])
    out = PUBLIC_OUT if public else OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(merged, ensure_ascii=False, indent=None if public else 1), encoding="utf-8")
    print(f"{len(real)} real + {len(synthetic)} synthetic conversations -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main(public="--public" in sys.argv)
