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
