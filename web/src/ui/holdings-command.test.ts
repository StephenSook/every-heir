import { readFileSync } from 'node:fs';
import { holdingsCommand, questions } from 'virtual:readme-facts';
import { expect, test } from 'vitest';
import { extractReadmeFacts } from '../../plugins/readme-facts';
import { createHoldingsCommandFormatter } from './holdings-command';

const readme = readFileSync(new URL('../../../README.md', import.meta.url), 'utf8');
const engine = readFileSync(new URL('../../../docs/engine.md', import.meta.url), 'utf8');
const commandLines: string[] = readme.match(/^DO_NOT_TRACK=1 relate --database data\/every-heir\.rl .*cypher\/holdings\.cypher.*$/gm) ?? [];
const questionsSection = engine.split(/^## Questions the graph answers$/m)[1]?.split(/^#{1,6} /m)[0] ?? '';
const expectedQuestions = Array.from(
  questionsSection.matchAll(/^\| (.+?) \| .+ \| \[[^\]]+\]\(\.\.\/cypher\/((?:questions\/)?[^/)]+\.cypher)\) \|$/gm),
  ([, question, file]) => ({ question, file }),
);
const formatCommand = createHoldingsCommandFormatter(holdingsCommand);

test('exports the README command and questions table', () => {
  expect(commandLines).toHaveLength(1);
  expect(holdingsCommand).toBe(commandLines[0]);
  expect(expectedQuestions.length).toBeGreaterThan(0);
  expect(questions).toEqual(expectedQuestions);
});

test('preserves the Reed example byte for byte', () => {
  expect(formatCommand('reed-premises', '1920-12-31')).toBe(commandLines[0]);
});

test('changes only the tract and as_of values', () => {
  const expected = commandLines[0]
    .replace('tract=reed-premises', 'tract=other-premises')
    .replace('as_of="1920-12-31"', 'as_of="1899-12-31"');
  expect(formatCommand('other-premises', '1899-12-31')).toBe(expected);
});

test('rejects a missing or duplicate command line', () => {
  expect(() => extractReadmeFacts(readme.replace(commandLines[0], ''), engine)).toThrow('found 0');
  expect(() => extractReadmeFacts(`${readme}\n${commandLines[0]}`, engine)).toThrow('found 2');
});

test('rejects a missing or empty questions table', () => {
  const section = '## Questions the graph answers\n\n';
  expect(() => extractReadmeFacts(readme, `${section}## Another section\n${questionsSection}`))
    .toThrow('Missing "Questions the graph answers" table');
  expect(() => extractReadmeFacts(readme, `${section}| Question | Pattern | File |\n| --- | --- | --- |`))
    .toThrow('table in docs/engine.md is empty');
});

test('rejects a command with missing parameters', () => {
  for (const parameter of ['--param tract=reed-premises ', `--param 'as_of="1920-12-31"' `]) {
    expect(() => createHoldingsCommandFormatter(commandLines[0].replace(parameter, ''))).toThrow('tract and as_of');
  }
});
