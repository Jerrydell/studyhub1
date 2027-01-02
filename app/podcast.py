"""Splitting a note into parts and preparing text to be read aloud. No AI here."""

import hashlib
import re

from app.plain_text import plain_text

MAX_PART = 1800


def split_parts(content):
    """[{title, text, hash}]: by headings where there are any, otherwise by paragraphs."""
    sections, title, lines = [], '', []
    for line in content.replace('\r\n', '\n').split('\n'):
        heading = re.match(r'\s{0,3}#{1,4}\s+(.+)', line)
        if heading:
            sections.append((title, '\n'.join(lines)))
            title, lines = heading.group(1), []
        else:
            lines.append(line)
    sections.append((title, '\n'.join(lines)))

    parts = []
    for title, body in sections:
        chunk = ''
        for paragraph in [p.strip() for p in re.split(r'\n\s*\n', body) if p.strip()]:
            for start in range(0, len(paragraph), MAX_PART):
                piece = paragraph[start:start + MAX_PART]
                if chunk and len(chunk) + len(piece) > MAX_PART:
                    parts.append((title, chunk))
                    chunk = ''
                chunk = f'{chunk}\n\n{piece}'.strip()
        if chunk:
            parts.append((title, chunk))

    result = []
    for number, (title, text) in enumerate(parts, start=1):
        label = plain_text(title or text.split('\n')[0])[:60] or f'Part {number}'
        result.append({'title': label, 'text': text,
                       'hash': hashlib.sha256(text.encode()).hexdigest()})
    return result


def speakable(text):
    """Remove symbols a voice would spell out."""
    text = plain_text(text)
    text = re.sub(r'\\frac\{([^{}]*)\}\{([^{}]*)\}', r'\1 over \2', text)
    text = re.sub(r'\\(?:rightarrow|to)\b|->|→', ' gives ', text)
    text = re.sub(r'\\times\b', ' times ', text)
    text = re.sub(r'\\(?:text|ce|mathrm)\{([^{}]*)\}', r'\1', text)
    text = re.sub(r'\\[()\[\]]|\$|\\[a-zA-Z]+|[{}_^|•]', ' ', text)
    return re.sub(r'[ \t]+', ' ', text).strip()
