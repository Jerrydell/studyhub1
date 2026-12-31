"""A friendly emoji for a subject, chosen from its name."""

EMOJIS = (
    (('bio', 'anatom', 'health'), '🧬'), (('math', 'algebra', 'calcul', 'statist'), '📐'),
    (('chem',), '⚗️'), (('phys',), '🔭'), (('hist',), '📜'), (('geo',), '🌍'),
    (('english', 'literat', 'french', 'language'), '🗣️'), (('comput', 'program', 'ict', 'code'), '💻'),
    (('econ', 'business', 'account'), '📊'), (('art', 'design'), '🎨'), (('music',), '🎵'),
)


def subject_emoji(name):
    words = (name or '').lower().split()
    for stems, emoji in EMOJIS:
        if any(word.startswith(stem) for word in words for stem in stems):
            return emoji
    return '📘'
