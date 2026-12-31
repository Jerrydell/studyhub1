"""Turn Markdown into readable plain text, for previews, cards and PDF export."""

import re


def plain_text(text):
    text = re.sub(r'<br\s*/?>', ' ', text or '', flags=re.IGNORECASE)
    text = re.sub(r'^[ \t]*\|?[ \t]*:?-{3,}[-| :\t]*$\n?', '', text, flags=re.MULTILINE)  # table rules
    text = re.sub(r'^[ \t]*\|(.*)\|[ \t]*$',
                  lambda m: ' - '.join(c.strip() for c in m.group(1).split('|') if c.strip()),
                  text, flags=re.MULTILINE)
    text = re.sub(r'^[ \t]{0,3}(#{1,6}|>)[ \t]*', '', text, flags=re.MULTILINE)
    text = re.sub(r'^([ \t]*)[*+-][ \t]+', r'\1• ', text, flags=re.MULTILINE)
    text = re.sub(r'\*\*(.+?)\*\*|__(.+?)__', lambda m: m.group(1) or m.group(2), text)
    text = re.sub(r'(?<![\w*])\*(?![\s*])(.+?)(?<![\s*])\*(?![\w*])', r'\1', text)
    return text.replace('`', '')
