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

// ---------- Loading panel for anything that waits on the AI
const WAITING = ['Getting ready…', 'Reading your material…', 'Thinking it through…',
                 'Writing it out…', 'Checking the details…', 'Almost there…',
                 'Still working, free AI can be slow…'];

function rotate(show) {
    let step = 0;
    show(WAITING[0]);
    const timer = setInterval(() => { step = Math.min(step + 1, WAITING.length - 1); show(WAITING[step]); }, 4000);
    return () => clearInterval(timer);
}

let loadingPanel = null;
function hideLoading() {
    loadingPanel?.stop();
    loadingPanel?.box.remove();
    loadingPanel = null;
}
function showLoading(cancel) {
    hideLoading();
    const box = document.createElement('div');
    box.className = 'loading-panel';
    box.innerHTML = '<div class="loading-card" role="status"><div class="loading-dots" aria-hidden="true">'
        + '<i></i><i></i><i></i></div><p></p><button type="button" class="btn btn-sm btn-outline-secondary">Cancel</button></div>';
    box.querySelector('button').addEventListener('click', () => { hideLoading(); cancel(); });
    document.body.append(box);
    loadingPanel = {box, stop: rotate(text => { box.querySelector('p').textContent = text; })};
}

// Background AI requests made by the pages
const AI_REQUEST = /(\/ai\/(?!chat-followup)|\/generate$|\/ai-suggest$|\/explain$|\/podcast\/script$)/;
const plainFetch = window.fetch.bind(window);
window.fetch = (url, options = {}) => {
    const path = String(url).split('?')[0];
    if (options.method !== 'POST' || !AI_REQUEST.test(path)) return plainFetch(url, options);
    const controller = new AbortController();
    showLoading(() => controller.abort());
    return plainFetch(url, {...options, signal: controller.signal}).finally(hideLoading);
};

// Full-page AI actions: forms and links
const AI_PAGE = /(\/notes\/generate|\/lessons|\/draft|\/today|\/mock)$/;
const cancelPage = () => {
    window.stop();
    document.querySelectorAll('form[data-sending]').forEach(form => delete form.dataset.sending);
    document.querySelectorAll('.is-busy').forEach(button => button.classList.remove('is-busy'));
};
document.addEventListener('submit', event => {
    const form = event.target;
    // Answering a test is instant; only making one uses the AI
    if (event.defaultPrevented || form.hasAttribute('data-quiz') || !form.method || form.method !== 'post') return;
    if (AI_PAGE.test(new URL(form.action, location.href).pathname)) showLoading(cancelPage);
});
document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || event.ctrlKey || event.metaKey || link.target === '_blank') return;
    if (/\/(today|mock)$/.test(new URL(link.href, location.href).pathname)) showLoading(cancelPage);
});
window.addEventListener('pageshow', hideLoading);

// Show that a form is being sent, and stop double taps. The button is not disabled,
// so that its name and value are still submitted.
document.addEventListener('submit', event => {
    const button = event.submitter;
    if (event.defaultPrevented || !button) return;
    if (event.target.dataset.sending) { event.preventDefault(); return; }
    event.target.dataset.sending = '1';
    button.classList.add('is-busy');
    // Downloads do not leave the page, so always recover
    setTimeout(() => { delete event.target.dataset.sending; button.classList.remove('is-busy'); }, 60000);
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
    const recent = document.getElementById('tutor-recent');
    const greeting = log.innerHTML;
    // Only the open chat's number is remembered here; the words stay on the server
    const slot = `tutor-chat-${tutorForm.dataset.user}`;
    let chatId = Number(sessionStorage.getItem(slot)) || null;
    const csrf = () => document.querySelector('meta[name="csrf-token"]').content;
    const remember = id => {
        chatId = id;
        if (id) sessionStorage.setItem(slot, id); else sessionStorage.removeItem(slot);
    };

    const bubble = (text, me) => {
        const box = document.createElement('div');
        box.className = `bubble ${me ? 'bubble-me' : 'bubble-ai'}`;
        if (me) box.textContent = text; else formatMarkdown(box, text);
        log.append(box);
        log.scrollTop = log.scrollHeight;
        return box;
    };
    const newChat = () => {
        remember(null);
        log.innerHTML = greeting;
        recent.classList.add('d-none');
    };
    const openChat = async id => {
        const response = await fetch(`/tutor/chats/${id}`);
        if (!response.ok) return newChat();
        remember(id);
        log.innerHTML = '';
        recent.classList.add('d-none');
        (await response.json()).messages.forEach(turn => bubble(turn.text, turn.me));
    };
    const showRecent = async () => {
        if (!recent.classList.toggle('d-none')) {
            const {chats} = await (await fetch('/tutor/chats')).json();
            recent.replaceChildren(...chats.map(chat => {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'list-group-item list-group-item-action text-truncate';
                button.textContent = chat.title;
                button.addEventListener('click', () => openChat(chat.id));
                return button;
            }));
            if (!chats.length) recent.textContent = 'No saved chats yet.';
        }
    };

    document.getElementById('tutor-new').addEventListener('click', newChat);
    document.getElementById('tutor-history').addEventListener('click', showRecent);
    document.getElementById('tutor-clear').addEventListener('click', async () => {
        if (chatId) {
            if (!window.confirm('Delete this chat?')) return;
            await fetch(`/tutor/chats/${chatId}/delete`, {method: 'POST', headers: {'X-CSRFToken': csrf()}});
        }
        newChat();
    });
    if (chatId) openChat(chatId);

    tutorForm.addEventListener('submit', async event => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message) return;
        input.value = '';
        recent.classList.add('d-none');
        bubble(message, true);
        const waiting = bubble('Thinking…', false);
        const stop = rotate(text => { waiting.textContent = text; });
        let reply;
        try {
            const response = await fetch('/tutor/ask', {
                method: 'POST',
                headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf()},
                body: JSON.stringify({message, chat_id: chatId, page: location.pathname}),
            });
            const data = await response.json();
            reply = data.reply || data.error || data.result;
            if (data.chat_id) remember(data.chat_id);
        } catch {
            reply = 'I could not connect. Check your internet and try again.';
        }
        stop();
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
