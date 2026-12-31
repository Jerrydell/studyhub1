// Shows AI and note text as formatted Markdown with mathematics (KaTeX, including \ce{} chemistry).
// marked does the formatting; DOMPurify removes anything unsafe before it reaches the page.
// Delimited maths: $$..$$, \[..\], \(..\) and $..$ (not prices such as $5 and $10)
const DELIMITED = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$(?![\s$])((?:\\.|[^$\\\n])+?)(?<![\s\\])\$(?!\d)/g;
// Bare LaTeX left without delimiters, as in older notes
const GROUP = String.raw`\{(?:[^{}]|\{[^{}]*\})*\}`;
const ATOM = String.raw`\\(?:(?:d?frac|sqrt|text|mathrm|mathbf|ce)(?![a-zA-Z])(?:\[[^\]]*\])?(?:${GROUP}){1,2}|(?:rightarrow|leftarrow|leftrightarrow|Rightarrow|times|div|pm|leq|geq|neq|approx|cdot|circ|infty|alpha|beta|gamma|delta|Delta|theta|lambda|mu|pi|sigma|Sigma|omega|Omega|sum|int)(?![a-zA-Z]))`;
const SCRIPT = String.raw`[_^](?:${GROUP}|[A-Za-z0-9+\-])`;
const BARE = new RegExp(`(?:${ATOM})(?:${SCRIPT}|[ \\t]*[-+=()0-9.,]|[ \\t]*(?:${ATOM}))*`, 'g');

// Swap each expression for a marker so Markdown cannot damage it
function takeMaths(source) {
    const found = [];
    const keep = (tex, display) => `@@MATH${found.push({tex, display}) - 1}@@`;
    const parts = source.split(/(```[\s\S]*?```|`[^`\n]*`)/);
    for (let i = 0; i < parts.length; i += 2) {
        parts[i] = parts[i]
            .replace(DELIMITED, (all, dollars, bracket, paren, single) =>
                keep(dollars ?? bracket ?? paren ?? single, dollars !== undefined || bracket !== undefined))
            .replace(BARE, match => keep(match.trim(), false) + match.slice(match.trimEnd().length));
    }
    return {text: parts.join(''), found};
}

// Markers are only ever replaced inside text, never inside attributes
function putMaths(root, found) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(node => {
        const pieces = node.textContent.split(/@@MATH(\d+)@@/);
        if (pieces.length === 1) return;
        node.replaceWith(...pieces.map((piece, i) => {
            if (i % 2 === 0) return document.createTextNode(piece);
            const item = found[Number(piece)];
            const span = document.createElement('span');
            if (!item) return document.createTextNode('');
            if (window.katex) {
                // A malformed expression is shown in red rather than breaking the page
                katex.render(item.tex, span, {displayMode: item.display, throwOnError: false, trust: false});
                if (item.display) span.className = 'math-block';
            } else {
                span.textContent = item.tex;
            }
            return span;
        }));
    });
}

// Mathematics only, for short plain text such as quiz answers
function formatMath(element) {
    const maths = takeMaths(element.textContent);
    if (!maths.found.length) return;
    element.textContent = maths.text;
    putMaths(element, maths.found);
}

function renderMarkdown(text) {
    const maths = takeMaths(String(text ?? ''));
    const source = maths.text;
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
    putMaths(page.content, maths.found);
    return page.innerHTML;
}

function formatMarkdown(element, text) {
    element.classList.add('md');
    element.innerHTML = renderMarkdown(text ?? element.textContent);
}

document.querySelectorAll('[data-markdown]').forEach(element => formatMarkdown(element));
document.querySelectorAll('[data-math]').forEach(formatMath);
