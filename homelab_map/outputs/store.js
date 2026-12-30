/* The app store: only loaded when it's switched on in config.yaml. Uses the helpers of the map's page
   (el, sv, $, mask, link, T, DE, demo). Everything from the catalogue is set as text, never as HTML. */
(() => {
const S = DE
  ? {store:'App Store', find:'Apps suchen', all:'Alle', mine:'Installiert', none:'Keine App gefunden.', noneMine:'Noch nichts aus dem Store installiert.', back:'Zurück', load:'Wird geladen …',
     install:'Installieren', open:'Öffnen', start:'Starten', update:'Aktualisieren', stop:'Stoppen', remove:'Entfernen', running:'läuft', stopped:'gestoppt', restarting:'stürzt ab und startet neu', unknown:'Status unbekannt', paused:'pausiert',
     about:'Beschreibung', tips:'Vor dem Installieren', ports:'Ports', folders:'Speicherorte', env:'Weitere Einstellungen', site:'Webseite', arch:'Läuft nicht auf dem Prozessor dieses Rechners.',
     used:p => `Port ${p} ist schon belegt.`, risk:'Diese App verlangt weitreichende Rechte', riskAsk:'Diese App bekommt weitreichende Rechte auf deinem Rechner. Installiere sie nur, wenn du ihr vertraust.',
     pw:'Store-Passwort', cancel:'Abbrechen', ok:'Weiter', removeAsk:'Die Container werden gelöscht. Die Daten in den Speicherorten bleiben erhalten.',
     fresh:'Update', updates:n => n === 1 ? '1 Update verfügbar' : `${n} Updates verfügbar`, updateAsk:'Deine Ports, Ordner, Einstellungen und Daten bleiben. Startet die neue Version nicht, läuft danach wieder die alte. Hat die neue Version ihre Daten schon umgebaut, hilft nur ein Backup: Sichere Wichtiges vorher.',
     newRisk:'Die neue Version verlangt zusätzliche Rechte:', lost:'Das gibt es in der neuen Version nicht mehr:', lostKind:{port:'Port', folder:'Speicherort (die Daten darin bleiben liegen)', env:'Einstellung'},
     old:{kept:'Die alte Version ist unverändert.', restored:'Die alte Version ist wieder da.', broken:'Auch die alte Version startet nicht mehr.'},
     doing:{update:'wird aktualisiert', create:'wird erstellt', install:'wird installiert', start:'wird gestartet', stop:'wird gestoppt', remove:'wird entfernt'}, done:{update:'ist aktualisiert.', create:'läuft und erscheint gleich auf der Karte.', install:'ist installiert und erscheint gleich auf der Karte.', start:'läuft.', stop:'ist gestoppt.', remove:'ist entfernt.'}, failed:'hat nicht geklappt',
     pull:'Download', up:'Container werden gestartet', check:'Prüfe, ob alles läuft', undo:'Zurück zur alten Version', close:'Schließen',
     others:'Andere Container', noneOthers:'Keine anderen Container gefunden.', manage:'Verwalten', stack:p => `gehört zum Compose-Projekt ${p}`, stopAsk:'Was diesen Container braucht, funktioniert nicht, bis du ihn wieder startest. Das kann auch dein Netz oder diese Seite treffen.',
     goneAsk:'Das lässt sich nicht rückgängig machen. Ordner und Volumes bleiben erhalten, alles andere im Container wird gelöscht, auch seine Einstellungen. Neu anlegen kannst du ihn nur mit deiner Compose-Datei oder dem Befehl von damals.', goneFor:'Endgültig entfernen',
     own:'Eigener Container', ownTag:'selbst erstellt', byForm:'Formular', byFile:'Compose-Datei', name:'Name', image:'Image', imageHint:'z. B. nginx:latest oder ghcr.io/name/app:1.2', create:'Erstellen', anyway:'Trotzdem erstellen', add:'Hinzufügen', drop:'Zeile entfernen',
     inside:'Container', outside:'Rechner', outsidePort:'Port auf dem Rechner', insidePort:'Port im Container', outsideFolder:'Ordner auf dem Rechner', insideFolder:'Ordner im Container', proto:'Protokoll', env1:'Umgebungsvariablen', key:'Name', value:'Wert', auto:'auto',
     fileHint:f => `Relative Ordner wie ./daten landen unter ${f}/AppData/<Name>. Es gibt hier keine .env-Datei: Werte bitte direkt eintragen. build, env_file, secrets und Netzwerke oder Volumes anderer Container gehen nicht.`, folderHint:'Ohne Angabe bekommt der Container einen eigenen Ordner unter', ownRisk:'Dieser Container bekommt weitreichende Rechte auf deinem Rechner. Erstelle ihn nur, wenn du das so willst.',
     cat:{Media:'Medien', Productivity:'Produktivität', AI:'KI', Networking:'Netzwerk', Developer:'Entwicklung', Home:'Zuhause', Finance:'Finanzen', Social:'Soziales', Others:'Sonstiges'},
     risks:{privileged:'voller Zugriff auf den Rechner (privileged)', hostnet:'direkter Zugriff auf dein Netzwerk; belegte Ports lassen sich vorher nicht prüfen', hostns:'sieht Prozesse des Rechners', cap:'Systemrecht', unconfined:'ohne Schutzprofil', device:'Gerät', docker:'kann alle Container und damit den Rechner steuern', path:'Zugriff auf Ordner'},
     err:{password:'Das Passwort stimmt nicht.', wait:'Zu viele Versuche. Bitte eine Minute warten.', busy:'Es läuft schon etwas:', name:'Bitte einen Namen mit Buchstaben oder Zahlen eingeben.', image:'Kein gültiges Image:', env:'Kein gültiger Name für eine Variable:', variable:'Diese Variable hat hier keinen Wert, bitte direkt eintragen:', request:'Die Eingabe ist zu groß oder unvollständig.', installed:'Schon installiert:', latest:'Schon aktuell:', container:'Es gibt schon einen Container mit diesem Namen:', vanishes:'Dieser Container löscht sich beim Stoppen selbst (--rm). Nutze dafür Entfernen:', network:'Es gibt schon ein Netzwerk mit diesem Namen:', port_busy:'Schon belegt, Port', port_twice:'Doppelt vergeben, Port', port:'Kein gültiger Port:', folder:'Kein gültiger Ordner (vollständiger Pfad wie /DATA/app):', changed:'Die App wurde gerade aktualisiert. Bitte neu öffnen.', arch:'Läuft nicht auf dem Prozessor dieses Rechners.', docker:'Docker antwortet nicht. Läuft docker-store-proxy?', catalogue:'Der App-Katalog ist nicht erreichbar.', recipe:'Das lässt sich hier nicht sicher starten:', unknown:'Nicht gefunden:', net:'Keine Verbindung zum Server'}}
  : {store:'App store', find:'Search apps', all:'All', mine:'Installed', none:'No app found.', noneMine:'Nothing installed from the store yet.', back:'Back', load:'Loading …',
     install:'Install', open:'Open', start:'Start', update:'Update', stop:'Stop', remove:'Remove', running:'running', stopped:'stopped', restarting:'keeps crashing and restarting', unknown:'state unknown', paused:'paused',
     about:'About', tips:'Before you install', ports:'Ports', folders:'Folders', env:'More settings', site:'Website', arch:'Does not run on this machine\'s processor.',
     used:p => `Port ${p} is already in use.`, risk:'This app asks for far-reaching rights', riskAsk:'This app gets far-reaching rights on your machine. Only install it if you trust it.',
     pw:'Store password', cancel:'Cancel', ok:'Continue', removeAsk:'Its containers are deleted. The data in its folders stays.',
     fresh:'Update', updates:n => n === 1 ? '1 update available' : `${n} updates available`, updateAsk:'Your ports, folders, settings and data stay. If the new version doesn\'t start, the old one is started again. Should the new version have converted its data by then, only a backup helps: save what matters first.',
     newRisk:'The new version asks for more rights:', lost:'No longer part of the new version:', lostKind:{port:'port', folder:'folder (its data stays where it is)', env:'setting'},
     old:{kept:'The old version is unchanged.', restored:'The old version is back.', broken:'The old version doesn\'t start any more either.'},
     doing:{update:'is being updated', create:'is being created', install:'is being installed', start:'is starting', stop:'is stopping', remove:'is being removed'}, done:{update:'is updated.', create:'is running and will show up on the map in a moment.', install:'is installed and will show up on the map in a moment.', start:'is running.', stop:'is stopped.', remove:'is removed.'}, failed:'did not work',
     pull:'Download', up:'Starting containers', check:'Checking that it runs', undo:'Going back to the old version', close:'Close', cat:{},
     others:'Other containers', noneOthers:'No other containers found.', manage:'Manage', stack:p => `belongs to the compose project ${p}`, stopAsk:'Whatever needs this container won\'t work until you start it again. That can include your network or this page.',
     goneAsk:'This can\'t be undone. Folders and volumes stay, everything else in the container is deleted, including its settings. You can only create it again with your compose file or the command you used back then.', goneFor:'Remove for good',
     own:'Own container', ownTag:'created by you', byForm:'Form', byFile:'Compose file', name:'Name', image:'Image', imageHint:'e.g. nginx:latest or ghcr.io/name/app:1.2', create:'Create', anyway:'Create anyway', add:'Add', drop:'Remove row',
     inside:'Container', outside:'Machine', outsidePort:'Port on the machine', insidePort:'Port in the container', outsideFolder:'Folder on the machine', insideFolder:'Folder in the container', proto:'Protocol', env1:'Environment variables', key:'Name', value:'Value', auto:'auto',
     fileHint:f => `Relative folders like ./data end up in ${f}/AppData/<name>. There is no .env file here: put values in directly. build, env_file, secrets, and networks or volumes of other containers don't work.`, folderHint:'Left empty, the container gets a folder of its own in', ownRisk:'This container gets far-reaching rights on your machine. Only create it if that is what you want.',
     risks:{privileged:'full access to the machine (privileged)', hostnet:'direct access to your network; ports in use can\'t be checked beforehand', hostns:'sees the machine\'s processes', cap:'system right', unconfined:'without a protection profile', device:'device', docker:'can control every container, and so the machine', path:'access to the folder'},
     err:{password:'Wrong password.', wait:'Too many tries. Please wait a minute.', busy:'Something is already running:', name:'Please enter a name with letters or digits.', image:'Not a valid image:', env:'Not a valid name for a variable:', variable:'This variable has no value here, please put it in directly:', request:'The input is too large or incomplete.', installed:'Already installed:', latest:'Already up to date:', container:'There is already a container with this name:', vanishes:'This container deletes itself when stopped (--rm). Use Remove for that:', network:'There is already a network with this name:', port_busy:'Already in use, port', port_twice:'Used twice, port', port:'Not a valid port:', folder:'Not a valid folder (a full path like /DATA/app):', changed:'The app was just updated. Please open it again.', arch:'Does not run on this machine\'s processor.', docker:'Docker does not answer. Is docker-store-proxy running?', catalogue:'The app catalogue can\'t be reached.', recipe:'This can\'t be started safely here:', unknown:'Not found:', net:'Cannot reach the server'}};
const lang = DE ? 'de' : 'en', MINE = '\0mine', REST = '\0rest';
let apps = null, status = {apps: [], job: null}, tab = '', shown = null, form = {}, password = '', timer = null, hiddenJob = 0, seen = null, offline = '', draft = null;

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
// containers that were there before look like installed apps here, just without a page in the catalogue
const others = () => (status.others || []).map(c => ({id: c.id, container: c.id, name: c.name, title: mask(c.name), tagline: mask(c.image), state: c.state, project: c.project, fits: true, own: true}));
const entry = m => apps?.find(a => a.id === m.id) || {id: m.id, title: m.title, tagline: mask((m.images || []).join(', ')), category: '', fits: true, own: m.own};
const installed = id => status.apps.find(a => a.id === id) || others().find(c => c.id === id), busy = () => status.job?.state === 'busy';
function button(text, cls, parent, act) { const b = el('button', cls, parent); b.type = 'button'; b.textContent = text; b.onclick = act; return b; }
const CUBE = '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9"/>';
function icon(a, parent) {
  if (a.own) { const s = el('span', 'ic cube', parent); sv('svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'}, s).innerHTML = CUBE; return; }
  const i = el('img', 'ic', parent); i.alt = ''; i.loading = 'lazy'; i.onerror = () => { i.onerror = null; i.removeAttribute('src'); }; if (a.icon) i.src = picture(a.id, a.icon);
}
function address(a) {
  if (!a.web?.port) return '';
  const h = status.host || location.hostname; return `${a.web.scheme}://${h.includes(':') && h[0] !== '[' ? `[${h}]` : h}:${a.web.port}${a.web.path}`;
}

/* ---- window ---------------------------------------------------------------------------------- */
const btn = document.createElement('button'); btn.id = 'store-open'; btn.title = S.store;
sv('svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'}, btn).innerHTML = '<path d="M5 8h14l1 12H4zM9 8V7a3 3 0 0 1 6 0v1M12 11.5v5M9.5 14h5"/>'; btn.append(S.store); const badge = el('span', 'new', btn); badge.hidden = true;
$('fit').before(btn);
const box = el('dialog', '', document.body); box.id = 'store'; box.setAttribute('aria-label', S.store);
const head = el('header', '', box), back = button('←', '', head, () => list()), title = el('h2', '', head), find = el('input', '', head);
back.setAttribute('aria-label', S.back); find.type = 'search'; find.placeholder = S.find; find.setAttribute('aria-label', S.find);
const plus = button('+', 'line', head, () => create()); plus.id = 's-new'; plus.hidden = true; plus.title = S.own; plus.setAttribute('aria-label', S.own); el('span', '', plus).textContent = S.own;
const x = button('×', '', head, () => box.close()); x.style.fontSize = '20px'; x.setAttribute('aria-label', S.close);
const strip = el('div', '', box); strip.id = 's-job'; strip.hidden = true; strip.setAttribute('role', 'status');
const tabs = el('div', '', box); tabs.id = 's-tabs';
const body = el('div', '', box); body.id = 's-body';
box.addEventListener('keydown', e => { if (e.key === 'Escape') e.stopPropagation(); });  // closes the store, not what's behind it
btn.onclick = () => openBox();
async function openBox(target) {
  box.showModal(); target ? app(target) : list(); poll();
  if (!apps || offline) try { apps = (await api('apps?lang=' + lang)).sort((a, b) => a.title.localeCompare(b.title)); offline = ''; if (!shown) list(); }
  catch (e) { offline = say(e); apps ??= []; if (!shown) list(); }  // what's installed can still be managed
}
box.onclose = () => { shown = null; if (!busy()) clearTimeout(timer); };
find.oninput = () => { if (tab === MINE) tab = ''; grid(); };
function message(text) { body.replaceChildren(); el('p', 'empty', body).textContent = text; }

async function glance() { if (!box.open) try { update(await api('status')); } catch {} }
glance(); setTimeout(glance, 15000); setInterval(glance, 10 * 60000);  // the server looks for updates in the background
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
  if (draft && j?.action === 'create' && j.state === 'done' && j.n > (draft.after ?? Infinity)) draft = null;  // it worked: next time start afresh
  strip.hidden = !show && !s.problem;
  if (show) {
    const t = el('span', '', strip);
    if (j.state === 'busy') {
      t.textContent = `${j.title} ${S.doing[j.action]} …` + (j.phase === 'pull' ? ` ${S.pull}${j.percent === null ? '' : ' ' + j.percent + ' %'}` : {up: ' ' + S.up, check: ' ' + S.check, back: ' ' + S.undo}[j.phase] || '');
      const u = el('u', j.percent === null ? 'wait' : '', strip); if (j.percent !== null) u.style.setProperty('--v', j.percent + '%');
    } else {
      t.textContent = j.state === 'failed' ? `${j.title}: ${S[j.action]} ${S.failed}.${j.action === 'update' && S.old[j.old] ? ' ' + S.old[j.old] : ''}\n${mask(j.error)}` : `${j.title} ${S.done[j.action]}`;
      strip.className = j.state === 'failed' ? 'bad' : '';
      button('×', '', strip, () => { hiddenJob = j.n; update(status); }).setAttribute('aria-label', S.close);
    }
  } else if (s.problem) { strip.className = 'bad'; el('span', '', strip).textContent = say(s.problem); }
  const n = s.apps.filter(a => a.update).length; badge.hidden = !n; badge.textContent = n; btn.title = n ? `${S.store}: ${S.updates(n)}` : S.store; badge.setAttribute('aria-label', S.updates(n));
  // only redraw what changed, so nobody loses their place, their focus or what they typed
  const sig = JSON.stringify([s.apps, busy(), s.host, s.own, s.others]); if (sig === update.sig) return; update.sig = sig;
  if (!box.open) return;
  if (shown?.draft) { const b = $('s-create'); if (b) b.disabled = busy(); }
  else if (shown) { if (shown.update && installed(shown.id) && !installed(shown.id).update && j?.action === 'update' && j.state === 'done') shown.update = null; actions(); } else if (apps) list(true);
}

/* ---- all apps -------------------------------------------------------------------------------- */
function list(keep) {
  shown = null; back.hidden = true; title.textContent = S.store; find.hidden = false; plus.hidden = !status.own; tabs.hidden = false;
  const top = keep ? body.scrollTop : list.top || 0; list.top = 0;
  if (!apps) return message(S.load);
  const at = keep && tabs.contains(document.activeElement) ? [...tabs.children].indexOf(document.activeElement) : -1;
  if (tab === REST && !status.manage) tab = '';
  tabs.replaceChildren();
  const count = {}; for (const a of apps) count[a.category] = (count[a.category] || 0) + 1;
  for (const [key, name] of [['', S.all], [MINE, `${S.mine} (${status.apps.length})`], ...(status.manage ? [[REST, `${S.others} (${status.others.length})`]] : []), ...Object.keys(count).sort((a, b) => count[b] - count[a]).map(c => [c, S.cat[c] || c])])
    { const b = button(name, '', tabs, () => { tab = key; find.value = ''; list(); }); b.setAttribute('aria-pressed', tab === key); }
  if (at >= 0) tabs.children[at]?.focus();
  grid(); body.scrollTop = top;
}
function grid() {
  for (const b of tabs.children) b.setAttribute('aria-pressed', b === tabs.children[0] ? tab === '' : b.getAttribute('aria-pressed') === 'true' && tab !== '');
  const words = find.value.toLowerCase().split(/\s+/).filter(Boolean);
  const mine = status.apps.map(entry);
  const all = tab === MINE ? mine : tab === REST ? others() : words.length ? [...apps, ...mine.filter(m => m.own)] : apps;
  const hits = all.filter(a => (!tab || tab === MINE || tab === REST || a.category === tab) && words.every(w => (a.title + ' ' + a.tagline).toLowerCase().includes(w)));
  if (tab === MINE) hits.sort((a, b) => !!installed(b.id)?.update - !!installed(a.id)?.update);
  if (words.length) hits.sort((a, b) => b.title.toLowerCase().includes(words[0]) - a.title.toLowerCase().includes(words[0]));
  const focused = body.contains(document.activeElement) ? document.activeElement.dataset.id : null;
  if (!hits.length) return message(tab === MINE ? S.noneMine : tab === REST && !words.length ? S.noneOthers : offline || S.none);
  const ul = el('ul'); ul.id = 's-grid';
  for (const a of hits) {
    const b = button('', '', el('li', '', ul), () => { list.top = body.scrollTop; app(a); }), mine = installed(a.id); b.dataset.id = a.id;
    icon(a, b); const d = el('div', '', b); el('b', '', d).textContent = a.title; el('p', '', d).textContent = a.fits ? a.tagline : S.arch;
    if (mine) el('span', 'tag ' + (mine.update ? 'fresh' : mine.state), b).textContent = mine.update ? S.fresh : S[mine.state];
  }
  body.replaceChildren(ul); if (focused) ul.querySelector(`[data-id="${CSS.escape(focused)}"]`)?.focus();
}

/* ---- one app --------------------------------------------------------------------------------- */
async function app(a) {
  shown = a; form = {}; back.hidden = false; find.hidden = plus.hidden = true; tabs.hidden = true; title.textContent = ''; message(S.load); back.focus();
  let d;
  if (a.own) d = {...a, broken: true, ports: [], folders: [], env: [], risks: [], busy: [], screens: [], developer: a.container ? a.project && S.stack(a.project) : S.ownTag};
  else try { d = await api('app?lang=' + lang + '&id=' + encodeURIComponent(a.id)); }
  catch (e) { if (shown !== a) return; if (!installed(a.id)) return message(say(e)); d = {...a, broken: true, ports: [], folders: [], env: [], risks: [], busy: [], screens: []}; }  // it can still be stopped or removed
  if (shown !== a) return;
  shown = d; body.scrollTop = 0;
  const w = el('div'); w.id = 's-app'; body.replaceChildren(w);
  const top = el('div', '', w); top.id = 's-top'; icon(d, top);
  const t = el('div', '', top); el('h2', '', t).textContent = d.title; el('p', '', t).textContent = d.tagline;
  el('p', '', t).textContent = [d.developer, d.version].filter(Boolean).join(' · ');
  el('div', '', top).id = 's-act';
  if (d.risks.length) {
    const r = el('div', 'box risk', w); el('b', '', r).textContent = S.risk; riskList(d.risks, r);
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
  if (!mine && d.own) return list();  // just removed
  bar.replaceChildren(); $('s-form').hidden = !!mine;
  if (!mine) { const b = button(S.install, 'go', bar, install); b.disabled = busy() || !d.fits || d.broken; if (!d.fits) el('span', 'tag stopped', bar).textContent = S.arch; if (had) b.focus(); return; }
  el('span', 'tag ' + mine.state, bar).textContent = S[mine.state];
  const u = address(mine); if (u && mine.state === 'running') { const a = el('a', 'b go', bar); link(a, u); a.textContent = S.open; }
  if (d.update) { const b = button(S.update, 'go', bar, upgrade); b.disabled = busy() || !d.fits; el('span', 'tag', bar).textContent = versions(d.update); }
  const act = (what, text) => { const b = button(text, 'line', bar, () => mine.container ? ask({title: `${mine.title}: ${text}${what === 'start' ? '' : '?'}`, text: {stop: S.stopAsk, remove: S.goneAsk}[what], go: what === 'remove' ? S.goneFor : text, must: what !== 'start', calm: what === 'remove'}, what, {name: mine.name, container: mine.container}) : what === 'remove' ? ask({title: `${mine.title}: ${S.remove}?`, text: S.removeAsk, go: S.remove, must: true}, what, {name: mine.name}) : ask({title: mine.title, go: text}, what, {name: mine.name})); b.disabled = busy(); };
  if (mine.state === 'stopped' || mine.state === 'unknown') act('start', S.start); if (mine.state !== 'stopped') act('stop', S.stop); act('remove', S.remove);
}
function riskList(risks, parent) { const ul = el('ul', '', parent); for (const [code, detail] of risks) el('li', '', ul).textContent = (S.risks[code] || code) + (detail ? ': ' + mask(detail) : ''); }
function install() {
  const d = shown; ask({title: `${d.title}: ${S.install}`, text: d.risks.length ? S.riskAsk : '', go: S.install, must: d.risks.length > 0}, 'install', {id: d.id, hash: d.hash, ...form});
}

const versions = u => u.from && u.to && u.from !== u.to ? `${u.from} → ${u.to}` : '';
function upgrade() {
  const d = shown, u = d.update, more = [];
  if (u.risks.length) more.push([S.newRisk, u.risks.map(([code, detail]) => (S.risks[code] || code) + (detail ? ': ' + detail : ''))]);
  if (u.lost.length) more.push([S.lost, u.lost.map(([kind, value]) => `${S.lostKind[kind]}: ${mask(value)}`)]);
  ask({title: `${d.title}: ${S.update}`, text: S.updateAsk, more, go: S.update, must: true}, 'update', {name: installed(d.id).name, hash: d.hash});
}

/* ---- a container of your own -------------------------------------------------------------------
   What's typed stays in `draft` until the container runs, so a typo doesn't cost the whole form. */
function create() {
  draft ??= {mode: 'form', title: '', image: '', compose: '', ports: [{}], folders: [{}], env: [{}]}; const D = draft;
  shown = {draft: true}; back.hidden = false; find.hidden = plus.hidden = tabs.hidden = true; title.textContent = S.own; body.scrollTop = 0;
  const w = el('form'); w.id = 's-app'; w.noValidate = true; body.replaceChildren(w); let id = 0;
  const input = (o, key, label, parent, hint) => {
    const i = el('input', '', parent); i.value = o[key] || ''; i.placeholder = hint || ''; i.autocomplete = 'off'; i.spellcheck = false; i.setAttribute('autocapitalize', 'off');
    if (label) i.setAttribute('aria-label', label); i.oninput = () => { o[key] = i.value; }; return i;
  };
  const row = (key, label, parent, hint) => { const r = el('div', 'row', parent), l = el('label', '', r), i = input(D, key, '', r, hint); l.textContent = label; l.htmlFor = i.id = 's-o' + id++; return i; };
  const sw = el('div', 'switch', w), pages = {};
  for (const [key, name] of [['form', S.byForm], ['file', S.byFile]]) { const b = button(name, '', sw, () => { D.mode = key; mode(); }); b.dataset.key = key; }
  const first = row('title', S.name, w); first.maxLength = 60;
  const f = pages.form = el('div', '', w), c = pages.file = el('div', '', w);
  row('image', S.image, f, S.imageHint);
  const many = (key, name, cells, note) => {
    el('h3', '', f).textContent = name; if (note) el('p', 'note', f).textContent = note; const all = el('div', '', f);
    const draw = at => {
      all.replaceChildren();
      D[key].forEach((o, n) => { const r = el('div', 'many ' + key, all); cells(o, r); const b = button('×', '', r, () => { D[key].splice(n, 1); draw(); }); b.title = S.drop; b.setAttribute('aria-label', S.drop); });
      const more = button('+ ' + S.add, 'line', all, () => { D[key].push({}); draw(D[key].length - 1); }); more.setAttribute('aria-label', `${name}: ${S.add}`);
      if (at >= 0) all.children[at].querySelector('input').focus();
    };
    draw();
  };
  many('ports', S.ports, (o, r) => {
    const a = input(o, 'port', S.outsidePort, r, S.outside); a.inputMode = 'numeric'; el('i', '', r).textContent = '→'; const b = input(o, 'target', S.insidePort, r, S.inside); b.inputMode = 'numeric';
    const s = el('select', '', r); s.setAttribute('aria-label', S.proto); for (const p of ['tcp', 'udp']) { const v = el('option', '', s); v.value = p; v.textContent = p.toUpperCase(); } s.value = o.proto || 'tcp'; s.onchange = () => { o.proto = s.value; };
  });
  many('folders', S.folders, (o, r) => { input(o, 'path', S.outsideFolder, r, `${S.outside} (${S.auto})`); el('i', '', r).textContent = '→'; input(o, 'target', S.insideFolder, r, S.inside); }, `${S.folderHint} ${status.folder}/AppData.`);
  many('env', S.env1, (o, r) => { input(o, 'name', S.key, r, S.key); el('i', '', r).textContent = '='; input(o, 'value', S.value, r, S.value); });
  const t = el('textarea', '', c); t.value = D.compose; t.spellcheck = false; t.setAttribute('autocapitalize', 'off'); t.setAttribute('aria-label', S.byFile); t.placeholder = 'services:\n  web:\n    image: nginx:latest\n    ports: ["8088:80"]\n    volumes: ["./html:/usr/share/nginx/html"]'; t.oninput = () => { D.compose = t.value; };
  el('p', 'note', c).textContent = S.fileHint(status.folder);
  const foot = el('div', '', w); foot.id = 's-foot'; const go = el('button', 'go', foot); go.id = 's-create'; go.textContent = S.create; go.disabled = busy();
  const mode = () => { for (const k in pages) pages[k].hidden = k !== D.mode; for (const b of sw.children) b.setAttribute('aria-pressed', b.dataset.key === D.mode); };
  mode(); first.focus();
  w.onsubmit = e => {
    e.preventDefault(); if (busy()) return; const full = rows => rows.filter(o => Object.entries(o).some(([k, v]) => k !== 'proto' && v));
    const what = D.mode === 'file' ? {compose: D.compose} : {form: {image: D.image, ports: full(D.ports), folders: full(D.folders), env: full(D.env)}};
    D.after = status.job?.n || 0;
    ask({title: `${D.title || S.own}: ${S.create}`, go: S.create}, 'create', {title: D.title, ...what}, s => { status = s; tab = MINE; list(); });
  };
}

/* ---- password and confirmation ---------------------------------------------------------------
   The password is asked for once per visit and only kept in memory: reloading the page forgets it. */
const dlg = el('dialog', '', document.body); dlg.id = 'ask';
dlg.addEventListener('keydown', e => { if (e.key === 'Escape') e.stopPropagation(); });
function ask(q, what, data, then) {
  dlg.replaceChildren(); const f = el('form', '', dlg); let pw = null, sending = false;
  el('h2', '', f).textContent = q.title; if (q.text) el('p', '', f).textContent = q.text;
  for (const [name, items] of q.more || []) { el('b', '', f).textContent = name; const ul = el('ul', '', f); for (const i of items) el('li', '', ul).textContent = i; }
  const need = () => { if (pw) return; const l = el('label', ''); l.textContent = S.pw; pw = el('input', '', l); pw.type = 'password'; pw.autocomplete = 'current-password'; pw.required = true; bad.before(l); };
  const bad = el('p', 'bad', f); bad.setAttribute('role', 'alert'); bad.hidden = true;
  const foot = el('footer', '', f), no = button(S.cancel, '', foot, () => dlg.close()); const go = el('button', 'go', foot); go.textContent = q.go;
  if (!password) need();
  const send = async () => {
    if (sending) return; sending = go.disabled = true; const p = pw ? pw.value : password;
    try { const s = await api(what, {...data, password: p}); password = p; dlg.close(); hiddenJob = 0; then?.(s); update(s); poll(); }
    catch (e) {
      if (e.error === 'risks') {  // nothing has happened yet: show what it asks for, then send exactly that back
        password = p; data = {...data, accept: e.risks}; pw?.parentNode.remove(); pw = null; bad.hidden = true;
        f.querySelector('.box')?.remove(); const r = el('div', 'box risk'); el('b', '', r).textContent = S.ownRisk; riskList(e.risks, r); bad.before(r);
        go.textContent = S.anyway; if (!dlg.open) dlg.showModal(); no.focus(); sending = go.disabled = false; return;
      }
      if (e.error === 'password') { password = ''; need(); pw.value = ''; } else if (e.error !== 'wait' && e.error !== 'net') password = p;  // past the check, so it was right
      bad.textContent = say(e); bad.hidden = false; if (!dlg.open) dlg.showModal(); (pw || go).focus();
    }
    sending = go.disabled = false;
  };
  f.onsubmit = e => { e.preventDefault(); send(); };
  if (password && !q.must) return send();
  dlg.showModal(); (pw || (q.calm ? no : go)).focus();
}

/* ---- from the map -----------------------------------------------------------------------------
   The details of a box on the map get a button that leads here, if its container can be managed. */
let asked = 0;
const managed = n => {
  if (n.kind !== 'container' || !n.id.startsWith('ctr:') || !status.host || by[n.parent]?.ip !== status.host) return null;  // another machine's Docker
  const name = n.id.split(':').pop(), mine = status.apps.find(a => a.containers?.includes(name));
  return mine ? entry(mine) : others().find(c => c.name === name);
};
const details = info;
info = n => {
  details(n); const m = managed(n), old = Date.now() - asked > 9000;
  if (m) { const b = button(S.manage, 'b', $('info'), () => { $('info').hidden = true; openBox(m); }); b.id = 's-manage'; }
  if (old) { asked = Date.now(); poll().then(() => { if (open === n && !$('info').hidden && !!managed(n) !== !!m) info(n); }); }
};
poll();
})();
