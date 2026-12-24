import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const now = Date.UTC(2026, 11, 23, 12);
const day = 86400000;
class FixedDate extends Date { static now() { return now; } }

function readPage(file, at, protocol = 'https:') {
  const html = fs.readFileSync(new URL('../' + file, import.meta.url), 'utf8');
  const script = html.match(/<script id="feed" type="application\/json">[\s\S]*?<\/script><script>([\s\S]*?)<\/script>/);
  assert.ok(script, 'expected dashboard entry script');
  const elements = new Map();
  const document = { getElementById(id) {
    if (!elements.has(id)) elements.set(id, { value: '', selectedIndex: 0 });
    return elements.get(id);
  }};
  document.getElementById('feed').textContent = JSON.stringify({ at, rows: [], history: [], docs: {} });
  vm.runInNewContext(script[1], {
    document, location: { protocol }, Date: FixedDate,
    setInterval() {}
  });
  return { fresh: elements.get('fresh'), status: elements.get('status') };
}

for (const file of ['template.html', 'index.html']) {
  test(file + ': valid recent and aged timestamps', () => {
    const recent = readPage(file, now - 1000);
    assert.equal(recent.fresh.className, 'green');
    assert.match(recent.fresh.textContent, /Last GeM check.*IST$/);
    const old = readPage(file, now - day);
    assert.equal(old.fresh.className, 'urgent');
    assert.match(old.fresh.textContent, /Data at least 24 hours old/);
  });

  test(file + ': unknown, malformed, and future verification times never look fresh', () => {
    for (const at of [undefined, null, '', 'invalid', String(now - 1000), 0, now + 1, Number.MAX_SAFE_INTEGER]) {
      const page = readPage(file, at);
      assert.equal(page.fresh.className, 'urgent', 'bad timestamp: ' + at);
      assert.match(page.fresh.textContent, /verification time/i);
      assert.doesNotMatch(page.fresh.textContent, /Invalid Date|1970/);
      assert.match(page.status.textContent, /Check deadlines and notices on GeM before bidding/);
    }
  });

  test(file + ': offline warning remains unchanged', () => {
    const page = readPage(file, now - 1000, 'file:');
    assert.match(page.fresh.textContent, /Offline copy/);
    assert.match(page.status.textContent, /This saved copy does not update/);
  });
}
