"""Listen to a note, part by part."""

from flask import abort, jsonify, render_template
from flask_login import current_user, login_required

from app.access import can_study
from app.ai_service import call_ai
from app.extensions import db
from app.models import Note, PodcastScript
from app.podcast import speakable, split_parts
from app.routes import main_bp
from app.security import json_body, rate_limit


def _note_and_parts(note_id):
    note = db.get_or_404(Note, note_id)
    if not can_study(note, current_user):
        abort(403)
    return note, split_parts(note.content)


@main_bp.route('/note/<int:note_id>/podcast')
@login_required
def podcast(note_id):
    note, parts = _note_and_parts(note_id)
    for part in parts:
        part['spoken'] = speakable(part['text'])
    return render_template('notes/podcast.html', note=note, parts=parts)


@main_bp.route('/note/<int:note_id>/podcast/script', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user')
def podcast_script(note_id):
    note, parts = _note_and_parts(note_id)
    number = json_body().get('part')
    if not isinstance(number, int) or not 0 <= number < len(parts):
        abort(400)
    part = parts[number]
    saved = PodcastScript.query.filter_by(note_id=note.id, part_hash=part['hash']).first()
    if saved is None:
        reply = call_ai(
            'Explain this part of a study note as a friendly podcast host talking to one student. '
            'Use only plain spoken sentences: no headings, lists, symbols or LaTeX. Say formulas in '
            f'words. About 200 words.\n\nNote: {note.title}\n{part["text"]}', max_tokens=1500)
        saved = PodcastScript(note_id=note.id, part_hash=part['hash'], body=speakable(reply))
        db.session.add(saved)
        db.session.commit()
    return jsonify({'script': saved.body})
