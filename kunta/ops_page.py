"""The operations dashboard page: one self-contained HTML file with the snapshot inlined (PLAN.md §25).

No external assets, so it opens from R2, from a downloaded Actions artifact or straight from disk.
The page draws everything from the inlined JSON with textContent-safe escaping: titles of pull
requests, issues and commits are other people's text.
"""

from __future__ import annotations

import json
from typing import Any

_CSS = r"""
:root{color-scheme:light dark;--bg:#f6f7f9;--card:#fff;--ink:#14171c;--mute:#5c6470;--line:#e2e5ea;
--ok:#0f7b45;--okb:#e3f4ea;--warn:#9a5b00;--warnb:#fff2d9;--crit:#b3261e;--critb:#fde4e1;--info:#2952a3;--infob:#e5ecfa;--acc:#1d4ed8}
@media(prefers-color-scheme:dark){:root{--bg:#0f1216;--card:#171b21;--ink:#e8eaee;--mute:#9aa3ae;--line:#2a3039;
--ok:#4cc38a;--okb:#11291d;--warn:#f0b549;--warnb:#2e2410;--crit:#ff8a80;--critb:#3a1714;--info:#8fb3ff;--infob:#16223d;--acc:#8fb3ff}}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--acc)}
header{padding:20px 16px 8px;max-width:1280px;margin:0 auto;display:flex;flex-wrap:wrap;gap:8px 16px;align-items:baseline}
h1{font-size:26px;margin:0;line-height:1.1}
h2{font-size:18px;margin:28px 0 10px}
h3{font-size:15px;margin:16px 0 6px}
main{max-width:1280px;margin:0 auto;padding:0 16px 40px}
.meta{color:var(--mute);font-size:14px}
.pill{display:inline-block;border-radius:99px;padding:1px 10px;font-size:13px;font-weight:600;white-space:nowrap}
.critical,.failure,.timed_out,.startup_failure{background:var(--critb);color:var(--crit)}
.warning,.cancelled{background:var(--warnb);color:var(--warn)}
.info,.in_progress,.queued,.skipped,.neutral{background:var(--infob);color:var(--info)}
.ok,.success{background:var(--okb);color:var(--ok)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:12px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;border-top:4px solid var(--line)}
.tile.t-ok{border-top-color:var(--ok)}.tile.t-warning{border-top-color:var(--warn)}.tile.t-critical{border-top-color:var(--crit)}.tile.t-info{border-top-color:var(--info)}
.tile .k{color:var(--mute);font-size:13px}.tile .v{font-size:24px;font-weight:700;line-height:1.2;margin:2px 0}.tile .s{font-size:13px;color:var(--mute)}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:10px}
.risks{list-style:none;margin:0;padding:0}
.risks li{display:grid;grid-template-columns:86px 1fr;gap:4px 12px;padding:10px 0;border-bottom:1px solid var(--line)}
.risks li:last-child{border:0}
.risks .t{font-weight:600}.risks .d{grid-column:2;color:var(--mute);font-size:14px;overflow-wrap:anywhere}
.area{color:var(--mute);font-weight:400;font-size:13px;margin-left:6px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600;color:var(--mute);font-size:13px;white-space:nowrap}
th[data-k]{cursor:pointer}th[data-k]:hover{color:var(--ink)}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr.bad td{background:var(--critb)}tr.meh td{background:var(--warnb)}
.dots{display:flex;gap:3px}.dot{width:12px;height:12px;border-radius:3px;display:inline-block}
.dot.success{background:var(--ok)}.dot.failure,.dot.timed_out,.dot.startup_failure{background:var(--crit)}
.dot.cancelled{background:var(--warn)}.dot.skipped,.dot.neutral,.dot.null,.dot.in_progress,.dot.queued{background:var(--line)}
.bar{height:10px;background:var(--line);border-radius:5px;overflow:hidden;margin:4px 0 2px}.bar i{display:block;height:100%;background:var(--acc)}
.bar i.w{background:var(--warn)}.bar i.c{background:var(--crit)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:10px}
input[type=search]{font:inherit;font-size:16px;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);width:min(100%,320px)}
.controls{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin-bottom:8px}
.controls label{font-size:14px;color:var(--mute)}
.banner{max-width:1280px;margin:8px auto 0;padding:10px 14px;border-radius:8px}
.mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:13px}
nav{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:14px;max-width:1280px;margin:0 auto;padding:4px 16px 0}
details summary{cursor:pointer;color:var(--mute);font-size:14px}
@media(max-width:600px){.risks li{grid-template-columns:1fr}.risks .d{grid-column:1}}
"""

_JS = r"""
{
const S = JSON.parse(document.getElementById('status').textContent);
const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const href = (u) => /^https:\/\//.test(u || '') ? esc(u) : null;
const link = (u, text) => href(u) ? `<a href="${href(u)}">${esc(text)}</a>` : esc(text);
const sec = (n) => (S.sections[n] || {});
const D = (n) => sec(n).data;
const nowMs = Date.now();
const ago = (s) => { if (!s) return '–'; const t = Date.parse(s.length === 10 ? s + 'T00:00:00Z' : s); if (isNaN(t)) return esc(s);
  const m = (nowMs - t) / 60000; if (m < 0) return 'in ' + fmtDur(-m); return fmtDur(m) + ' ago'; };
const days = (s) => { if (!s) return null; const t = Date.parse(s.length === 10 ? s + 'T00:00:00Z' : s); return isNaN(t) ? null : (nowMs - t) / 864e5; };
const fmtDur = (m) => m < 90 ? Math.round(m) + ' min' : m < 2880 ? Math.round(m / 60) + ' h' : Math.round(m / 1440) + ' d';
const when = (s) => s ? `<span title="${esc(s)}">${ago(s)}</span>` : '–';
const num = (n) => n == null ? '–' : Number(n).toLocaleString('en-GB');
const bytes = (b) => b == null ? '–' : b >= 1e9 ? (b / 1e9).toFixed(2) + ' GB' : b >= 1e6 ? (b / 1e6).toFixed(1) + ' MB' : b >= 1e3 ? (b / 1e3).toFixed(0) + ' kB' : b + ' B';
const pill = (cls, text) => `<span class="pill ${esc(cls)}">${esc(text)}</span>`;
const concl = (r) => r ? (r.conclusion || r.status || 'unknown') : 'none';
const short = (sha) => sha ? sha.slice(0, 7) : '–';
const commitLink = (sha) => sha ? link(`https://github.com/${S.repo}/commit/${sha}`, short(sha)) : '–';
const err = (n) => sec(n).error ? `<p class="pill critical">Not collected: ${esc(sec(n).error)}</p>` : '';
const table = (cols, rows, cls) => `<div class="scroll"><table class="${cls || ''}"><thead><tr>${cols.map((c) => `<th class="${c.n ? 'n' : ''}">${esc(c.h)}</th>`).join('')}</tr></thead><tbody>${rows.join('') || `<tr><td colspan="${cols.length}" class="meta">Nothing here.</td></tr>`}</tbody></table></div>`;

// Header
const gen = Date.parse(S.generated_at);
$('gen').innerHTML = `Snapshot ${when(S.generated_at)} · ${link(S.site, 'kotihiiri.eu')} · ${link('https://github.com/' + S.repo, 'GitHub')}` +
  (S.run_url ? ` · ${link(S.run_url, 'collector run')}` : '') + ` · main at ${commitLink(S.head)}`;
const ageH = (nowMs - gen) / 36e5;
if (ageH > 14) { const b = $('stale'); b.hidden = false; b.className = 'banner warning'; b.textContent = `This snapshot is ${Math.round(ageH)} hours old: the ops workflow may have stopped. Numbers below are as of ${S.generated_at}.`; }

const R = S.risks || [];
const cnt = (l) => R.filter((r) => r.level === l).length;
const overall = cnt('critical') ? 'critical' : cnt('warning') ? 'warning' : 'ok';
$('overall').innerHTML = pill(overall, overall === 'ok' ? 'All clear' : `${cnt('critical')} critical · ${cnt('warning')} warnings`);

// Tiles
const tiles = [];
const tile = (lvl, k, v, s, target) => tiles.push(`<a class="tile t-${lvl}" href="#${target}" style="text-decoration:none;color:inherit"><div class="k">${esc(k)}</div><div class="v">${v}</div><div class="s">${s}</div></a>`);
{
  const w = D('weekly'); const hb = days(S.heartbeat);
  const failed = w ? w.jobs.filter((j) => !['success', 'skipped', null].includes(j.conclusion) && j.rerun?.conclusion !== 'success').length : 0;
  tile(hb == null ? 'info' : hb > 8 ? 'critical' : failed ? 'warning' : 'ok', 'Weekly crawl (GitHub)', S.heartbeat ? ago(S.heartbeat) : '–',
    w ? `${w.jobs.length - failed}/${w.jobs.length} jobs ok · scheduled run ${esc(concl(w.run))}` : 'no run data', 'crawls');
  const L = D('local') || {}; const rec = L.last_run;
  const last = L.last_crawl;
  const ld = days(last);
  tile(ld == null || ld > 8 ? 'critical' : (rec && (rec.failed || []).length) ? 'warning' : 'ok', 'Home crawl', last ? ago(last) : 'never seen',
    `${num(L.municipalities)} places · ${rec ? 'run record' : 'from last commit'}`, 'home');
  const dp = D('deploy') || {};
  const waiting = (dp.data_commits_waiting || []).length + (dp.r2_changed_since_deploy || []).length;
  const pg = (D('workflows') || []).find((w) => w.file === 'pages.yml');
  const pgFail = pg && pg.main && ['failure', 'timed_out'].includes(pg.main.conclusion);
  tile(pgFail ? 'critical' : waiting ? 'warning' : 'ok', 'Deployed', dp.deployed_sha ? short(dp.deployed_sha) : '–',
    `${dp.data_fetched_at ? 'data of ' + ago(dp.data_fetched_at) : ''}${dp.commits_behind != null ? ' · ' + dp.commits_behind + ' commits behind main' : ''}${waiting ? ' · ' + waiting + ' updates waiting' : ''}`, 'deploy');
  const P = D('places') || [];
  const pend = P.reduce((a, p) => a + (p.briefs_pending || 0), 0);
  tile(pend > 300 ? 'warning' : 'ok', 'AI briefs backlog', num(pend), 'meetings without a current brief', 'places');
  const U = D('usage') || {}; const r2 = U.r2 ? Object.values(U.r2).reduce((a, b) => a + b.bytes, 0) : null;
  tile(r2 == null ? 'info' : r2 > 1e10 ? 'critical' : r2 > 8e9 ? 'warning' : 'ok', 'R2 storage', r2 == null ? '–' : bytes(r2), 'of the 10 GB free tier', 'usage');
  const dep = D('deps') || {}; const pv = ((dep.python || {}).vulns || []).length; const nv = ((dep.node || {}).vulns || []).length;
  const out = ((dep.python || {}).outdated || []).length + ((dep.node || {}).outdated || []).length;
  tile(pv + nv ? 'warning' : 'ok', 'Dependencies', `${pv + nv} vulnerable`, `${out} outdated packages`, 'deps');
  const live = D('live') || {}; const down = (live.checks || []).filter((c) => c.status !== 200 && c.path !== '/build.json').length;
  const home = (live.checks || []).find((c) => c.path === '/');
  tile(down ? 'critical' : 'ok', 'Site', down ? `${down} checks failing` : 'Up', home ? `home ${home.ms} ms · TLS ${live.tls_days_left ?? '?'} days left` : '', 'deploy');
}
$('tiles').innerHTML = tiles.join('');

// Risks
$('risks').innerHTML = R.length ? `<ul class="risks">${R.map((r) => `<li><span>${pill(r.level, r.level)}</span><span class="t">${link(r.link, r.title)}<span class="area">${esc(r.area)}</span></span>${r.detail ? `<span class="d">${esc(r.detail)}</span>` : ''}</li>`).join('')}</ul>` : '<p>Nothing needs attention.</p>';

// Crawls
{
  let h = err('weekly');
  const w = D('weekly');
  if (w) {
    h += `<p>Latest weekly run ${link(w.run.url, '#' + w.run.id)} ${pill(concl(w.run), concl(w.run))} started ${when(w.run.started)} (${esc(w.run.event)}), ${w.run.minutes ?? '–'} min. Last data commit (heartbeat) ${when(S.heartbeat)}.</p>` + ((w.later_manual_runs || []).length ? `<p class="meta">Since then, by hand: ${w.later_manual_runs.map((r) => `${link(r.url, concl(r))} ${when(r.started)}`).join(' · ')}</p>` : '');
    h += table([{h: 'Job'}, {h: 'Result'}, {h: 'Minutes', n: 1}, {h: 'Left out'}], w.jobs.map((j) =>
      `<tr class="${['success', 'skipped', null].includes(j.conclusion) || j.rerun?.conclusion === 'success' ? '' : 'bad'}"><td>${link(j.url, j.group)}</td><td>${pill(j.conclusion || j.status, j.conclusion || j.status)}${j.rerun ? ` → rerun ${link(j.rerun.url, j.rerun.conclusion)} ${when(j.rerun.started)}` : ''}</td><td class="n">${j.minutes ?? '–'}${j.minutes > 280 ? ' ⚠' : ''}</td><td>${esc(j.failed.map((f) => f.place + ' (' + f.why + ')').concat(j.out_of_time.map((p) => p + ' (out of time)')).join(', '))}</td></tr>`));
  }
  $('weekly').innerHTML = h;
  const L = D('local') || {}; const rec = L.last_run;
  let l = err('local');
  if (rec) {
    l += `<p>Last run ${pill(rec.exit_code === 0 ? 'ok' : 'warning', rec.mode + (rec.exit_code === 0 ? ' · ok' : ' · exit ' + rec.exit_code))} started ${when(rec.started)}, finished ${when(rec.finished)}${rec.last_crawl_finished && rec.mode !== 'crawl' ? `; last full crawl finished ${when(rec.last_crawl_finished)}` : ''}.</p>`;
    l += table([{h: 'Outcome'}, {h: 'Places'}], [
      ['Crawled and uploaded', rec.ok], ['Left out (alarm, validation, upload)', rec.failed], ['Out of time', rec.out_of_time], ['Briefs written for', rec.briefs]]
      .map(([k, v]) => `<tr class="${k.startsWith('Left') && (v || []).length ? 'meh' : ''}"><td>${esc(k)}</td><td>${esc((v || []).join(', ') || '–')}</td></tr>`));
  } else {
    l += `<p>No run record in R2 yet (scripts/crawl_local.py writes one from this change on). Last home-crawl commit: ${L.last_commit ? `${commitLink(L.last_commit.sha)} ${esc(L.last_commit.message)} ${when(L.last_commit.date)}` : 'none found'}.</p>`;
  }
  l += `<details><summary>${num(L.municipalities)} places crawled from home</summary><p class="mono">${esc((L.places || []).join(', '))}</p></details>`;
  $('home').innerHTML = l;
  const W = D('workflows') || [];
  $('workflows').innerHTML = err('workflows') + table([{h: 'Workflow'}, {h: 'Latest on main'}, {h: 'When'}, {h: 'Min', n: 1}, {h: 'Recent runs (newest first, any branch)'}],
    W.sort((a, b) => (b.main?.started || '').localeCompare(a.main?.started || '')).map((w) => `<tr class="${['failure', 'timed_out'].includes(w.main?.conclusion) ? 'bad' : ''}"><td>${link(w.url, w.name)}<div class="meta mono">${esc(w.file)}</div></td><td>${w.main ? link(w.main.url, concl(w.main)) : '–'}</td><td>${when(w.main?.started)}</td><td class="n">${w.main?.minutes ?? '–'}</td><td><span class="dots">${w.runs.map((r) => `<a class="dot ${esc(r.conclusion || r.status)}" title="${esc((r.conclusion || r.status) + ' · ' + r.branch + ' · ' + r.started + ' · ' + (r.title || ''))}" href="${href(r.url) || '#'}"></a>`).join('')}</span></td></tr>`));
}

// Places
{
  const P = D('places') || [];
  const w = D('weekly'); const failed = {};
  (w ? w.jobs : []).filter((j) => j.rerun?.conclusion !== 'success').forEach((j) => { j.failed.forEach((f) => failed[f.place] = f.why); j.out_of_time.forEach((p) => failed[p] = 'out of time'); });
  const rec = (D('local') || {}).last_run;
  if (rec) { (rec.failed || []).forEach((p) => failed[p] = 'failed at home'); (rec.out_of_time || []).forEach((p) => failed[p] = 'out of time at home'); }
  const cols = [
    {k: 'name', h: 'Place'}, {k: 'kind', h: 'Kind'}, {k: 'crawl_from', h: 'Crawled from'}, {k: 'storage', h: 'Stored'},
    {k: 'meetings', h: 'Meetings', n: 1}, {k: 'latest_meeting', h: 'Latest meeting'}, {k: 'last_change', h: 'Data changed'},
    {k: 'briefs_pending', h: 'Briefs due', n: 1}, {k: 'needs_refetch', h: 'Refetch', n: 1}, {k: 'bytes', h: 'Size', n: 1}, {k: 'status', h: 'Latest crawl'}];
  P.forEach((p) => p.status = failed[p.slug] || (p.present === false ? (S.r2_data || p.storage === 'git' ? 'no data' : 'not fetched') : 'ok'));
  let sortK = 'status', dir = 1;
  const draw = () => {
    const q = $('pq').value.trim().toLowerCase(); const only = $('pbad').checked;
    const rows = P.filter((p) => (!q || (p.name + ' ' + p.slug + ' ' + (p.provider || '') + ' ' + p.adapter).toLowerCase().includes(q)) && (!only || !['ok', 'not fetched'].includes(p.status) || (p.briefs_pending || 0) > 0))
      .sort((a, b) => { const x = a[sortK], y = b[sortK]; if (sortK === 'status') { const r = (v) => v === 'ok' ? 1 : 0; if (r(x) !== r(y)) return (r(x) - r(y)) * dir; return a.name.localeCompare(b.name); }
        if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1; return (typeof x === 'number' ? x - y : String(x).localeCompare(String(y))) * dir; });
    $('ptable').innerHTML = `<div class="scroll"><table><thead><tr>${cols.map((c) => `<th data-k="${c.k}" class="${c.n ? 'n' : ''}">${esc(c.h)}${sortK === c.k ? (dir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')}</tr></thead><tbody>${rows.map((p) => {
      const quiet = days(p.latest_meeting) > 75;
      return `<tr class="${p.status === 'ok' || p.status === 'not fetched' ? '' : p.status === 'no data' ? 'meh' : 'bad'}"><td><a href="${href(S.site ? S.site + (p.kind === 'region' ? 'alueet/' : '') + p.slug + '/' : '') || '#'}">${esc(p.name)}</a><div class="meta mono">${esc(p.adapter)}${p.provider ? ' · ' + esc(p.provider) : ''}</div></td><td>${p.kind === 'region' ? 'county' : 'municipality'}</td><td>${esc(p.crawl_from)}</td><td>${esc(p.storage)}</td><td class="n">${num(p.meetings)}</td><td>${p.latest_meeting ? esc(p.latest_meeting) + (quiet ? ' ⚠' : '') : '–'}</td><td>${when(p.last_change)}</td><td class="n">${num(p.briefs_pending)}</td><td class="n">${num(p.needs_refetch)}</td><td class="n">${bytes(p.bytes)}</td><td>${pill(p.status === 'ok' ? 'ok' : p.status === 'not fetched' ? 'info' : p.status === 'no data' ? 'warning' : 'critical', p.status)}</td></tr>`; }).join('')}</tbody></table></div><p class="meta">${rows.length} of ${P.length} places. “Data changed” is the last commit for data in git, the newest upload for data in R2.</p>`;
    document.querySelectorAll('#ptable th[data-k]').forEach((th) => th.addEventListener('click', () => { const k = th.dataset.k; dir = sortK === k ? -dir : (cols.find((c) => c.k === k).n || k === 'last_change' || k === 'latest_meeting' ? -1 : 1); sortK = k; draw(); }));
  };
  $('places').innerHTML = err('places') + `<div class="controls"><input type="search" id="pq" placeholder="Filter places, adapters, providers"><label><input type="checkbox" id="pbad"> Only places needing work</label></div><div id="ptable"></div>`;
  $('pq').addEventListener('input', draw); $('pbad').addEventListener('change', draw); draw();
}

// Deploy and site
{
  const dp = D('deploy') || {}; const live = D('live') || {};
  let h = err('deploy') + err('live');
  h += `<p>Live build ${commitLink(dp.deployed_sha)} ${dp.from_build_json ? '(from /build.json)' : '(from the last successful pages.yml run; /build.json not deployed yet)'}, data fetched ${when(dp.data_fetched_at)}${dp.built_at ? `, built ${when(dp.built_at)}` : ''}. Main is ${dp.commits_behind ?? '?'} commits ahead.</p>`;
  const wait = dp.data_commits_waiting || [];
  h += `<h3>Data commits on main, not live yet (${wait.length})</h3>` + (wait.length ? table([{h: 'Commit'}, {h: 'When'}, {h: 'Message'}], wait.slice(0, 30).map((c) => `<tr><td>${commitLink(c.sha)}</td><td>${when(c.date)}</td><td>${esc(c.message)}</td></tr>`)) : '<p class="meta">None.</p>');
  const r2 = dp.r2_changed_since_deploy || [];
  h += `<h3>Places whose R2 data changed after the build fetched it (${r2.length})</h3><p class="${r2.length ? '' : 'meta'}">${esc(r2.join(', ') || 'None.')}</p>`;
  h += `<h3>Site checks</h3>` + table([{h: 'Path'}, {h: 'Status'}, {h: 'Time', n: 1}, {h: 'Size', n: 1}, {h: 'Edge cache'}], (live.checks || []).map((c) =>
    `<tr class="${c.status === 200 ? '' : c.path === '/build.json' ? 'meh' : 'bad'}"><td>${link(S.site ? S.site.replace(/\/$/, '') + c.path : '', c.path)}</td><td>${pill(c.status === 200 ? 'ok' : 'critical', c.status ?? c.error ?? 'error')}</td><td class="n">${c.ms ?? '–'} ms</td><td class="n">${bytes(c.bytes)}</td><td>${esc(c.cache || '–')}</td></tr>`));
  h += `<p>TLS certificate: ${live.tls_days_left != null ? esc(live.tls_days_left) + ' days left' : esc(live.tls_error || '–')}.</p>`;
  const pg = (D('workflows') || []).find((w) => w.file === 'pages.yml');
  if (pg) h += `<p>Deploy workflow: ${pg.runs.slice(0, 6).map((r) => `${link(r.url, concl(r))} ${when(r.started)} (${r.minutes ?? '–'} min, ${esc(r.branch)})`).join(' · ')}</p>`;
  $('deploy').innerHTML = h;
}

// Usage
{
  const U = D('usage') || {}; const repo = D('repo') || {}; const live = D('live') || {};
  let h = err('usage');
  const bar = (v, max, label) => { const p = Math.min(100, v / max * 100); return `<div><div class="meta">${label}</div><div class="bar"><i class="${p > 100 ? 'c' : p > 80 ? 'w' : ''}" style="width:${p.toFixed(1)}%"></i></div></div>`; };
  const cards = [];
  if (U.r2) {
    const tot = Object.values(U.r2).reduce((a, b) => a + b.bytes, 0);
    cards.push(`<div class="card"><h3>Cloudflare R2</h3>${bar(tot, 1e10, `${bytes(tot)} of the 10 GB free tier`)}${table([{h: 'Bucket'}, {h: 'Size', n: 1}, {h: 'Objects', n: 1}], Object.entries(U.r2).map(([k, v]) => `<tr><td class="mono">${esc(k)}</td><td class="n">${bytes(v.bytes)}</td><td class="n">${num(v.objects)}</td></tr>`))}<p class="meta">Free tier also covers 1M writes and 10M reads a month; the Cloudflare dashboard shows those.</p></div>`);
  } else cards.push(`<div class="card"><h3>Cloudflare R2</h3><p class="meta">Not measured (no R2 credentials where this ran).</p></div>`);
  const cache = (repo.actions_cache || {}).active_caches_size_in_bytes;
  cards.push(`<div class="card"><h3>GitHub</h3>${repo.size_bytes != null ? bar(repo.size_bytes, 1e9, `Repository ${bytes(repo.size_bytes)} (GitHub recommends under 1 GB)`) : ''}${cache != null ? bar(cache, 1e10, `Actions cache ${bytes(cache)} of 10 GB, ${num((repo.actions_cache || {}).active_caches_count)} caches`) : ''}${table([{h: 'Six-city data in git'}, {h: 'Size', n: 1}], Object.entries(U.data_git_bytes || {}).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="n">${bytes(v)}</td></tr>`))}<p class="meta">Data in R2 as fetched here: ${bytes(U.data_r2_local_bytes)}.</p></div>`);
  if (live.exports) cards.push(`<div class="card"><h3>Open-data exports (live)</h3>${table([{h: 'Table'}, {h: 'Rows', n: 1}, {h: 'CSV', n: 1}, {h: 'Parquet', n: 1}], Object.entries(live.exports.tables).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="n">${num(v.rows)}</td><td class="n">${bytes(v.csv_bytes)}</td><td class="n">${bytes(v.parquet_bytes)}</td></tr>`))}<p class="meta">all.zip ${bytes(live.exports.zip_bytes)}</p></div>`);
  $('usage').innerHTML = h + `<div class="grid2">${cards.join('')}</div>`;
}

// Dependencies
{
  const dep = D('deps') || {}; const py = dep.python || {}; const nd = dep.node || {}; const ac = dep.actions || {};
  let h = err('deps');
  const vul = (py.vulns || []).map((v) => `<tr class="meh"><td>pip</td><td>${esc(v.name)} ${esc(v.version)}</td><td>${link('https://osv.dev/vulnerability/' + v.id, v.id)}</td><td>${esc(v.fix || '–')}</td></tr>`)
    .concat((nd.vulns || []).map((v) => `<tr class="${v.severity === 'critical' || v.severity === 'high' ? 'bad' : 'meh'}"><td>npm</td><td>${esc(v.name)} ${esc(v.range || '')}</td><td>${pill(v.severity === 'low' ? 'info' : v.severity === 'moderate' ? 'warning' : 'critical', v.severity)} ${esc(v.via.join('; '))}</td><td>${v.fix ? 'yes' : 'no'}</td></tr>`));
  h += `<h3>Known vulnerabilities</h3>` + table([{h: 'Ecosystem'}, {h: 'Package'}, {h: 'Advisory'}, {h: 'Fix'}], vul);
  if (py.vulns_error) h += `<p class="meta">pip-audit: ${esc(py.vulns_error)}</p>`;
  if (nd.vulns_error) h += `<p class="meta">npm audit: ${esc(nd.vulns_error)}</p>`;
  const od = (list, eco) => (list || []).map((d) => `<tr class="${d.major ? 'meh' : ''}"><td>${eco}</td><td>${esc(d.name)}</td><td class="mono">${esc(d.current || '–')}</td><td class="mono">${esc(d.latest)}</td><td>${d.major ? 'major' : ''}</td></tr>`);
  h += `<h3>Outdated packages</h3>` + table([{h: 'Ecosystem'}, {h: 'Package'}, {h: 'Installed'}, {h: 'Latest'}, {h: ''}], od(py.outdated, 'pip').concat(od(nd.outdated, 'npm')));
  if (py.outdated_error) h += `<p class="meta">pip: ${esc(py.outdated_error)}</p>`;
  if (nd.outdated_error) h += `<p class="meta">npm: ${esc(nd.outdated_error)}</p>`;
  const rc = ac.rclone;
  h += `<h3>GitHub Actions and tools in the workflows</h3>` + table([{h: 'Action'}, {h: 'Pinned'}, {h: 'Latest'}, {h: 'Used in'}],
    (ac.actions || []).map((a) => `<tr class="${a.behind ? 'meh' : ''}"><td>${link('https://github.com/' + a.action, a.action)}</td><td class="mono">${esc(a.pinned.join(', '))}</td><td class="mono">${esc(a.latest || '–')}</td><td class="meta">${esc(a.files.join(', '))}</td></tr>`)
    .concat(rc ? [`<tr class="${rc.latest && !rc.pinned.includes(rc.latest) ? 'meh' : ''}"><td>rclone</td><td class="mono">${esc(rc.pinned.join(', '))}</td><td class="mono">${esc(rc.latest || '–')}</td><td class="meta">downloaded in weekly.yml, pages.yml and others</td></tr>`] : []));
  $('deps').innerHTML = h;
}

// GitHub
{
  const repo = D('repo') || {}; const th = D('terveyshamsteri');
  let h = err('repo');
  h += `<h3>Open pull requests (${(repo.pulls || []).length})</h3>` + table([{h: '#'}, {h: 'Title'}, {h: 'Branch'}, {h: 'Updated'}],
    (repo.pulls || []).map((p) => `<tr class="${days(p.updated) > 14 ? 'meh' : ''}"><td>${link(p.url, '#' + p.number)}</td><td>${esc(p.title)}${p.draft ? ' ' + pill('info', 'draft') : ''}</td><td class="mono">${esc(p.branch)}</td><td>${when(p.updated)}</td></tr>`));
  h += `<h3>Open issues (${(repo.issues || []).length})</h3>` + table([{h: '#'}, {h: 'Title'}, {h: 'Labels'}, {h: 'Updated'}],
    (repo.issues || []).map((i) => `<tr><td>${link(i.url, '#' + i.number)}</td><td>${esc(i.title)}</td><td>${esc(i.labels.join(', '))}</td><td>${when(i.updated)}</td></tr>`));
  if (repo.head) h += `<p>main: ${commitLink(repo.head.sha)} ${esc(repo.head.message)} ${when(repo.head.date)}</p>`;
  h += `<h3>Terveyshamsteri (wellbeing-county source)</h3>` + err('terveyshamsteri');
  if (th) h += `<p>${link('https://github.com/' + th.repo, th.repo)}: last commit ${when(th.head.date)} “${esc(th.head.message)}”, ${(th.pulls || []).length} open PRs.</p>` +
    table([{h: 'Workflow'}, {h: 'Latest on main'}, {h: 'When'}], (th.workflows || []).map((w) => `<tr><td>${link(w.url, w.name)}</td><td>${w.main ? link(w.main.url, concl(w.main)) : '–'}</td><td>${when(w.main?.started)}</td></tr>`));
  $('github').innerHTML = h;
}

// Collector
$('collector').innerHTML = table([{h: 'Section'}, {h: 'Result'}, {h: 'Seconds', n: 1}], Object.entries(S.sections).map(([k, v]) =>
  `<tr><td>${esc(k)}</td><td>${v.error ? pill('critical', v.error) : pill('ok', 'ok')}</td><td class="n">${v.seconds}</td></tr>`));
}
"""


def render(snap: dict[str, Any]) -> str:
    # Inside <script type="application/json">, only "</" can end the element early.
    data = json.dumps(snap, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Kotihiiri operations</title>
<style>{_CSS}</style>
</head>
<body>
<header><h1>Kotihiiri operations</h1><span id="overall"></span><span class="meta" id="gen"></span></header>
<div id="stale" hidden></div>
<nav><a href="#risks-h">Risks</a><a href="#crawls">Crawls</a><a href="#places-h">Places</a><a href="#deploy-h">Deploy &amp; site</a><a href="#usage-h">Data usage</a><a href="#deps-h">Dependencies</a><a href="#github-h">GitHub</a></nav>
<main>
<div class="tiles" id="tiles"></div>
<h2 id="risks-h">Needs attention</h2><div class="card" id="risks"></div>
<h2 id="crawls">Crawls</h2>
<div class="grid2"><div class="card"><h3>Weekly crawl on GitHub</h3><div id="weekly"></div></div>
<div class="card" id="home-card"><h3>Home crawl (Savvas's computer)</h3><div id="home"></div></div></div>
<h3>Workflows</h3><div class="card" id="workflows"></div>
<h2 id="places-h">Places</h2><div class="card" id="places"></div>
<h2 id="deploy-h">Deploy &amp; site</h2><div class="card" id="deploy"></div>
<h2 id="usage-h">Data usage</h2><div id="usage"></div>
<h2 id="deps-h">Dependencies</h2><div class="card" id="deps"></div>
<h2 id="github-h">GitHub</h2><div class="card" id="github"></div>
<details><summary>How this snapshot was collected</summary><div class="card" id="collector"></div></details>
</main>
<script type="application/json" id="status">{data}</script>
<script>{_JS}</script>
</body>
</html>
"""
