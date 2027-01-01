"""
AI Service Module - OpenRouter Integration
"""

import json
import logging
import os
import re
import time
import urllib.request

from flask import has_request_context, request
from flask_login import current_user

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

# Override with OPENROUTER_MODELS (comma-separated) when free models change.
DEFAULT_MODELS = [
    "openrouter/free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
]
REQUEST_TIMEOUT = 20
TOTAL_TIMEOUT = 45
# Free models that can read pictures; override with OPENROUTER_VISION_MODELS
VISION_MODELS = ['openrouter/free', 'google/gemma-4-31b-it:free', 'google/gemma-4-26b-a4b-it:free']
STYLE = (
    "Write clear, well-structured Markdown that is easy to read on a phone: short headings, "
    "short paragraphs and bullet or numbered lists. Use a table only when it helps, with at most "
    "three short columns. Never use HTML tags. If asked for JSON, return only the JSON."
)

log = logging.getLogger(__name__)


LEVEL_TEXT = {
    'jhs': 'a Junior High School student',
    'shs': 'a Senior High School student preparing for WASSCE',
    'tertiary': 'a university or college student',
}
LENGTH_TEXT = {
    'short': 'Be brief: cover only what matters, usually under 250 words.',
    'medium': 'Keep it focused, usually under 450 words.',
    'detailed': 'Explain thoroughly, but never repeat yourself.',
}
MATHS = (
    "Write every mathematical or chemical expression in LaTeX: inline between \\( and \\), "
    "on its own line between $$ and $$. Use \\ce{...} for chemical equations."
)


class AIError(Exception):
    """An AI request failed. The message is safe to show to users."""


def teaching_instructions(level, length, extra=''):
    parts = [
        STYLE,
        f"Teach {LEVEL_TEXT.get(level, LEVEL_TEXT['shs'])}. Use simple English, define hard words, "
        "and give an everyday analogy or example for difficult ideas. Stay accurate; if unsure, say so.",
        LENGTH_TEXT.get(length, LENGTH_TEXT['short']),
        MATHS,
    ]
    if extra:
        parts.append(f"Additional teaching guidance: {extra}")
    return ' '.join(parts)


def _feature():
    if has_request_context() and request.endpoint:
        return request.endpoint.split('.')[-1]
    return 'other'


def _record(feature, model, ok, error=''):
    if not has_request_context():
        return
    from app.extensions import db
    from app.models import AIRequest
    user_id = current_user.id if current_user.is_authenticated else None
    db.session.add(AIRequest(user_id=user_id, feature=feature[:60], model=model[:100],
                             ok=ok, error=error[:200]))
    db.session.commit()


def get_models(configured=''):
    configured = configured or os.environ.get('OPENROUTER_MODELS', '')
    return [m.strip() for m in configured.split(',') if m.strip()] or DEFAULT_MODELS


def _check_budget():
    """Stop before the free quota runs out: a limit per student and one for the whole site."""
    from app.models import AIRequest, utcnow
    from app.settings_store import get_setting
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    calls = AIRequest.query.filter(AIRequest.created_at >= today)
    if calls.count() >= int(get_setting('ai_global_limit')):
        raise AIError("StudyHub has used today's free AI allowance. It resets at midnight GMT.")
    if current_user.is_authenticated and not current_user.is_admin:
        mine = calls.filter(AIRequest.user_id == current_user.id, AIRequest.ok.is_(True))
        if mine.count() >= int(get_setting('ai_daily_limit')):
            raise AIError("You have used today's AI requests. Try again tomorrow.")


def call_ai(prompt: str, max_tokens: int = 1024, image_url: str = '') -> str:
    """Call OpenRouter, trying each model until one answers or time runs out."""
    api_key = os.environ.get('OPENROUTER_API_KEY', '')
    if not api_key or api_key == 'your_openrouter_api_key_here':
        raise AIError("AI features are not set up yet.")

    level, length, extra, models = 'shs', 'short', '', ''
    feature = _feature()
    if has_request_context():
        from app.settings_store import get_setting
        if feature in get_setting('ai_disabled').split(','):
            raise AIError("An administrator has turned this AI feature off for now.")
        level, length = get_setting('ai_level'), get_setting('ai_length')
        extra, models = get_setting('ai_style'), get_setting('ai_models')
        _check_budget()
    content_in = prompt
    if image_url:
        content_in = [{"type": "text", "text": prompt},
                      {"type": "image_url", "image_url": {"url": image_url}}]
        models = os.environ.get('OPENROUTER_VISION_MODELS', '') or ','.join(VISION_MODELS)
    system = teaching_instructions(level, length, extra)
    if length == 'detailed':
        max_tokens = int(max_tokens * 1.5)

    deadline = time.monotonic() + TOTAL_TIMEOUT
    for model in get_models(models):
        remaining = deadline - time.monotonic()
        if remaining <= 1:
            break
        payload = json.dumps({
            "model": model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": content_in}],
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
                _record(feature, model, True)
                return content
            _record(feature, model, False, 'Empty reply')
        except Exception as error:
            log.warning("AI model %s failed: %s", model, error)
            _record(feature, model, False, f'{type(error).__name__}: {error}'.replace(api_key, '[key]'))

    raise AIError("The AI service is unavailable right now. Please try again shortly.")


def parse_json(text, opening, closing):
    """Pull a JSON array or object out of a model reply."""
    match = re.search(re.escape(opening) + r'.*' + re.escape(closing), text, re.DOTALL)
    if not match:
        return None
    raw = match.group()
    # Models write LaTeX such as \frac inside JSON without doubling the backslash. Left alone
    # that is either invalid or silently becomes a control character, so double it first.
    repaired = re.sub(r'(?<!\\)\\(?!["\\/]|n(?![a-z])|u[0-9a-fA-F]{4})', r'\\\\', raw)
    try:
        return json.loads(repaired)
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
