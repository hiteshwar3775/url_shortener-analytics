// ---------- Mobile nav toggle ----------
const navToggle = document.getElementById('navToggle');
const navLinks = document.getElementById('navLinks');
if (navToggle && navLinks) {
    navToggle.addEventListener('click', () => {
        const isOpen = navLinks.classList.toggle('open');
        navToggle.classList.toggle('open');
        navToggle.setAttribute('aria-expanded', isOpen);
    });
}

// ---------- Scissors snip animation (#2) ----------
// Triggers a snip (blades open then close) on page load and on hover.
const scissorsWrap = document.getElementById('scissorsWrap');
function snip(el) {
    if (!el) return;
    el.classList.remove('snipping');
    // Force reflow so the animation can restart if triggered again quickly
    void el.offsetWidth;
    el.classList.add('snipping');
}
window.addEventListener('DOMContentLoaded', () => {
    setTimeout(() => snip(scissorsWrap), 300);
});
if (scissorsWrap) {
    scissorsWrap.addEventListener('mouseenter', () => snip(scissorsWrap));
}

// ---------- Command palette (#5: Cmd/Ctrl+K) ----------
const paletteOverlay = document.getElementById('paletteOverlay');
const paletteInput = document.getElementById('paletteInput');
const paletteResults = document.getElementById('paletteResults');

const paletteItems = [
    { label: 'Shorten a link', hint: 'Home', url: '/' },
    { label: 'QR Code Generator', hint: 'Any link or text', url: '/qr-tool' },
    { label: 'Dashboard', hint: 'All your links', url: '/dashboard' },
    { label: 'About', hint: 'What Snap is', url: '/about' },
    { label: 'Help', hint: 'FAQ', url: '/help' },
];

let paletteSelectedIndex = 0;

function renderPaletteResults(filter = '') {
    const q = filter.trim().toLowerCase();
    const matches = paletteItems.filter(item =>
        item.label.toLowerCase().includes(q) || item.hint.toLowerCase().includes(q)
    );
    paletteSelectedIndex = 0;
    paletteResults.innerHTML = matches.map((item, i) => `
        <a href="${item.url}" class="palette-item${i === 0 ? ' active' : ''}" data-index="${i}">
            <span>${item.label}</span>
            <span class="palette-hint">${item.hint}</span>
        </a>
    `).join('') || '<div class="palette-empty">No matches</div>';
}

function openPalette() {
    if (!paletteOverlay) return;
    paletteOverlay.classList.add('open');
    paletteInput.value = '';
    renderPaletteResults();
    setTimeout(() => paletteInput.focus(), 10);
}

function closePalette() {
    if (!paletteOverlay) return;
    paletteOverlay.classList.remove('open');
}

if (paletteOverlay) {
    paletteOverlay.addEventListener('click', (e) => {
        if (e.target === paletteOverlay) closePalette();
    });

    paletteInput.addEventListener('input', () => renderPaletteResults(paletteInput.value));

    paletteInput.addEventListener('keydown', (e) => {
        const items = paletteResults.querySelectorAll('.palette-item');
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            paletteSelectedIndex = Math.min(paletteSelectedIndex + 1, items.length - 1);
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            paletteSelectedIndex = Math.max(paletteSelectedIndex - 1, 0);
        } else if (e.key === 'Enter') {
            e.preventDefault();
            const active = items[paletteSelectedIndex];
            if (active) window.location.href = active.getAttribute('href');
            return;
        } else if (e.key === 'Escape') {
            closePalette();
            return;
        } else {
            return;
        }
        items.forEach((el, i) => el.classList.toggle('active', i === paletteSelectedIndex));
        if (items[paletteSelectedIndex]) {
            items[paletteSelectedIndex].scrollIntoView({ block: 'nearest' });
        }
    });
}

// ---------- Global keyboard shortcuts ----------
document.addEventListener('keydown', (e) => {
    const tag = (document.activeElement && document.activeElement.tagName) || '';
    const isTyping = tag === 'INPUT' || tag === 'TEXTAREA';

    // Cmd/Ctrl+K: open command palette (works even while typing)
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openPalette();
        return;
    }

    // Escape closes the palette from anywhere
    if (e.key === 'Escape' && paletteOverlay && paletteOverlay.classList.contains('open')) {
        closePalette();
        return;
    }

    // "/" focuses the main URL input, but only if not already typing somewhere
    if (e.key === '/' && !isTyping) {
        const urlInput = document.querySelector('.url-input');
        if (urlInput) {
            e.preventDefault();
            urlInput.focus();
        }
    }
});
