// Small interactions shared by every page
function toast(message) {
    const box = document.createElement('div');
    box.className = 'app-toast';
    box.setAttribute('role', 'status');
    box.textContent = message;
    document.body.append(box);
    setTimeout(() => box.remove(), 2500);
}

document.addEventListener('click', event => {
    const button = event.target.closest('[data-copy]');
    if (!button) return;
    navigator.clipboard.writeText(button.dataset.copy)
        .then(() => toast('Copied ✓'))
        .catch(() => window.prompt('Copy this link:', button.dataset.copy));
});

// Show that a form is being sent, and stop double taps. The button is not disabled,
// so that its name and value are still submitted.
document.addEventListener('submit', event => {
    const button = event.submitter;
    if (event.defaultPrevented || !button) return;
    if (event.target.dataset.sending) { event.preventDefault(); return; }
    event.target.dataset.sending = '1';
    button.classList.add('is-busy');
    // Downloads do not leave the page, so always recover
    setTimeout(() => { delete event.target.dataset.sending; button.classList.remove('is-busy'); }, 8000);
});
window.addEventListener('pageshow', () => {
    document.querySelectorAll('form[data-sending]').forEach(form => delete form.dataset.sending);
    document.querySelectorAll('.is-busy').forEach(button => button.classList.remove('is-busy'));
});

// Success messages clear themselves; warnings and errors stay
setTimeout(() => document.querySelectorAll('.alert-success.alert-dismissible').forEach(el => el.remove()), 6000);

// How far through a quiz you are
document.querySelectorAll('form[data-quiz]').forEach(form => {
    const total = form.querySelectorAll('fieldset').length;
    const bar = document.createElement('div');
    bar.className = 'quiz-progress';
    bar.innerHTML = '<span role="status"></span><div class="progress"><div class="progress-bar"></div></div>';
    form.prepend(bar);
    const update = () => {
        const done = form.querySelectorAll('input[type=radio]:checked').length;
        bar.querySelector('span').textContent = `${done} of ${total} answered`;
        bar.querySelector('.progress-bar').style.width = `${total ? done / total * 100 : 0}%`;
    };
    form.addEventListener('change', update);
    update();
});

// ---------- AI tutor
const tutorForm = document.getElementById('tutor-form');
if (tutorForm) {
    const log = document.getElementById('tutor-log');
    const input = document.getElementById('tutor-input');
    let history = [];
    try { history = JSON.parse(sessionStorage.getItem('tutor') || '[]'); } catch { history = []; }

    const bubble = (text, me) => {
        const box = document.createElement('div');
        box.className = `bubble ${me ? 'bubble-me' : 'bubble-ai'}`;
        if (me) box.textContent = text; else formatMarkdown(box, text);
        log.append(box);
        log.scrollTop = log.scrollHeight;
        return box;
    };
    history.forEach(turn => bubble(turn.text, turn.me));

    tutorForm.addEventListener('submit', async event => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message) return;
        input.value = '';
        bubble(message, true);
        const waiting = bubble('Thinking…', false);
        let reply;
        try {
            const response = await fetch('/tutor/ask', {
                method: 'POST',
                headers: {'Content-Type': 'application/json',
                          'X-CSRFToken': document.querySelector('meta[name="csrf-token"]').content},
                body: JSON.stringify({message, history, page: location.pathname}),
            });
            const data = await response.json();
            reply = data.reply || data.error || data.result;
            if (response.ok) {
                history = [...history, {me: true, text: message}, {me: false, text: reply}].slice(-6);
                try { sessionStorage.setItem('tutor', JSON.stringify(history)); } catch { /* private mode */ }
            }
        } catch {
            reply = 'I could not connect. Check your internet and try again.';
        }
        formatMarkdown(waiting, reply);
        log.scrollTop = log.scrollHeight;
    });
}

// ---------- Explain a past-question page
document.querySelectorAll('[data-explain]').forEach(form => {
    form.addEventListener('submit', async event => {
        event.preventDefault();
        const box = form.nextElementSibling;
        const button = form.querySelector('button');
        button.disabled = true;
        box.classList.remove('d-none');
        box.textContent = 'Reading the page…';
        try {
            const response = await fetch(form.dataset.explain, {
                method: 'POST',
                headers: {'Content-Type': 'application/json',
                          'X-CSRFToken': document.querySelector('meta[name="csrf-token"]').content},
                body: JSON.stringify({question: form.querySelector('input').value}),
            });
            const data = await response.json();
            formatMarkdown(box, data.reply || data.error || data.result);
        } catch {
            box.textContent = 'Could not connect. Please try again.';
        }
        button.disabled = false;
    });
});

// ---------- Install on phone
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
let installPrompt;
window.addEventListener('beforeinstallprompt', event => {
    event.preventDefault();
    installPrompt = event;
    document.querySelectorAll('[data-install]').forEach(b => b.classList.remove('d-none'));
});
document.querySelectorAll('[data-install]').forEach(button => button.addEventListener('click', () => {
    installPrompt?.prompt();
}));
