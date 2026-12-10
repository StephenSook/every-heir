import { spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gzipSync } from 'node:zlib';
import { expect, test } from 'vitest';

test('caps the app separately from on-demand files and checks the precache', async () => {
  const build = await mkdtemp(join(tmpdir(), 'every-heir-size-'));
  const script = fileURLToPath(new URL('../scripts/size-check.mjs', import.meta.url));
  const check = () => spawnSync(process.execPath, [script, build], { encoding: 'utf8' });
  try {
    await mkdir(join(build, 'assets'));
    await writeFile(join(build, 'index.html'), '<h1>Test fixture</h1>');
    expect(check().stderr).toContain('exactly one Relate WASM');

    await writeFile(join(build, 'assets/relate_bg-fixture.wasm'), randomBytes(350_000));
    const shell = Buffer.alloc(320_000, 'a');
    await writeFile(join(build, 'assets/shell.js'), shell);
    const worker = 'function(e){O().precache(e)}([{url:"index.html",revision:"test"}]);void "source-pages.json";';
    await writeFile(join(build, 'sw.js'), worker);
    const missing = check();
    expect(missing.status).toBe(1);
    expect(missing.stderr).toContain('Missing on-demand file: source-pages.json');

    const onDemand = randomBytes(350_000);
    await writeFile(join(build, 'source-pages.json'), onDemand);
    const noPreview = check();
    expect(noPreview.status).toBe(1);
    expect(noPreview.stderr).toContain('Missing on-demand file: og.png');
    const preview = randomBytes(40_000);
    await writeFile(join(build, 'og.png'), preview);
    const noMap = check();
    expect(noMap.status).toBe(1);
    expect(noMap.stderr).toContain('Missing on-demand file: us-states.json');
    const map = randomBytes(30_000);
    await writeFile(join(build, 'us-states.json'), map);
    const noMapScript = check();
    expect(noMapScript.status).toBe(1);
    expect(noMapScript.stderr).toContain('Missing on-demand file: /^assets\\/StateMap-[\\w-]+\\.js$/');
    // Random bytes stand in for the map's script and styles: the check reads only their sizes.
    const mapScript = randomBytes(2_000);
    await writeFile(join(build, 'assets/StateMap-fixture.js'), mapScript);
    const mapStyles = randomBytes(1_000);
    await writeFile(join(build, 'assets/StateMap-fixture.css'), mapStyles);
    const noWoff = check();
    expect(noWoff.status).toBe(1);
    expect(noWoff.stderr).toContain('Missing on-demand file: /^assets\\/[^/]+\\.woff$/');
    const woff = randomBytes(15_000);
    await writeFile(join(build, 'assets/font-fixture.woff'), woff);
    const passing = check();
    expect(passing.status, passing.stderr).toBe(0);
    expect(passing.stdout).toMatch(/Relate WASM: 350000 raw, \d+ gzip bytes/);
    const appBytes = Buffer.byteLength('<h1>Test fixture</h1>') + gzipSync(shell).length
      + Math.min(Buffer.byteLength(worker), gzipSync(worker).length);
    expect(passing.stdout).toContain(`App: ${appBytes} bytes across 3 files (budget 300000)`);
    const onDemandBytes = onDemand.length + preview.length + map.length + mapScript.length + mapStyles.length + woff.length;
    expect(passing.stdout).toContain(`On demand: ${onDemandBytes} bytes across 6 files (not precached, not capped)`);

    await writeFile(join(build, 'sw.js'), worker.replace('}])', '},{url:"./source-pages.json",revision:"test"}])'));
    const precached = check();
    expect(precached.status).toBe(1);
    expect(precached.stderr).toContain('On-demand file is precached: source-pages.json');

    await writeFile(join(build, 'sw.js'), worker.replace('}])', '},{url:"og.png",revision:"test"}])'));
    const previewPrecached = check();
    expect(previewPrecached.status).toBe(1);
    expect(previewPrecached.stderr).toContain('On-demand file is precached: og.png');

    await writeFile(join(build, 'sw.js'), worker.replace('}])', '},{url:"us-states.json",revision:"test"}])'));
    const mapPrecached = check();
    expect(mapPrecached.status).toBe(1);
    expect(mapPrecached.stderr).toContain('On-demand file is precached: us-states.json');

    await writeFile(join(build, 'sw.js'), worker.replace('}])', '},{url:"assets/StateMap-fixture.js",revision:"test"}])'));
    const mapScriptPrecached = check();
    expect(mapScriptPrecached.status).toBe(1);
    expect(mapScriptPrecached.stderr).toContain('On-demand file is precached: assets/StateMap-fixture.js');

    await writeFile(join(build, 'sw.js'), worker.replace('}])', '},{url:"assets/font-fixture.woff",revision:"test"}])'));
    const woffPrecached = check();
    expect(woffPrecached.status).toBe(1);
    expect(woffPrecached.stderr).toContain('On-demand file is precached: assets/font-fixture.woff');

    await writeFile(join(build, 'sw.js'), 'void "index.html";');
    const unreadable = check();
    expect(unreadable.status).toBe(1);
    expect(unreadable.stderr).toContain('Could not read the Workbox precache manifest');

    await writeFile(join(build, 'sw.js'), worker);
    await writeFile(join(build, 'assets/extra.js'), randomBytes(300_000));
    const failing = check();
    expect(failing.status).toBe(1);
    expect(failing.stderr).toContain('exceeds 300000 bytes');
  } finally {
    await rm(build, { force: true, recursive: true });
  }
});
