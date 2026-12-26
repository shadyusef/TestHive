// TestHive manual web steps: one browser that stays open between commands, so a case is run action by action like a person does.
// Run through scripts/step-web.sh. "start <run folder> [options]" opens the browser in the background; "send <TC-ID> <action> ..." does
// one action, keeps a screenshot and says what the page shows. The browser listens on this PC only, with a random key kept in
// reports/manual/.web-session.json, and closes by itself after 30 minutes without an action.
// Passwords and tokens are given by name (DATA-001.secret): their values are never printed or logged, and are covered in screenshots.
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const SESSION = path.join('reports', 'manual', '.web-session.json');
const IDLE = 30 * 60 * 1000;
const [mode, ...args] = process.argv.slice(2);
const stop = m => { console.log(m); process.exit(1); };
const session = () => { try { return JSON.parse(fs.readFileSync(SESSION, 'utf8')); } catch { return null; } };

function ask(s, body, timeout = 90000) {
  return new Promise((ok, no) => {
    const r = http.request({ host: '127.0.0.1', port: s.port, method: 'POST', headers: { 'x-key': s.key }, timeout }, a => {
      let t = ''; a.on('data', d => t += d).on('end', () => { try { ok(JSON.parse(t)); } catch { no(new Error('the browser gave no answer')); } });
    });
    r.on('error', no).on('timeout', () => r.destroy(new Error('the action took too long'))); r.end(JSON.stringify(body));
  });
}

if (mode === 'send') {
  const [tc, ...cmd] = args, s = session();
  if (!s) stop(`No browser is open. Start the case first: step-web.sh <MODULE> ${tc} start`);
  if (s.tc !== tc) stop(`The open browser runs ${s.tc}, not ${tc}. Start ${tc} first.`);
  try {
    const r = await ask(s, cmd);
    console.log(r.text); process.exit(r.ok ? 0 : 1);
  } catch (e) {
    if (cmd[0] === 'stop' || e.code === 'ECONNREFUSED') fs.rmSync(SESSION, { force: true });
    stop(e.code === 'ECONNREFUSED' ? 'The browser is closed (it closes after 30 minutes without an action). Start the case again.' : `Failed: ${e.message}`);
  }
} else if (mode === 'start') {
  const old = session();
  if (old) { await ask(old, ['stop'], 10000).then(() => console.log(`Closed the browser of ${old.tc}`)).catch(() => {}); fs.rmSync(SESSION, { force: true }); }
  const log = path.join(args[0], 'browser.log'), fd = fs.openSync(log, 'w');
  const p = spawn(process.execPath, [fileURLToPath(import.meta.url), 'serve', ...args], { detached: true, stdio: ['ignore', fd, fd], windowsHide: true });
  let gone = false; p.on('exit', () => { gone = true; }); p.unref();
  for (let i = 0; i < 300 && !session() && !gone; i++) await new Promise(r => setTimeout(r, 100));
  if (!session()) stop(`Could not start the browser: ${fs.readFileSync(log, 'utf8').trim().split('\n')[0] || 'no answer'}`);
  console.log(`Browser open for ${session().tc}. Evidence: ${args[0]}\nNext: open </path>, then look`);
  process.exit(0);
} else if (mode === 'serve') await serve(args[0], args.slice(1));
else stop('Run it through scripts/step-web.sh');

async function serve(dir, opts) {
  const { chromium, selectors } = await import('@playwright/test');
  const run = JSON.parse(fs.readFileSync(path.join(dir, 'run.json'), 'utf8'));
  const base = process.env.BASE_URL, home = new URL(base).origin;
  const opt = n => opts.includes(n) ? opts[opts.indexOf(n) + 1] : undefined;
  const size = t => { const m = /^(\d{3,4})x(\d{3,4})$/.exec(t || ''); if (!m) throw new Error('size: 390x844'); return { width: +m[1], height: +m[2] }; };
  const small = opts.includes('--mobile');
  selectors.setTestIdAttribute(process.env.TEST_ID_ATTRIBUTE || 'data-testid');
  const channel = process.env.TH_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium');
  const browser = await chromium.launch(channel === 'chromium' ? {} : { channel });
  const ctx = await browser.newContext({ viewport: opt('--viewport') ? size(opt('--viewport')) : small ? { width: 390, height: 844 } : { width: 1280, height: 900 },
    ...(small ? { isMobile: true, hasTouch: true } : {}), ...(opt('--lang') ? { locale: opt('--lang') } : {}) });
  let page = null, notes = [], dialog = 'dismiss', count = 0, covered = [];
  const secrets = new Set(Object.entries(process.env).filter(([k, v]) => /^TEST_/.test(k) && /PASSWORD|TOKEN|SECRET|KEY/.test(k) && v && v.length >= 4).map(([, v]) => v));
  const hide = t => { t = String(t ?? ''); for (const v of secrets) t = t.split(v).join('***').split(encodeURIComponent(v)).join('***'); return t.replace(/([?&#][^=&#]*(?:token|password|secret|code|key|session)[^=&#]*=)[^&#\s]+/gi, '$1***'); };
  ctx.on('page', p => {  // a new tab becomes the page the next action uses, as a person would follow it
    page = p;
    p.on('dialog', async d => { notes.push(`browser question (${d.type()}): "${d.message()}", ${dialog === 'accept' ? 'accepted' : 'dismissed'}`); await (dialog === 'accept' ? d.accept() : d.dismiss()).catch(() => {}); dialog = 'dismiss'; });
    p.on('pageerror', e => notes.push(`page error: ${e.message.split('\n')[0]}`));
    p.on('response', r => { if (r.status() >= 500) notes.push(`the server answered ${r.status()} to ${r.request().method()} ${r.url().split('?')[0]}`); });
    p.on('close', () => { if (page === p) page = ctx.pages().filter(x => x !== p).at(-1) || null; });
  });
  await ctx.newPage();

  function value(t) {  // [value, is it a secret, how it is shown]
    const setting = n => { const v = process.env[n]; if (!v) throw new Error(`${n} is not set in this environment: a person adds it`); return v; };
    let m = /^(DATA-\d{3,})\.([a-z][a-z0-9_]*)$/.exec(t);
    if (m && m[2] === 'secret') { const v = setting(run.secrets[m[1]] || `the Secret of ${m[1]}`); secrets.add(v); return [v, true, t]; }
    if (m) { const v = run.data[m[1]]?.[m[2]]; if (v === undefined) throw new Error(`${t} is not in this environment's data file`); return [v, false, `${t} (${v})`]; }
    if (/^TEST_[A-Z0-9_]+$/.test(t)) return [setting(t), /PASSWORD|TOKEN|SECRET|KEY/.test(t), t];
    return [t, false, `"${t}"`];
  }
  function find(t) {
    if (!t) throw new Error('a target is needed: testid=, label=, role=button:Name, text=, placeholder= or css=');
    const n = /#(\d+)$/.exec(t); if (n) t = t.slice(0, n.index);
    const m = /^(testid|label|role|text|placeholder|css)=(.+)$/s.exec(t); if (!m) throw new Error(`"${t}": name it with testid=, label=, role=button:Name, text=, placeholder= or css=`);
    const [r, ...name] = m[2].split(':');
    const l = { testid: () => page.getByTestId(m[2]), label: () => page.getByLabel(m[2]), text: () => page.getByText(m[2]), placeholder: () => page.getByPlaceholder(m[2]),
      css: () => page.locator(m[2]), role: () => page.getByRole(r, name.length ? { name: name.join(':') } : {}) }[m[1]]();
    return n ? l.nth(+n[1] - 1) : l;
  }
  const messages = () => page.evaluate(() => {
    const out = new Set();
    for (const e of document.querySelectorAll('input, select, textarea')) if (e.matches(':user-invalid') && e.validationMessage && !e.form?.noValidate) out.add(`(browser) ${e.name || e.id}: ${e.validationMessage}`);
    for (const e of document.querySelectorAll('[role=alert], [role=status], [role=alertdialog], .error, .errors, .invalid-feedback, .toast, .success, [aria-live]')) if (e.offsetParent !== null && e.innerText.trim()) out.add(e.innerText.trim().slice(0, 300));
    return [...out];
  }).catch(() => []);
  const look = () => page.evaluate(attr => {
    const shown = e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden', lines = [];
    for (const e of document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=link], [role=tab], [role=checkbox], [role=menuitem], [contenteditable=true]')) {
      if (!shown(e)) continue;
      const id = e.getAttribute(attr), label = (e.labels?.[0]?.innerText || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' '), text = (e.innerText || (/submit|button/.test(e.type) ? e.value : '') || '').trim().replace(/\s+/g, ' ').slice(0, 60);
      const field = /^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName) && !/submit|button/.test(e.type), role = e.getAttribute('role') || (e.tagName === 'A' ? 'link' : 'button');
      const name = id ? `testid=${id}` : field ? (label ? `label=${label}` : e.placeholder ? `placeholder=${e.placeholder}` : e.id ? `css=#${CSS.escape(e.id)}` : e.name ? `css=[name="${e.name}"]` : '') : `role=${role}:${text || label}`;
      const state = [e.disabled && 'disabled', e.required && 'required', e.checked && 'checked', field && e.type !== 'password' && !/checkbox|radio/.test(e.type) && e.value && `value "${e.tagName === 'SELECT' ? e.selectedOptions[0]?.text : e.value}"`, e.type === 'password' && e.value && 'filled'].filter(Boolean);
      lines.push(`  ${name || '(no name)'}  ${field ? e.type : role}${text && !field ? ` "${text}"` : label ? ` "${label}"` : ''}${state.length ? ` [${state.join(', ')}]` : ''}`);
      if (lines.length >= 80) { lines.push('  ... (first 80)'); break; }
    }
    return { title: document.title, lang: document.documentElement.lang, dir: getComputedStyle(document.documentElement).direction, frames: document.querySelectorAll('iframe').length, text: document.body.innerText.replace(/\n{2,}/g, '\n').slice(0, 3000), lines };
  }, process.env.TEST_ID_ATTRIBUTE || 'data-testid');

  async function act(cmd) {
    const at = cmd.indexOf('--step'), step = at >= 0 ? Number(cmd[at + 1]) || null : null;
    const [action, a, ...more] = at >= 0 ? cmd.filter((_, i) => i !== at && i !== at + 1) : cmd, b = more.join(' ');
    if (!page) await ctx.newPage();
    let said = `${action} ${a ?? ''} ${b}`.trim(), extra = '', failed = '';
    notes = [];
    try {
      if (action === 'open') {
        const u = new URL(a || '/', base); if (u.origin !== home) throw new Error(`only pages of ${home} are opened`);
        const r = await page.goto(u.href, { waitUntil: 'load', timeout: 45000 }); if (r && r.status() >= 400) notes.push(`the page answered ${r.status()}`);
      } else if (action === 'click') await find(a).click({ timeout: 10000 });
      else if (action === 'fill') {
        const [v, secret, shown] = value(b), l = find(a); said = `fill ${a} with ${shown}`;
        if (secret) covered.push(l);
        await l.fill(v, { timeout: 10000 });
      } else if (action === 'select') { const [v, , shown] = value(b); said = `select ${shown} in ${a}`; await find(a).selectOption({ label: v }, { timeout: 10000 }); }
      else if (action === 'check') await find(a).check({ timeout: 10000 });
      else if (action === 'uncheck') await find(a).uncheck({ timeout: 10000 });
      else if (action === 'press') await page.keyboard.press(a);
      else if (action === 'upload') {
        const f = path.resolve(b), top = path.resolve('.') + path.sep;
        if (!f.startsWith(top) || path.basename(f).startsWith('.') || !fs.statSync(f).isFile()) throw new Error('upload: a file inside the project');
        await find(a).setInputFiles(f, { timeout: 10000 });
      } else if (action === 'read') extra = `Text: ${await find(a).innerText({ timeout: 10000 }).then(async t => t || await find(a).inputValue().catch(() => ''))}`;
      else if (action === 'wait') await find(a).waitFor({ state: 'visible', timeout: Math.min(Number(b) || 15, 60) * 1000 });
      else if (action === 'look') { const p = await look(); extra = `Title: ${p.title}\nLanguage: ${p.lang || '?'}, direction: ${p.dir}${p.frames ? `, ${p.frames} embedded frames (not listed)` : ''}\nText:\n${p.text}\nFields, buttons and links:\n${p.lines.join('\n') || '  none'}`; }
      else if (action === 'back') await page.goBack({ waitUntil: 'load' });
      else if (action === 'reload') await page.reload({ waitUntil: 'load' });
      else if (action === 'viewport') await page.setViewportSize(size(a));
      else if (action === 'offline' || action === 'online') await ctx.setOffline(action === 'offline');
      else if (action === 'dialog') { if (!/^(accept|dismiss)$/.test(a)) throw new Error('dialog accept|dismiss'); dialog = a; return { ok: true, text: `The next browser question will be ${a}ed` }; }
      else if (action !== 'snap') return { ok: false, text: `Unknown action: ${action}` };
    } catch (e) { failed = hide(e.message.replace(/\u001b\[\d+m/g, '').split('\n').filter(x => x.trim()).slice(0, 4).join(' | ')); }
    if (!page) await ctx.newPage();
    await page.waitForLoadState('load', { timeout: 15000 }).catch(() => {}); await page.waitForTimeout(500);  // let the page answer the action
    const file = `${String(++count).padStart(2, '0')}-${action}.png`;
    const shot = await page.screenshot({ path: path.join(dir, file), mask: covered.filter(l => l.page() === page) }).then(() => file).catch(() => '');
    const msgs = await messages(), url = hide(page.url());
    const seen = [failed && `DID NOT WORK: ${failed}`, `Page: ${url}`, msgs.length && `Messages: ${msgs.map(m => `"${m}"`).join('; ')}`, notes.length && `Notes: ${notes.join('; ')}`].filter(Boolean).map(hide);
    fs.appendFileSync(path.join(dir, 'steps.jsonl'), JSON.stringify({ at: new Date().toISOString().replace(/\.\d+Z/, 'Z'), step, action: hide(said), result: seen.join(' · ').slice(0, 1000), file: shot }) + '\n');
    return { ok: !failed, text: [...seen, hide(extra), shot ? `Evidence: ${dir}/${shot}` : 'No screenshot could be taken'].filter(Boolean).join('\n') };
  }

  const key = crypto.randomBytes(24).toString('hex');
  const same = k => typeof k === 'string' && k.length === key.length && crypto.timingSafeEqual(Buffer.from(k), Buffer.from(key));
  const end = async () => { fs.rmSync(SESSION, { force: true }); await browser.close().catch(() => {});
    const log = path.join(dir, 'browser.log'); try { if (!fs.statSync(log).size) fs.rmSync(log); } catch { /* still open on Windows: an empty log does no harm */ }
    process.exit(0); };
  let idle = setTimeout(end, IDLE), queue = Promise.resolve();
  const server = http.createServer((q, s) => {
    if (q.method !== 'POST' || !same(q.headers['x-key'])) { s.writeHead(403).end(); return; }
    let t = ''; q.on('data', d => t += d).on('end', () => {
      queue = queue.then(async () => {  // one action at a time
        clearTimeout(idle); idle = setTimeout(end, IDLE);
        let cmd; try { cmd = JSON.parse(t); } catch { s.end('{}'); return; }
        if (cmd[0] === 'stop') { s.end(JSON.stringify({ ok: true, text: `Closed. ${count} screenshots in ${dir}` }), end); return; }
        s.end(JSON.stringify(await act(cmd).catch(e => ({ ok: false, text: hide(`DID NOT WORK: ${e.message.split('\n')[0]}`) }))));
      });
    });
  });
  server.listen(0, '127.0.0.1', () => fs.writeFileSync(SESSION, JSON.stringify({ port: server.address().port, key, tc: run.id }), { mode: 0o600 }));
}
