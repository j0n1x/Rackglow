/* The app store: only loaded when it's switched on in config.yaml. Uses the helpers of the map's page
   (el, sv, $, mask, link, T, DE, demo). Everything from the catalogue is set as text, never as HTML. */
(() => {
const S = DE
  ? {store:'App Store', find:'Apps suchen', all:'Alle', mine:'Installiert', none:'Keine App gefunden.', noneMine:'Noch nichts aus dem Store installiert.', back:'Zurück', load:'Wird geladen …',
     install:'Installieren', open:'Öffnen', start:'Starten', stop:'Stoppen', remove:'Entfernen', running:'läuft', stopped:'gestoppt', restarting:'stürzt ab und startet neu', unknown:'Status unbekannt',
     about:'Beschreibung', tips:'Vor dem Installieren', ports:'Ports', folders:'Speicherorte', env:'Weitere Einstellungen', site:'Webseite', arch:'Läuft nicht auf dem Prozessor dieses Rechners.',
     used:p => `Port ${p} ist schon belegt.`, risk:'Diese App verlangt weitreichende Rechte', riskAsk:'Diese App bekommt weitreichende Rechte auf deinem Rechner. Installiere sie nur, wenn du ihr vertraust.',
     pw:'Store-Passwort', cancel:'Abbrechen', ok:'Weiter', removeAsk:'Die Container werden gelöscht. Die Daten in den Speicherorten bleiben erhalten.',
     doing:{install:'wird installiert', start:'wird gestartet', stop:'wird gestoppt', remove:'wird entfernt'}, done:{install:'ist installiert und erscheint gleich auf der Karte.', start:'läuft.', stop:'ist gestoppt.', remove:'ist entfernt.'}, failed:'hat nicht geklappt',
     pull:'Download', up:'Container werden gestartet', close:'Schließen',
     cat:{Media:'Medien', Productivity:'Produktivität', AI:'KI', Networking:'Netzwerk', Developer:'Entwicklung', Home:'Zuhause', Finance:'Finanzen', Social:'Soziales', Others:'Sonstiges'},
     risks:{privileged:'voller Zugriff auf den Rechner (privileged)', hostnet:'direkter Zugriff auf dein Netzwerk; belegte Ports lassen sich vorher nicht prüfen', hostns:'sieht Prozesse des Rechners', cap:'Systemrecht', unconfined:'ohne Schutzprofil', device:'Gerät', docker:'kann alle Container und damit den Rechner steuern', path:'Zugriff auf Ordner'},
     err:{password:'Das Passwort stimmt nicht.', wait:'Zu viele Versuche. Bitte eine Minute warten.', busy:'Es läuft schon etwas:', installed:'Schon installiert:', container:'Es gibt schon einen Container mit diesem Namen:', network:'Es gibt schon ein Netzwerk mit diesem Namen:', port_busy:'Schon belegt, Port', port_twice:'Doppelt vergeben, Port', port:'Kein gültiger Port:', folder:'Kein gültiger Ordner (vollständiger Pfad wie /DATA/app):', changed:'Die App wurde gerade aktualisiert. Bitte neu öffnen.', arch:'Läuft nicht auf dem Prozessor dieses Rechners.', docker:'Docker antwortet nicht. Läuft docker-store-proxy?', catalogue:'Der App-Katalog ist nicht erreichbar.', recipe:'Diese App lässt sich hier nicht sicher installieren:', unknown:'Nicht gefunden:', net:'Keine Verbindung zum Server'}}
  : {store:'App store', find:'Search apps', all:'All', mine:'Installed', none:'No app found.', noneMine:'Nothing installed from the store yet.', back:'Back', load:'Loading …',
     install:'Install', open:'Open', start:'Start', stop:'Stop', remove:'Remove', running:'running', stopped:'stopped', restarting:'keeps crashing and restarting', unknown:'state unknown',
     about:'About', tips:'Before you install', ports:'Ports', folders:'Folders', env:'More settings', site:'Website', arch:'Does not run on this machine\'s processor.',
     used:p => `Port ${p} is already in use.`, risk:'This app asks for far-reaching rights', riskAsk:'This app gets far-reaching rights on your machine. Only install it if you trust it.',
     pw:'Store password', cancel:'Cancel', ok:'Continue', removeAsk:'Its containers are deleted. The data in its folders stays.',
     doing:{install:'is being installed', start:'is starting', stop:'is stopping', remove:'is being removed'}, done:{install:'is installed and will show up on the map in a moment.', start:'is running.', stop:'is stopped.', remove:'is removed.'}, failed:'did not work',
     pull:'Download', up:'Starting containers', close:'Close', cat:{},
     risks:{privileged:'full access to the machine (privileged)', hostnet:'direct access to your network; ports in use can\'t be checked beforehand', hostns:'sees the machine\'s processes', cap:'system right', unconfined:'without a protection profile', device:'device', docker:'can control every container, and so the machine', path:'access to the folder'},
     err:{password:'Wrong password.', wait:'Too many tries. Please wait a minute.', busy:'Something is already running:', installed:'Already installed:', container:'There is already a container with this name:', network:'There is already a network with this name:', port_busy:'Already in use, port', port_twice:'Used twice, port', port:'Not a valid port:', folder:'Not a valid folder (a full path like /DATA/app):', changed:'The app was just updated. Please open it again.', arch:'Does not run on this machine\'s processor.', docker:'Docker does not answer. Is docker-store-proxy running?', catalogue:'The app catalogue can\'t be reached.', recipe:'This app can\'t be installed safely here:', unknown:'Not found:', net:'Cannot reach the server'}};
const lang = DE ? 'de' : 'en', MINE = '\0mine';
let apps = null, status = {apps: [], job: null}, tab = '', shown = null, form = {}, password = '', timer = null, hiddenJob = 0, seen = null;

/* ---- server ---------------------------------------------------------------------------------- */
async function api(what, body) {
  let r, answer;
  try {
    r = await fetch('api/store/' + what, body ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)} : {cache: 'no-store'});
    answer = await r.json();
  } catch { throw {error: 'net', detail: ''}; }
  if (!r.ok) throw answer;
  return answer;
}
const say = e => ((S.err[e.error] || e.error || String(e)) + (e.detail && !['password', 'wait', 'changed', 'arch', 'docker', 'catalogue'].includes(e.error) ? ' ' + mask(e.detail) : ''));
const picture = (id, file) => 'api/store/asset?id=' + encodeURIComponent(id) + '&file=' + encodeURIComponent(file);
const installed = id => status.apps.find(a => a.id === id), busy = () => status.job?.state === 'busy';
function button(text, cls, parent, act) { const b = el('button', cls, parent); b.type = 'button'; b.textContent = text; b.onclick = act; return b; }
function icon(a, parent) { const i = el('img', 'ic', parent); i.alt = ''; i.loading = 'lazy'; i.onerror = () => { i.onerror = null; i.removeAttribute('src'); }; if (a.icon) i.src = picture(a.id, a.icon); }
function address(a) {
  if (!a.web?.port) return '';
  const h = status.host || location.hostname; return `${a.web.scheme}://${h.includes(':') && h[0] !== '[' ? `[${h}]` : h}:${a.web.port}${a.web.path}`;
}

/* ---- window ---------------------------------------------------------------------------------- */
const btn = document.createElement('button'); btn.id = 'store-open'; btn.title = S.store;
sv('svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'}, btn).innerHTML = '<path d="M5 8h14l1 12H4zM9 8V7a3 3 0 0 1 6 0v1M12 11.5v5M9.5 14h5"/>'; btn.append(S.store);
$('fit').before(btn);
const box = el('dialog', '', document.body); box.id = 'store'; box.setAttribute('aria-label', S.store);
const head = el('header', '', box), back = button('←', '', head, () => list()), title = el('h2', '', head), find = el('input', '', head);
back.setAttribute('aria-label', S.back); find.type = 'search'; find.placeholder = S.find; find.setAttribute('aria-label', S.find);
const x = button('×', '', head, () => box.close()); x.style.fontSize = '20px'; x.setAttribute('aria-label', S.close);
const strip = el('div', '', box); strip.id = 's-job'; strip.hidden = true; strip.setAttribute('role', 'status');
const tabs = el('div', '', box); tabs.id = 's-tabs';
const body = el('div', '', box); body.id = 's-body';
box.addEventListener('keydown', e => { if (e.key === 'Escape') e.stopPropagation(); });  // closes the store, not what's behind it
btn.onclick = async () => {
  box.showModal(); list(); poll();
  if (!apps) try { apps = (await api('apps?lang=' + lang)).sort((a, b) => a.title.localeCompare(b.title)); if (!shown) list(); }
  catch (e) { if (!shown) message(say(e)); }
};
box.onclose = () => { shown = null; if (!busy()) clearTimeout(timer); };
find.oninput = () => { if (tab === MINE) tab = ''; grid(); };
function message(text) { body.replaceChildren(); el('p', 'empty', body).textContent = text; }

async function poll() {
  clearTimeout(timer);
  try { update(await api('status')); } catch (e) { update({...status, problem: e}); }
  if (box.open || busy()) timer = setTimeout(poll, busy() ? 1200 : 8000);
}
function update(s) {
  status = s;
  const j = s.job; strip.replaceChildren(); strip.className = '';
  seen ??= j && j.state !== 'busy' ? j.n : 0;  // finished before this page was opened: old news
  const show = j && j.n !== hiddenJob && (j.state === 'busy' || j.n > seen);
  strip.hidden = !show && !s.problem;
  if (show) {
    const t = el('span', '', strip);
    if (j.state === 'busy') {
      t.textContent = `${j.title} ${S.doing[j.action]} …` + (j.phase === 'pull' ? ` ${S.pull}${j.percent === null ? '' : ' ' + j.percent + ' %'}` : j.phase === 'up' ? ' ' + S.up : '');
      const u = el('u', j.percent === null ? 'wait' : '', strip); if (j.percent !== null) u.style.setProperty('--v', j.percent + '%');
    } else {
      t.textContent = j.state === 'failed' ? `${j.title}: ${S[j.action]} ${S.failed}.\n${mask(j.error)}` : `${j.title} ${S.done[j.action]}`;
      strip.className = j.state === 'failed' ? 'bad' : '';
      button('×', '', strip, () => { hiddenJob = j.n; update(status); }).setAttribute('aria-label', S.close);
    }
  } else if (s.problem) { strip.className = 'bad'; el('span', '', strip).textContent = say(s.problem); }
  // only redraw what changed, so nobody loses their place, their focus or what they typed
  const sig = JSON.stringify([s.apps, busy(), s.host]); if (sig === update.sig) return; update.sig = sig;
  if (!box.open) return;
  if (shown) actions(); else if (apps) list(true);
}

/* ---- all apps -------------------------------------------------------------------------------- */
function list(keep) {
  shown = null; back.hidden = true; title.textContent = S.store; find.hidden = false; tabs.hidden = false;
  const top = keep ? body.scrollTop : list.top || 0; list.top = 0;
  if (!apps) return message(S.load);
  const at = keep && tabs.contains(document.activeElement) ? [...tabs.children].indexOf(document.activeElement) : -1;
  tabs.replaceChildren();
  const count = {}; for (const a of apps) count[a.category] = (count[a.category] || 0) + 1;
  for (const [key, name] of [['', S.all], [MINE, `${S.mine} (${status.apps.length})`], ...Object.keys(count).sort((a, b) => count[b] - count[a]).map(c => [c, S.cat[c] || c])])
    { const b = button(name, '', tabs, () => { tab = key; find.value = ''; list(); }); b.setAttribute('aria-pressed', tab === key); }
  if (at >= 0) tabs.children[at]?.focus();
  grid(); body.scrollTop = top;
}
function grid() {
  for (const b of tabs.children) b.setAttribute('aria-pressed', b === tabs.children[0] ? tab === '' : b.getAttribute('aria-pressed') === 'true' && tab !== '');
  const words = find.value.toLowerCase().split(/\s+/).filter(Boolean);
  const all = tab === MINE ? status.apps.map(m => apps.find(a => a.id === m.id) || {id: m.id, title: m.title, tagline: '', category: '', fits: true}) : apps;
  const hits = all.filter(a => (!tab || tab === MINE || a.category === tab) && words.every(w => (a.title + ' ' + a.tagline).toLowerCase().includes(w)));
  if (words.length) hits.sort((a, b) => b.title.toLowerCase().includes(words[0]) - a.title.toLowerCase().includes(words[0]));
  const focused = body.contains(document.activeElement) ? document.activeElement.dataset.id : null;
  if (!hits.length) return message(tab === MINE ? S.noneMine : S.none);
  const ul = el('ul'); ul.id = 's-grid';
  for (const a of hits) {
    const b = button('', '', el('li', '', ul), () => { list.top = body.scrollTop; app(a); }), mine = installed(a.id); b.dataset.id = a.id;
    icon(a, b); const d = el('div', '', b); el('b', '', d).textContent = a.title; el('p', '', d).textContent = a.fits ? a.tagline : S.arch;
    if (mine) el('span', 'tag ' + mine.state, b).textContent = S[mine.state];
  }
  body.replaceChildren(ul); if (focused) ul.querySelector(`[data-id="${CSS.escape(focused)}"]`)?.focus();
}

/* ---- one app --------------------------------------------------------------------------------- */
async function app(a) {
  shown = a; form = {}; back.hidden = false; find.hidden = true; tabs.hidden = true; title.textContent = ''; message(S.load); back.focus();
  let d;
  try { d = await api('app?lang=' + lang + '&id=' + encodeURIComponent(a.id)); }
  catch (e) { if (shown !== a) return; if (!installed(a.id)) return message(say(e)); d = {...a, broken: true, ports: [], folders: [], env: [], risks: [], busy: [], screens: []}; }  // it can still be stopped or removed
  if (shown !== a) return;
  shown = d; body.scrollTop = 0;
  const w = el('div'); w.id = 's-app'; body.replaceChildren(w);
  const top = el('div', '', w); top.id = 's-top'; icon(d, top);
  const t = el('div', '', top); el('h2', '', t).textContent = d.title; el('p', '', t).textContent = d.tagline;
  el('p', '', t).textContent = [d.developer, d.version].filter(Boolean).join(' · ');
  el('div', '', top).id = 's-act';
  if (d.risks.length) {
    const r = el('div', 'box risk', w); el('b', '', r).textContent = S.risk; const ul = el('ul', '', r);
    for (const [code, detail] of d.risks) el('li', '', ul).textContent = (S.risks[code] || code) + (detail ? ': ' + detail : '');
  }
  if (d.tips) { const b = el('div', 'box', w); el('b', '', b).textContent = S.tips; el('p', 'text', b).textContent = d.tips; }
  el('div', '', w).id = 's-form';
  if (d.screens.length) { const s = el('div', '', w); s.id = 's-shots'; for (const f of d.screens) { const i = el('img', '', s); i.alt = ''; i.loading = 'lazy'; i.onerror = () => i.remove(); i.src = picture(d.id, f); } }
  if (d.description) { el('h3', '', w).textContent = S.about; el('p', 'text', w).textContent = d.description; }
  if (/^https?:\/\//.test(d.website || '')) { const l = el('a', 'b line', w); l.href = d.website; l.target = '_blank'; l.rel = 'noopener noreferrer'; l.style.marginTop = '14px'; l.textContent = S.site; }
  fields(); actions();
}
function fields() {
  const f = $('s-form'), d = shown; let id = 0; f.replaceChildren(); form = {ports: {}, folders: {}, env: {}};
  const row = (parent, kind, key, label, value) => {
    const r = el('div', 'row', parent), l = el('label', '', r), i = el('input', '', r); l.textContent = label; l.htmlFor = i.id = 's-f' + id++; i.value = value; i.autocomplete = 'off'; i.spellcheck = false;
    i.oninput = () => { if (i.value === value) delete form[kind][key]; else form[kind][key] = i.value; if (kind === 'ports') check(); };
    return i;
  };
  const section = (name, items) => items.length && (el('h3', '', f).textContent = name);
  section(S.ports, d.ports);
  const inputs = d.ports.map(p => [row(f, 'ports', p.key, `${p.target}${p.proto === 'udp' ? ' (UDP)' : ''}`, p.port), p]);
  const span = v => { const m = /^(\d{1,5})(?:-(\d{1,5}))?$/.exec(v.trim()); return m ? [+m[1], +(m[2] || m[1])] : null; };
  function check() {
    for (const [i, p] of inputs) {
      const s = span(i.value), hit = s && d.busy.find(([n, proto]) => proto === p.proto && n >= s[0] && n <= s[1]), bad = !s || hit;
      i.setAttribute('aria-invalid', !!bad); i.parentNode.querySelector('em')?.remove();
      if (bad) el('em', '', i.parentNode).textContent = hit ? S.used(hit[0]) : S.err.port + ' ' + i.value;
    }
  }
  section(S.folders, d.folders); for (const v of d.folders) row(f, 'folders', v.key, v.target, v.path);
  if (d.env.length) { const e = el('details', '', f); el('summary', '', e).textContent = S.env; const many = new Set(d.env.map(v => v.service)).size > 1; for (const v of d.env) row(e, 'env', v.key, many ? `${v.service}: ${v.name}` : v.name, v.value); }
  check();
}
function actions() {
  const bar = $('s-act'), d = shown; if (!bar || !d) return; const mine = installed(d.id), had = bar.contains(document.activeElement);
  bar.replaceChildren(); $('s-form').hidden = !!mine;
  if (!mine) { const b = button(S.install, 'go', bar, install); b.disabled = busy() || !d.fits || d.broken; if (!d.fits) el('span', 'tag stopped', bar).textContent = S.arch; if (had) b.focus(); return; }
  el('span', 'tag ' + mine.state, bar).textContent = S[mine.state];
  const u = address(mine); if (u && mine.state === 'running') { const a = el('a', 'b go', bar); link(a, u); a.textContent = S.open; }
  const act = (what, text) => { const b = button(text, 'line', bar, () => what === 'remove' ? ask({title: `${mine.title}: ${S.remove}?`, text: S.removeAsk, go: S.remove, must: true}, what, {name: mine.name}) : ask({title: mine.title, go: text}, what, {name: mine.name})); b.disabled = busy(); };
  if (mine.state === 'stopped' || mine.state === 'unknown') act('start', S.start); if (mine.state !== 'stopped') act('stop', S.stop); act('remove', S.remove);
}
function install() {
  const d = shown; ask({title: `${d.title}: ${S.install}`, text: d.risks.length ? S.riskAsk : '', go: S.install, must: d.risks.length > 0}, 'install', {id: d.id, hash: d.hash, ...form});
}

/* ---- password and confirmation ---------------------------------------------------------------
   The password is asked for once per visit and only kept in memory: reloading the page forgets it. */
const dlg = el('dialog', '', document.body); dlg.id = 'ask';
dlg.addEventListener('keydown', e => { if (e.key === 'Escape') e.stopPropagation(); });
function ask(q, what, data) {
  dlg.replaceChildren(); const f = el('form', '', dlg); let pw = null, sending = false;
  el('h2', '', f).textContent = q.title; if (q.text) el('p', '', f).textContent = q.text;
  const need = () => { if (pw) return; const l = el('label', ''); l.textContent = S.pw; pw = el('input', '', l); pw.type = 'password'; pw.autocomplete = 'current-password'; pw.required = true; bad.before(l); };
  const bad = el('p', 'bad', f); bad.setAttribute('role', 'alert'); bad.hidden = true;
  const foot = el('footer', '', f); button(S.cancel, '', foot, () => dlg.close()); const go = el('button', 'go', foot); go.textContent = q.go;
  if (!password) need();
  const send = async () => {
    if (sending) return; sending = go.disabled = true; const p = pw ? pw.value : password;
    try { const s = await api(what, {...data, password: p}); password = p; dlg.close(); hiddenJob = 0; update(s); poll(); }
    catch (e) {
      if (e.error === 'password') { password = ''; need(); pw.value = ''; } else if (e.error !== 'wait' && e.error !== 'net') password = p;  // past the check, so it was right
      bad.textContent = say(e); bad.hidden = false; if (!dlg.open) dlg.showModal(); (pw || go).focus();
    }
    sending = go.disabled = false;
  };
  f.onsubmit = e => { e.preventDefault(); send(); };
  if (password && !q.must) return send();
  dlg.showModal(); (pw || go).focus();
}
})();
