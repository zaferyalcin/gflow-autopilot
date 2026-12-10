// flow-autopilot page helpers. Injected by flow_autopilot.py into a Google Flow project page.
// Everything lives under window.FA. All functions are DOM-only: no screenshots needed.
// Real key presses (Enter to submit) and file uploads are done from Python (trusted input).
(() => {
  const FA = (window.FA = window.FA || {});
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const setVal = (inp, v) => {
    const proto = inp.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(inp, v);
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    inp.dispatchEvent(new Event('change', { bubbles: true }));
  };
  const esc = (el) =>
    (el || document.activeElement || document.body).dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true })
    );
  FA.sleep = sleep;

  // ---------- composer ----------
  FA.editor = () => document.querySelector('.ProseMirror') || document.querySelector('[contenteditable="true"]');
  FA.composer = () => {
    let box = FA.editor();
    if (!box) return null;
    for (let i = 0; i < 6 && box.parentElement; i++) box = box.parentElement;
    return box;
  };
  FA.btn = (label) => {
    const box = FA.composer() || document;
    const want = label.toLowerCase();
    return [...box.querySelectorAll('button')].find((b) => {
      const t = b.textContent.trim().toLowerCase();
      const a = (b.getAttribute('aria-label') || '').toLowerCase();
      return t === want || a === want;
    });
  };
  FA.composerText = () => (FA.composer() ? FA.composer().innerText.replace(/\s+/g, ' ').slice(0, 600) : 'NO COMPOSER');
  FA.clear = async () => {
    const c = FA.btn('Clear prompt');
    if (c) { c.click(); await sleep(400); }
    const ed = FA.editor();
    if (ed && ed.textContent.trim()) { ed.focus(); document.execCommand('selectAll'); document.execCommand('delete'); }
    return 'cleared';
  };
  FA.type = (t) => {
    const ed = FA.editor();
    if (!ed) return -1;
    ed.focus();
    const sel = getSelection();
    sel.selectAllChildren(ed);
    sel.collapseToEnd();
    document.execCommand('insertText', false, t);
    return ed.textContent.length;
  };
  FA.focusEditor = () => { const ed = FA.editor(); if (ed) ed.focus(); return !!ed; };

  // ---------- asset picker (ingredients / start frame) ----------
  FA.pickerInput = () => document.querySelector('input[placeholder="Search assets"]') || document.querySelector('input[placeholder*="Search" i]');
  FA.openPicker = async (which) => {
    if (which === 'start') await FA.clearStart();
    const b = which === 'start' ? FA.btn('Start') : FA.btn('Add ingredients to the prompt box');
    if (!b) return 'NOBTN ' + which;
    b.click();
    for (let i = 0; i < 15; i++) { await sleep(200); if (FA.pickerInput()) return 'open'; }
    return 'NOPICKER';
  };
  FA.findOption = (name) =>
    [...document.querySelectorAll('[role="option"]')].find((o) => {
      const t = o.textContent.trim();
      return t === name || t.startsWith(name + '.') || t.startsWith(name + 'Character') || t.startsWith(name + 'Image');
    });
  FA.searchPicker = async (name) => {
    const inp = FA.pickerInput();
    if (!inp) return 'NOPICKER';
    setVal(inp, name);
    for (let i = 0; i < 15; i++) { await sleep(300); if (FA.findOption(name)) return 'found'; }
    return 'NOTFOUND';
  };
  FA.choose = async (name) => {
    const o = FA.findOption(name);
    if (!o) return 'NOTFOUND ' + name;
    o.click();
    await sleep(600);
    const add = [...document.querySelectorAll('button')].find((b) => b.textContent.trim() === 'Add to prompt');
    if (add) { add.click(); await sleep(500); }
    return 'added ' + name;
  };
  FA.closePicker = async () => { const inp = FA.pickerInput(); if (inp) { esc(inp); await sleep(300); } return !FA.pickerInput(); };
  // button inside an open picker that opens the OS file dialog (clicked from Python inside expect_file_chooser)
  FA.uploadButtonSelector = () => {
    const cands = [...document.querySelectorAll('button,[role="button"],label')].filter((b) => b.offsetParent && /upload/i.test(b.textContent + ' ' + (b.getAttribute('aria-label') || '')));
    if (!cands.length) return null;
    cands[0].setAttribute('data-fa-upload', '1');
    return '[data-fa-upload="1"]';
  };
  // Frames mode: the Start slot is the composer button before "Swap first and last frames"; filled = it shows an image
  FA.startSlot = () => {
    const bs = [...(FA.composer() || document).querySelectorAll('button')];
    const k = bs.findIndex((b) => b.getAttribute('aria-label') === 'Swap first and last frames');
    return k > 0 ? bs[k - 1] : FA.btn('Start');
  };
  FA.startFilled = () => { const b = FA.startSlot(); return !!(b && b.querySelector('img')); };
  FA.clearStart = async () => { if (FA.startFilled()) { FA.startSlot().click(); await sleep(600); } return !FA.startFilled(); };

  // ---------- settings panel (mode, frames/ingredients, aspect, model, resolution, outputs, thinking, length) ----------
  const vis = (el) => !!(el && el.offsetParent !== null && el.getBoundingClientRect().width > 0);
  const norm = (s) => (s || '').replace(/[\u{1F300}-\u{1FAFF}☀-➿]/gu, '').replace(/\s+/g, ' ').trim().toLowerCase();
  // visible label without Material icon ligature text (e.g. "videocamVideo" -> "Video", "360pinfo" -> "360p")
  FA.label = (el) => {
    let out = '';
    const walk = (n) => {
      for (const c of n.childNodes) {
        if (c.nodeType === 3) {
          const ff = getComputedStyle(c.parentElement).fontFamily || '';
          if (!/symbol|icon/i.test(ff)) out += c.textContent;
        } else if (c.nodeType === 1) walk(c);
      }
    };
    walk(el);
    return out.replace(/\s+/g, ' ').trim();
  };
  FA.panelOpen = () => [...document.querySelectorAll('[role=radio]')].some(vis);
  FA.openPanel = async () => {
    if (FA.panelOpen()) return true;
    const t = FA.btn('Settings trigger');
    if (!t) return false;
    t.click();
    for (let i = 0; i < 10 && !FA.panelOpen(); i++) await sleep(150);
    return FA.panelOpen();
  };
  FA.closeAll = async () => {
    for (let i = 0; i < 4 && (FA.panelOpen() || document.querySelector('[role=menuitem],[role=menuitemradio]')); i++) {
      esc(); esc(document.body); await sleep(200);
      if (FA.panelOpen() && i >= 1) { const t = FA.btn('Settings trigger'); if (t) t.click(); await sleep(250); }
    }
    return !FA.panelOpen();
  };
  const radios = () => [...document.querySelectorAll('[role=radio]')].filter(vis);
  const radio = (want) => radios().find((r) => norm(FA.label(r)) === norm(want));
  const menuItems = () => [...document.querySelectorAll('[role=menuitem],[role=menuitemradio],[role=option]')].filter(vis);
  FA.modelButton = () => [...document.querySelectorAll('button')].find((b) => b.getAttribute('aria-label') === 'Select model family');
  FA.state = async () => {
    await FA.openPanel();
    const st = {
      checked: radios().filter((r) => r.getAttribute('aria-checked') === 'true').map((r) => FA.label(r)),
      model: FA.modelButton() ? FA.label(FA.modelButton()) : null,
      aspect: (([...document.querySelectorAll('button')].find((b) => /^Aspect ratio/.test(b.getAttribute('aria-label') || '')) || {}).ariaLabel || null),
      length: (() => { const s = document.querySelector('input[type=range]'); return s && vis(s) ? +s.value + 3 : null; })(),
      cost: +((document.body.innerText.match(/use (\d+) credits?/i) || [])[1] || 0) || null,
    };
    return st;
  };
  FA.clickRadio = async (want) => {
    await FA.openPanel();
    const r = radio(want);
    if (!r) return 'NOTFOUND ' + want + ' have=' + JSON.stringify(radios().map((x) => FA.label(x)));
    if (r.getAttribute('aria-checked') !== 'true') { r.click(); await sleep(500); }
    return radio(want) && radio(want).getAttribute('aria-checked') === 'true' ? 'ok ' + want : 'NOTSET ' + want;
  };
  FA.chooseMenu = async (opener, want) => {
    opener.click();
    await sleep(600);
    const w = norm(want);
    const items = menuItems();
    const it = items.find((m) => norm(FA.label(m)) === w) || items.find((m) => norm(FA.label(m)).startsWith(w));
    if (!it) { const have = items.map((m) => FA.label(m).slice(0, 30)); esc(); await sleep(300); return 'NOTFOUND ' + want + ' have=' + JSON.stringify(have); }
    it.click();
    await sleep(600);
    return 'ok ' + FA.label(it).slice(0, 40);
  };
  FA.setModel = async (want) => {
    await FA.openPanel();
    const b = FA.modelButton();
    if (!b) return 'NOMODELBTN';
    if (norm(FA.label(b)).startsWith(norm(want))) return 'ok ' + FA.label(b);
    const r = await FA.chooseMenu(b, want);
    await FA.openPanel();
    return r.startsWith('ok') && FA.modelButton() && norm(FA.label(FA.modelButton())).startsWith(norm(want)) ? r : r.startsWith('ok') ? 'UNVERIFIED ' + FA.label(FA.modelButton() || b) : r;
  };
  FA.setAspect = async (want) => {
    await FA.openPanel();
    if (radio(want)) return FA.clickRadio(want);
    const b = [...document.querySelectorAll('button')].find((x) => /^Aspect ratio/.test(x.getAttribute('aria-label') || ''));
    if (!b) return 'NOASPECT';
    if ((b.getAttribute('aria-label') || '').endsWith(want)) return 'ok ' + want;
    return FA.chooseMenu(b, want);
  };
  FA.setLength = async (sec) => {
    await FA.openPanel();
    const s = document.querySelector('input[type=range]');
    if (!s || !vis(s)) return 'NOSLIDER';
    setVal(s, String(sec - 3));
    await sleep(400);
    return +s.value + 3 === sec ? 'ok ' + sec + 's' : 'NOTSET ' + (+s.value + 3);
  };
  // opts: {mode:'Image'|'Video', input:'Frames'|'Ingredients', model, aspect, res, count, thinking, seconds}
  FA.apply = async (o) => {
    const r = [];
    if (o.mode) r.push(await FA.clickRadio(o.mode));
    if (o.input) r.push(await FA.clickRadio(o.input));
    if (o.model) r.push(await FA.setModel(o.model));
    if (o.aspect) r.push(await FA.setAspect(o.aspect));
    if (o.res) r.push(await FA.clickRadio(o.res));
    if (o.thinking) r.push(await FA.clickRadio(o.thinking));
    if (o.count) r.push(await FA.clickRadio('x' + o.count));
    if (o.seconds) r.push(await FA.setLength(o.seconds));
    const st = await FA.state();
    await FA.closeAll();
    return { steps: r, state: st };
  };

  // ---------- tiles ----------
  FA.tiles = () =>
    [...document.querySelectorAll('[role="group"]')]
      .filter((g) => !g.textContent.includes('accessibility_new')) // skip character tiles
      .map((g) => ({
        g,
        name: (g.getAttribute('aria-label') || '').slice(0, 60),
        img: !!g.querySelector('img'),
        video: !!g.querySelector('video') || /videocam|play_circle/.test(g.textContent),
        pct: (g.textContent.match(/(\d+)%/) || [])[1] || '',
        failed: /fail|error|couldn.t|unable|policy|went wrong|try again/i.test(g.textContent),
        seen: g.hasAttribute('data-fa-seen'),
      }));
  FA.markSeen = () => { FA.tiles().forEach((t) => t.g.setAttribute('data-fa-seen', '1')); return FA.tiles().length; };
  // newest tiles are first in DOM order; returns the state of the first n unseen tiles
  FA.fresh = (n) => {
    const ts = FA.tiles().filter((t) => !t.seen).slice(0, n);
    return ts.map((t, i) => ({ i, name: t.name, img: t.img, video: t.video, pct: t.pct, failed: t.failed }));
  };
  FA.freshTile = (i) => FA.tiles().filter((t) => !t.seen)[i];
  FA.tagFresh = (n) => { FA.tiles().filter((t) => !t.seen).slice(0, n).forEach((t, i) => t.g.setAttribute('data-fa-slot', String(i))); return n; };

  // ---------- context menu: rename / download ----------
  FA.closeMenus = async () => { for (let i = 0; i < 3 && document.querySelector('[role="menuitem"]'); i++) { esc(); esc(document.body); await sleep(250); } return !document.querySelector('[role="menuitem"]'); };
  FA.ctx = async (g) => {
    await FA.closeMenus();
    const el = g.querySelector('img') || g.querySelector('video') || g;
    el.scrollIntoView({ block: 'center' });
    await sleep(250);
    const r = el.getBoundingClientRect();
    el.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, button: 2 }));
    for (let i = 0; i < 10 && !document.querySelector('[role="menuitem"]'); i++) await sleep(150);
    return !!document.querySelector('[role="menuitem"]');
  };
  FA.menuItem = (re) => [...document.querySelectorAll('[role="menuitem"]')].find((x) => re.test(FA.label(x)));
  FA.renameG = async (g, name) => {
    if (!(await FA.ctx(g))) return 'NOMENU';
    const m = FA.menuItem(/Rename/);
    if (!m) { await FA.closeMenus(); return 'NORENAME'; }
    m.click();
    await sleep(500);
    const inp = document.activeElement;
    if (!inp || inp.tagName !== 'INPUT') return 'NOINPUT';
    setVal(inp, name);
    await sleep(200);
    inp.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true }));
    await sleep(700);
    return 'renamed';
  };
  FA.renameFresh = async (i, name) => { const t = FA.freshTile(i); return t ? FA.renameG(t.g, name) : 'NOTILE'; };
  FA.renameSlot = async (i, name) => { const g = document.querySelector('[data-fa-slot="' + i + '"]'); if (!g) return 'NOSLOT ' + i; const r = await FA.renameG(g, name); g.removeAttribute('data-fa-slot'); return r; };
  FA.byName = (name) => FA.tiles().find((t) => t.name === name);
  // opens the Download submenu and clicks the option whose label starts with / contains `opt`
  // ("Original" = the free original size; "1080p", "1K", ...). 4K / 8K / credit options are always refused.
  FA.downloadG = async (g, opt) => {
    if (!(await FA.ctx(g))) return 'NOMENU';
    const d = FA.menuItem(/Download/);
    if (!d) { await FA.closeMenus(); return 'NODL'; }
    const before = document.querySelectorAll('[role="menuitem"]').length;
    d.click();
    for (let i = 0; i < 20 && document.querySelectorAll('[role="menuitem"]').length <= before; i++) await sleep(150);
    const subs = [...document.querySelectorAll('[role="menuitem"]')].slice(before).filter((x) => x.offsetParent);
    const labels = subs.map((x) => FA.label(x));
    const w = opt.toLowerCase();
    const it = subs.find((x) => FA.label(x).toLowerCase().startsWith(w)) || subs.find((x) => FA.label(x).toLowerCase().includes(w));
    if (!it) { await FA.closeMenus(); return 'NOOPT ' + opt + ' have=' + JSON.stringify(labels); }
    if (/\b(4k|8k)\b|credit/i.test(FA.label(it))) { await FA.closeMenus(); return 'PAID refused: ' + FA.label(it); }
    it.click();
    return 'clicked';
  };
  FA.downloadByName = async (name, opt) => { const t = FA.byName(name); return t ? FA.downloadG(t.g, opt) : 'NOTILE ' + name; };

  // ---------- probe (debug: text-only overview of the page) ----------
  FA.probe = () => ({
    url: location.href,
    composer: FA.composerText(),
    composerButtons: FA.composer() ? [...FA.composer().querySelectorAll('button')].map((b) => (b.getAttribute('aria-label') || b.textContent.trim()).slice(0, 40)) : [],
    tiles: FA.tiles().slice(0, 6).map((t) => ({ name: t.name, img: t.img, video: t.video, pct: t.pct, failed: t.failed })),
    tileCount: FA.tiles().length,
  });
  FA.version = '1';
  return 'FA ok';
})();
