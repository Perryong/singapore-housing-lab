// "Ask BTOlab": the chat panel (#26). Answers stream from /api/chat (api/chat.py); nothing is kept after the page closes.
import { esc } from './format.js';

const STARTERS = ['Which 4-room stacks get the least afternoon sun?', 'When can I sell a flat here?',
  'How long is the commute to Raffles Place?', 'What is the income ceiling?'];

const link = (url, text) => `<a href="${url}" target="_blank" rel="noopener">${text}</a>`;
// one line of the model's markdown -> safe HTML: escaped first, then only **bold** and https links
const inline = s => esc(s)
  .replace(/\[([^\]]+)\]\((https:\/\/[^\s)]+)\)|https:\/\/[^\s<>)]*[^\s<>).,;:]/g, (m, text, url) => url ? link(url, text) : link(m, m.replace(/^https:\/\/(www\.)?/, '')))
  .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
const BULLET = /^\s*(?:[-*•]|\d+\.)\s+/;

// "Kim Keat Crest on BTOlab, data updated 2026-12-25, https://…" -> the name links to the address
function source(s) {
  const url = s.match(/https:\/\/[^\s)]+/)?.[0], [name, ...rest] = s.replace(url ?? '', '').replace(/[\s,(]*\)?\s*$/, '').split(', ');
  return `<li>${[url ? link(esc(url), esc(name)) : esc(name), ...rest.map(esc)].join(', ')}</li>`;
}

export function answerHtml(text) {
  const at = text.match(/^[ \t>*#_]*sources[ \t*_]*(?::[*_]*|$)/im);
  let html = '', list = false;
  for (const line of (at ? text.slice(0, at.index) : text).split('\n')) {
    const item = BULLET.test(line);
    if (item !== list) { html += item ? '<ul>' : '</ul>'; list = item; }
    if (line.trim()) html += item ? `<li>${inline(line.replace(BULLET, ''))}</li>` : `<p>${inline(line.replace(/^#+\s*/, ''))}</p>`;
  }
  if (list) html += '</ul>';
  const from = at ? text.slice(at.index + at[0].length).split(/\n|;\s/).map(s => s.replace(BULLET, '').trim()).filter(Boolean) : [];
  return html + (from.length ? `<div class="src"><b>Sources</b><ol>${from.map(source).join('')}</ol></div>` : '');
}

export function mountChat(button, slug, name) {
  const box = document.createElement('dialog');
  box.className = 'chat'; box.id = 'chat'; box.setAttribute('aria-labelledby', 'chatTitle');
  box.innerHTML = `<header><h2 id="chatTitle">Ask BTOlab<span>About ${esc(name)}</span></h2><button class="x" aria-label="Close">×</button></header>
    <div class="log" role="log" tabindex="0" aria-label="Conversation"><div class="bot"><p>Ask about HDB rules, this project, or how to use BTOlab. Answers come from saved HDB documents and BTOlab's own data, with sources.</p></div>
    <div class="try">${STARTERS.map(q => `<button type="button">${q}</button>`).join('')}</div></div>
    <form><input placeholder="Ask a question" aria-label="Your question" maxlength="500" autocomplete="off" enterkeyhint="send"><button>Send</button></form>
    <p class="fine">AI answers can be wrong. Not HDB. Don't enter personal details.</p>`;
  document.body.append(box);
  const $ = s => box.querySelector(s), log = $('.log'), input = $('input'), send = $('form button');
  const turns = []; let busy = false;

  button.addEventListener('click', () => {
    if (box.open) return box.close();
    matchMedia('(max-width:820px)').matches ? box.showModal() : box.show();   // full screen on a phone, beside the panel otherwise
    button.setAttribute('aria-expanded', 'true');
    if (!turns.length && matchMedia('(hover:none)').matches) $('.x').focus(); else input.focus();   // keep the keyboard off the example questions
  });
  box.addEventListener('close', () => { button.setAttribute('aria-expanded', 'false'); button.focus(); });
  box.addEventListener('keydown', e => { if (e.key === 'Escape') box.close(); });
  $('.x').addEventListener('click', () => box.close());
  $('.try').addEventListener('click', e => { if (e.target.matches('button')) ask(e.target.textContent); });
  $('form').addEventListener('submit', e => { e.preventDefault(); const q = input.value.trim(); if (q && !busy) { input.value = ''; ask(q); } });

  function bubble(cls, html) {
    const el = document.createElement('div'); el.className = cls; el.innerHTML = html; log.append(el); return el;
  }

  async function ask(q) {
    if ($('.try')?.contains(document.activeElement)) log.focus();              // its button is about to go: keep focus in the chat
    $('.try')?.remove();
    const mine = bubble('me', esc(q)), el = bubble('bot', '<p class="wait">Looking it up…</p>');
    log.scrollTop = log.scrollHeight;
    turns.push({ role: 'user', text: q });
    busy = true; send.setAttribute('aria-disabled', 'true'); log.setAttribute('aria-busy', 'true');              // read out once finished, not word by word
    let text = '', error = '', done = false;
    const draw = () => {
      const low = log.scrollHeight - log.scrollTop - log.clientHeight < 40;   // follow the answer unless they scrolled up
      el.innerHTML = answerHtml(text) || '<p class="wait">Looking it up…</p>';
      if (low) log.scrollTop = Math.min(log.scrollHeight, mine.offsetTop - log.offsetTop - 16);   // but keep the question in view
    };
    try {
      const res = await fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project: slug, messages: turns.slice(-6) }), signal: AbortSignal.timeout(95000) });
      if (!res.ok) error = (await res.json().catch(() => ({}))).error || "The chat isn't available right now. Try again later.";
      else {
        const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
        for (let buf = '', r; !(r = await reader.read()).done;) {
          const events = (buf += r.value).split('\n\n'); buf = events.pop();
          for (const line of events) {
            const e = JSON.parse(line.replace(/^data: /, ''));
            if (e.look) text = '';                                            // what it said before looking something up isn't the answer
            if (e.text) text += e.text;
            if (e.error) error = e.error;
            if (e.done) done = true;
          }
          draw();
        }
      }
    } catch { error = "Couldn't reach the chat. Check your connection and try again."; }
    if (!done || !text.trim()) {                                              // never leave half an answer looking complete
      error ||= "Sorry, I couldn't finish that answer. Try again, or ask it another way.";
      el.innerHTML = `<p class="err">${esc(error)}</p>`;
      turns.pop(); if (!input.value) input.value = q;                         // ready to send again
    } else turns.push({ role: 'assistant', text: text.slice(0, 4000) });
    busy = false; send.removeAttribute('aria-disabled'); log.removeAttribute('aria-busy');
  }
}
