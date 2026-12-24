// Writes a forwarding page into out/ for every moved documentation page.
// Run after the build. The list is redirects.json: old path -> new path, both below /docs.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const site = join(dirname(fileURLToPath(import.meta.url)), '..');
const docs = join(site, 'out', 'docs');
const base = process.env.NEXT_PUBLIC_BASE_PATH ?? '';
const moves = Object.entries(JSON.parse(readFileSync(join(site, 'redirects.json'), 'utf8')));

const problems = [];
for (const [from, to] of moves) {
  if (existsSync(join(docs, from, 'index.html'))) problems.push(`${from} still exists`);
  if (!existsSync(join(docs, to, 'index.html'))) problems.push(`${from} points to ${to}, which does not exist`);
}
if (problems.length) {
  console.error(problems.join('\n'));
  process.exit(1);
}

for (const [from, to] of moves) {
  const url = `${base}/docs/${to}/`;
  mkdirSync(join(docs, from), { recursive: true });
  writeFileSync(
    join(docs, from, 'index.html'),
    `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>This page has moved</title>
<link rel="canonical" href="${url}">
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url=${url}">
<p>This page has moved to <a href="${url}">${url}</a>.</p>
</html>
`,
  );
}
console.log(`${moves.length} redirects written`);
