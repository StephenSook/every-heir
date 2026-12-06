import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import type { Plugin } from 'vite';

const readmePath = fileURLToPath(new URL('../../README.md', import.meta.url));
const enginePath = fileURLToPath(new URL('../../docs/engine.md', import.meta.url));
const moduleId = 'virtual:readme-facts';
const resolvedModuleId = `\0${moduleId}`;
const questionsHeading = '## Questions the graph answers';
const tableHeader = /^\|\s*Question\s*\|\s*Pattern\s*\|\s*File\s*\|$/;
const tableDivider = /^\|(?:\s*:?-+:?\s*\|){3}$/;
// A file is named by its path under cypher/: a question asked of a committed store can live in
// cypher/questions/.
const cypherLink = /^\[[^\]]+\]\((?:\.\.\/)?cypher\/((?:questions\/)?[^/()\s]+\.cypher)\)$/;

export function extractReadmeFacts(readme: string, engine: string) {
  const commands = readme.split(/\r?\n/).filter((line) =>
    line.startsWith('DO_NOT_TRACK=1 relate --database data/every-heir.rl')
    && line.includes('cypher/holdings.cypher'));
  if (commands.length !== 1) {
    throw new Error(`Expected one holdings command in README.md, found ${commands.length}.`);
  }

  const lines = engine.split(/\r?\n/);
  const heading = lines.findIndex((line) => line.trim() === questionsHeading);
  const nextHeading = lines.findIndex((line, index) => index > heading && /^#{1,6}\s/.test(line));
  const section = heading === -1 ? [] : lines.slice(heading + 1, nextHeading === -1 ? undefined : nextHeading);
  const table = section.findIndex((line) => tableHeader.test(line.trim()));
  if (table === -1 || !tableDivider.test(section[table + 1]?.trim() ?? '')) {
    throw new Error('Missing "Questions the graph answers" table in docs/engine.md.');
  }

  const questions: { question: string; file: string }[] = [];
  for (const line of section.slice(table + 2)) {
    const row = line.trim();
    if (!row.startsWith('|')) break;
    const cells = row.slice(1, -1).split(/(?<!\\)\|/).map((cell) => cell.trim());
    const [question, , link] = cells;
    const file = cypherLink.exec(link ?? '')?.[1];
    if (!row.endsWith('|') || cells.length !== 3 || !question || !file) {
      throw new Error(`Invalid question or Cypher file link in the docs/engine.md table: ${row}`);
    }
    questions.push({ question: question.replaceAll('\\|', '|'), file });
  }
  if (questions.length === 0) {
    throw new Error('The "Questions the graph answers" table in docs/engine.md is empty.');
  }

  return { holdingsCommand: commands[0], questions };
}

export function readmeFacts(): Plugin {
  return {
    name: 'every-heir-readme-facts',
    resolveId(id) {
      if (id === moduleId) return resolvedModuleId;
    },
    load(id) {
      if (id !== resolvedModuleId) return;
      this.addWatchFile(readmePath);
      this.addWatchFile(enginePath);
      const { holdingsCommand, questions } = extractReadmeFacts(
        readFileSync(readmePath, 'utf8'),
        readFileSync(enginePath, 'utf8'),
      );
      return [
        `export const holdingsCommand = ${JSON.stringify(holdingsCommand)};`,
        `export const questions = ${JSON.stringify(questions)};`,
      ].join('\n');
    },
  };
}
