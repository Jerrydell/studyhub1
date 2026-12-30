"""Ai routes."""
import re
from datetime import datetime
from flask import (
    render_template,
    redirect,
    url_for,
    flash,
    request,
    abort,
    jsonify
)
from flask_login import login_required, current_user
from app.ai_service import (
    AIError,
    parse_json,
    call_ai,
    summarize_note,
    generate_quiz,
    explain_topic,
    improve_note,
    chat_with_note,
    generate_study_plan
)
from app.access import can_study
from app.extensions import db
from app.models import Subject, Note
from app.security import clean_color, json_body, rate_limit
from app.routes import main_bp


@main_bp.route('/note/<int:note_id>/ai/summarize', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_summarize(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    result = summarize_note(note.title, note.content)
    return jsonify({'result': result})


@main_bp.route('/note/<int:note_id>/ai/quiz', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_quiz(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    result = generate_quiz(note.title, note.content)
    return jsonify({'result': result})


@main_bp.route('/note/<int:note_id>/ai/explain', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_explain(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    result = explain_topic(note.title, note.content)
    return jsonify({'result': result})


@main_bp.route('/note/<int:note_id>/ai/improve', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_improve(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    result = improve_note(note.title, note.content)
    return jsonify({'result': result})


@main_bp.route('/note/<int:note_id>/ai/chat', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_chat(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    question = str(json_body().get('question', '')).strip()[:1000]
    if not question:
        return jsonify({'result': 'Please ask a question.'})
    result = chat_with_note(note.title, note.content, question)
    return jsonify({'result': result})


@main_bp.route('/ai/study-plan', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_study_plan():
    subjects = current_user.subjects.all()
    subjects_data = [
        {'name': s.name, 'note_count': s.note_count}
        for s in subjects
    ]
    if not subjects_data:
        return jsonify({'result': 'You have no subjects yet. Add some subjects and notes first!'})
    result = generate_study_plan(subjects_data)
    return jsonify({'result': result})


@main_bp.route('/note/<int:note_id>/flashcards')
@login_required
def flashcards(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    return render_template('flashcards.html', title='Flashcards', note=note)


@main_bp.route('/note/<int:note_id>/flashcards/generate', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def generate_flashcards(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    prompt = f"""Generate 8 flashcards from this study note. Return ONLY a JSON array like this:
[
  {{"front": "Question or term", "back": "Answer or definition"}},
  ...
]
No extra text, just the JSON array.

Note Title: {note.title}
Note Content: {note.content}"""
    cards = parse_json(call_ai(prompt, max_tokens=1500), '[', ']')
    cards = [
        {'front': str(c['front']), 'back': str(c['back'])}
        for c in cards if isinstance(c, dict) and 'front' in c and 'back' in c
    ] if isinstance(cards, list) else []
    if cards:
        return jsonify({'cards': cards})
    return jsonify({'cards': [], 'error': 'Could not generate flashcards. Try again.'})


@main_bp.route('/exams/ai-suggest', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_suggest_exams():
    # Get all user's subjects and notes
    subjects = current_user.subjects.all()
    if not subjects:
        return jsonify({'error': 'No subjects found. Add some subjects and notes first!'})

    subjects_info = []
    for subject in subjects:
        notes = subject.notes.all()
        note_titles = [n.title for n in notes]
        subjects_info.append({
            'subject': subject.name,
            'notes': note_titles,
            'note_count': len(note_titles)
        })

    today = datetime.utcnow().strftime('%Y-%m-%d')
    summary = "\n".join([
        f"- {s['subject']}: {s['note_count']} notes ({', '.join(s['notes'][:3])}{'...' if len(s['notes']) > 3 else ''})"
        for s in subjects_info
    ])

    prompt = f"""You are a study planner. Based on the student's subjects and notes below, suggest realistic exam dates starting from today ({today}).

Subjects and Notes:
{summary}

Return ONLY a JSON array like this (no extra text):
[
  {{
    "subject_name": "Mathematics",
    "exam_date": "2026-03-15T09:00",
    "notes": "Focus on linear equations and measurements"
  }}
]

Generate one exam per subject, spread them out at least 1 week apart, starting 2-4 weeks from today:"""

    suggestions = parse_json(call_ai(prompt, max_tokens=1000), '[', ']')
    suggestions = [
        {key: str(item.get(key, '')) for key in ('subject_name', 'exam_date', 'notes')}
        for item in suggestions if isinstance(item, dict)
    ] if isinstance(suggestions, list) else []
    if suggestions:
        return jsonify({'suggestions': suggestions})
    return jsonify({'error': 'Could not generate suggestions. Please try again.'})


@main_bp.route('/notes/generate', methods=['GET', 'POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_generate_note():
    subjects = current_user.subjects.all()

    if request.method == 'POST':
        topic = request.form.get('topic', '').strip()
        subject_id = request.form.get('subject_id')
        level = request.form.get('level', 'intermediate')
        if level not in ('beginner', 'intermediate', 'advanced'):
            level = 'intermediate'
        if not 2 <= len(topic) <= 200:
            flash('Topic must be between 2 and 200 characters.', 'danger')
            return redirect(url_for('main.ai_generate_note'))

        prompt = f"""You are an expert teacher. Write a comprehensive and well-structured study note about:

Topic: {topic}
Level: {level}

Structure the note with:
1. A clear introduction
2. Key concepts with explanations
3. Important definitions
4. Examples where relevant
5. Key points to remember

Write it as a proper study note a student can learn from:"""

        try:
            generated_content = call_ai(prompt, max_tokens=2000)
        except AIError as error:
            flash(str(error), 'danger')
            return render_template('ai_note_generator.html', title='AI Note Generator',
                                   subjects=subjects, generated_content=None,
                                   topic=topic, subject_id=subject_id)

        # Clean markdown symbols from generated content
        generated_content = re.sub(r'\*\*(.+?)\*\*', r'\1', generated_content)  # Remove **bold**
        generated_content = re.sub(r'\*(.+?)\*', r'\1', generated_content)       # Remove *italic*
        generated_content = re.sub(r'^#{1,6}\s+', '', generated_content, flags=re.MULTILINE)  # Remove headers
        generated_content = re.sub(r'^\s*[-*]\s+', '• ', generated_content, flags=re.MULTILINE)  # Clean bullets

        return render_template('ai_note_generator.html',
                               title='AI Note Generator',
                               subjects=subjects,
                               generated_content=generated_content,
                               topic=topic,
                               subject_id=subject_id)

    return render_template('ai_note_generator.html',
                           title='AI Note Generator',
                           subjects=subjects,
                           generated_content=None)


@main_bp.route('/notes/generate/save', methods=['POST'])
@login_required
def save_generated_note():
    title = request.form.get('title', '').strip()
    content = request.form.get('content', '').strip()
    subject_id = request.form.get('subject_id', type=int)

    if not 2 <= len(title) <= 200 or not content or not subject_id:
        flash('Choose a subject and give the note a title (2-200 characters) and content.', 'danger')
        return redirect(url_for('main.ai_generate_note'))

    subject = db.get_or_404(Subject, subject_id)
    if subject.user_id != current_user.id:
        abort(403)

    note = Note(title=title, content=content, subject_id=subject.id)
    db.session.add(note)
    db.session.commit()
    flash('AI generated note saved successfully!', 'success')
    return redirect(url_for('main.view_note', note_id=note.id))


@main_bp.route('/note/<int:note_id>/mindmap')
@login_required
def mindmap(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    return render_template('mindmap.html', title='Mind Map', note=note)


@main_bp.route('/note/<int:note_id>/mindmap/generate', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def generate_mindmap(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)

    prompt = f"""Analyze this study note and create a mind map structure. Return ONLY a JSON object like this (no extra text):
{{
  "center": "Main Topic",
  "branches": [
    {{
      "name": "Branch 1",
      "color": "#FF6B6B",
      "children": ["subtopic 1", "subtopic 2", "subtopic 3"]
    }},
    {{
      "name": "Branch 2", 
      "color": "#4ECDC4",
      "children": ["subtopic 1", "subtopic 2"]
    }}
  ]
}}

Use 4-6 branches. Colors should be bright hex colors.

Note Title: {note.title}
Note Content: {note.content}"""

    data = parse_json(call_ai(prompt, max_tokens=1500), '{', '}')
    branches = data.get('branches') if isinstance(data, dict) else None
    if isinstance(branches, list):
        cleaned = [{
            'name': str(b.get('name', '')),
            'color': clean_color(b.get('color'), '#667eea'),
            'children': [str(c) for c in b['children']] if isinstance(b.get('children'), list) else []
        } for b in branches[:8] if isinstance(b, dict)]
        if cleaned:
            return jsonify({'mindmap': {'center': str(data.get('center', note.title)),
                                        'branches': cleaned}})
    return jsonify({'error': 'Could not generate mind map. Please try again.'})


@main_bp.route('/ai/chat-followup', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def ai_chat_followup():
    """Follow-up questions about a generated note."""
    data = json_body()
    message = str(data.get('message', '')).strip()[:1000]
    topic = str(data.get('topic', ''))[:200]
    note_content = str(data.get('note_content', ''))[:1500]
    if not message:
        return jsonify({'reply': 'Please enter a question.'})

    prompt = f"""You are ABA-TECH AI, a smart study assistant built by Abaye Jeremiah for StudyHub.
You are helping a student understand the topic: {topic}.
Here is a summary of the study note already generated:
{note_content}

Answer the student's follow-up questions clearly and helpfully.
Keep answers concise but detailed. Use bullet points when listing things.
Never ask questions back - just provide the best answer you can.
Always stay on topic about {topic}.

Student question: {message}"""
    return jsonify({'reply': call_ai(prompt)})
