"""
AI Service Module - OpenRouter Integration
"""

import json
import logging
import os
import re
import time
import urllib.request

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

# Override with OPENROUTER_MODELS (comma-separated) when free models change.
DEFAULT_MODELS = [
    "openrouter/free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
]
REQUEST_TIMEOUT = 20
TOTAL_TIMEOUT = 45
STYLE = (
    "Write clear, well-structured Markdown that is easy to read on a phone: short headings, "
    "short paragraphs and bullet or numbered lists. Use a table only when it helps, with at most "
    "three short columns. Never use HTML tags. If asked for JSON, return only the JSON."
)

log = logging.getLogger(__name__)


class AIError(Exception):
    """An AI request failed. The message is safe to show to users."""


def get_models():
    configured = os.environ.get('OPENROUTER_MODELS', '')
    return [m.strip() for m in configured.split(',') if m.strip()] or DEFAULT_MODELS


def call_ai(prompt: str, max_tokens: int = 1024) -> str:
    """Call OpenRouter, trying each model until one answers or time runs out."""
    api_key = os.environ.get('OPENROUTER_API_KEY', '')
    if not api_key or api_key == 'your_openrouter_api_key_here':
        raise AIError("AI features are not set up yet.")

    deadline = time.monotonic() + TOTAL_TIMEOUT
    for model in get_models():
        remaining = deadline - time.monotonic()
        if remaining <= 1:
            break
        payload = json.dumps({
            "model": model,
            "messages": [{"role": "system", "content": STYLE},
                         {"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        }).encode("utf-8")
        req = urllib.request.Request(
            OPENROUTER_API_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "X-Title": "StudyHub"
            },
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=min(REQUEST_TIMEOUT, remaining)) as response:
                data = json.loads(response.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            if content and content.strip():
                return content
        except Exception as error:
            log.warning("AI model %s failed: %s", model, error)

    raise AIError("The AI service is unavailable right now. Please try again shortly.")


def parse_json(text, opening, closing):
    """Pull a JSON array or object out of a model reply."""
    match = re.search(re.escape(opening) + r'.*' + re.escape(closing), text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group())
    except ValueError:
        return None


def summarize_note(title: str, content: str) -> str:
    return call_ai(f"""You are a helpful study assistant. Summarize this study note in 3-5 bullet points focusing on key concepts.

Note Title: {title}
Note Content: {content}

Bullet-point summary:""")


def generate_quiz(title: str, content: str) -> str:
    return call_ai(f"""You are a study assistant. Generate 5 quiz questions with answers based on this note. Mix multiple choice, short answer, and true/false.

Note Title: {title}
Note Content: {content}

Format:
Q1: [Question]
Answer: [Answer]""", max_tokens=1500)


def explain_topic(title: str, content: str) -> str:
    return call_ai(f"""You are a friendly tutor. Explain this study note simply for a new student. Use analogies where helpful.

Note Title: {title}
Note Content: {content}

Simple explanation:""")


def improve_note(title: str, content: str) -> str:
    return call_ai(f"""You are an expert study coach. Review this note and suggest:
1. Missing important points
2. Better organization
3. Key terms to define
4. Related topics to explore

Note Title: {title}
Note Content: {content}

Suggestions:""")


def chat_with_note(title: str, content: str, user_question: str) -> str:
    return call_ai(f"""You are a study assistant. Answer the student's question based on their note.

Note Title: {title}
Note Content: {content}

Question: {user_question}
Answer:""")


def generate_study_plan(subjects_data: list) -> str:
    subjects_summary = "\n".join([
        f"- {s['name']}: {s['note_count']} notes"
        for s in subjects_data
    ])
    return call_ai(f"""You are a study coach. Create a practical 7-day study plan for a student with these subjects:

{subjects_summary}

Include daily time slots, subject tips, and encouragement:""", max_tokens=1500)
