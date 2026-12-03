// Smoke test: drive the pinned official Playwright MCP server over stdio JSON-RPC
// against a locally served page. Exit 0 only if navigate + snapshot + click all work.
import { spawn } from 'node:child_process';
import fs from 'node:fs';

const p = spawn('npx', ['-y', '@playwright/mcp@0.0.86', '--headless', '--isolated'], { stdio: ['pipe', 'pipe', 'inherit'] });
let buf = '', id = 0; const waiters = {};
p.stdout.on('data', d => {
  buf += d; let i;
  while ((i = buf.indexOf('\n')) >= 0) {
    const line = buf.slice(0, i); buf = buf.slice(i + 1);
    try { const m = JSON.parse(line); if (waiters[m.id]) waiters[m.id](m); } catch {}
  }
});
const rpc = (method, params) => new Promise(r => { const n = ++id; waiters[n] = r; p.stdin.write(JSON.stringify({ jsonrpc: '2.0', id: n, method, params }) + '\n'); });
const text = m => (m.result?.content || []).map(c => c.text).join('\n');
// Snapshots are written to a .yml file referenced from the response in this version.
const snap = m => { const t = text(m); const f = (t.match(/\(([^)]+\.yml)\)/) || [])[1]; return f ? fs.readFileSync(f, 'utf8') : t; };

const init = await rpc('initialize', { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'smoke', version: '1' } });
console.log('server:', JSON.stringify(init.result?.serverInfo));
p.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');

const nav = await rpc('tools/call', { name: 'browser_navigate', arguments: { url: process.argv[2] } });
const s1 = snap(nav);
const checks = {
  title: text(nav).includes('Page Title: Office smoke'),
  heading: s1.includes('heading "AI Engineering Office"'),
};
const ref = (s1.match(/button "Go" \[ref=(e\d+)\]/) || [])[1];
const click = await rpc('tools/call', { name: 'browser_click', arguments: { element: 'Go button', target: ref } });
checks.clickChangedHeading = snap(click).includes('heading "clicked"');
console.log(JSON.stringify(checks));
p.kill();
process.exit(Object.values(checks).every(Boolean) ? 0 : 1);
