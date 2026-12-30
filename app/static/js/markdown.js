// Minimal Markdown renderer. All input is HTML-escaped first, so the only
// tags in the output are the ones added here.
function renderMarkdown(text) {
    const entities = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
    return String(text ?? '')
        .replace(/[&<>"']/g, c => entities[c])
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/^[*-] (.+)/gm, '<li>$1</li>')
        .replace(/^\d+\. (.+)/gm, '<li>$1</li>')
        .replace(/\*(.+?)\*/g, '<em>$1</em>')
        .replace(/(<li>.*<\/li>\n?)+/g, '<ul>$&</ul>')
        .replace(/^### (.+)/gm, '<h6 class="mt-3 mb-1">$1</h6>')
        .replace(/^## (.+)/gm, '<h5 class="mt-3 mb-1">$1</h5>')
        .replace(/^# (.+)/gm, '<h4 class="mt-3 mb-1">$1</h4>')
        .replace(/\n/g, '<br>');
}

if (typeof module !== 'undefined') module.exports = renderMarkdown;
