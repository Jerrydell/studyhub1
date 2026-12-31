// Shows AI and note text as formatted Markdown (headings, lists, tables).
// marked does the formatting; DOMPurify removes anything unsafe before it reaches the page.
function renderMarkdown(text) {
    const source = String(text ?? '');
    if (!window.marked || !window.DOMPurify) {
        // Libraries did not load: show the plain text safely
        const box = document.createElement('div');
        box.textContent = source;
        return box.innerHTML.replace(/\n/g, '<br>');
    }
    const html = DOMPurify.sanitize(marked.parse(source, {gfm: true, breaks: true}), {
        ALLOWED_TAGS: ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'br', 'hr', 'strong', 'em', 'del',
                       'ul', 'ol', 'li', 'blockquote', 'pre', 'code', 'a',
                       'table', 'thead', 'tbody', 'tr', 'th', 'td'],
        ALLOWED_ATTR: ['href', 'start', 'align'],
    });
    // Label every cell with its column name, so phones can stack rows instead of scrolling sideways
    const page = document.createElement('template');
    page.innerHTML = html;
    page.content.querySelectorAll('table').forEach(table => {
        const headings = [...table.querySelectorAll('thead th')].map(th => th.textContent.trim());
        table.querySelectorAll('tbody tr').forEach(row => {
            [...row.children].forEach((cell, i) => cell.setAttribute('data-label', headings[i] ?? ''));
        });
        const box = document.createElement('div');
        box.className = 'md-table';
        table.replaceWith(box);
        box.append(table);
    });
    return page.innerHTML;
}

function formatMarkdown(element, text) {
    element.classList.add('md');
    element.innerHTML = renderMarkdown(text ?? element.textContent);
}

document.querySelectorAll('[data-markdown]').forEach(element => formatMarkdown(element));
