import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { CypherDate, Database } from '@relate/relate';
import type { Plugin } from 'vite';
import { bind, type Param } from '../src/engine/parameters.ts';

const repo = new URL('../../', import.meta.url);
const moduleId = 'virtual:every-heir-rules-store';

function exact(value: unknown): Param {
  if (value === null || typeof value === 'string' || typeof value === 'boolean' || typeof value === 'bigint') return value;
  if (typeof value === 'number' && Number.isSafeInteger(value)) return BigInt(value);
  if (Array.isArray(value)) return value.map(exact);
  if (typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype) {
    return Object.fromEntries(Object.entries(value).map(([key, part]) => [key, exact(part)]));
  }
  throw new Error('Unsupported value in the rules-only store.');
}

export function rulesStore(): Plugin {
  return {
    name: 'every-heir-rules-store',
    resolveId: (id) => id === moduleId ? `\0${id}` : undefined,
    load(id) {
      if (id !== `\0${moduleId}`) return;
      const manifest = new URL('data/MANIFEST.sha256', repo);
      const store = new URL('data/rules-only.rl', repo);
      for (const file of [manifest, store]) this.addWatchFile(fileURLToPath(file));
      const sha256 = /^([a-f0-9]{64}) {2}data\/rules-only\.rl$/m.exec(readFileSync(manifest, 'utf8'))?.[1];
      if (!sha256 || createHash('sha256').update(readFileSync(store)).digest('hex') !== sha256) {
        throw new Error('The rules-only store does not match its manifest pin.');
      }
      // The browser SDK cannot open native .rl files. Read the checked file in the
      // native SDK and give the worker its ontology and graph, with no family data.
      const conn = Database.open(fileURLToPath(store), { readOnly: true }).connect();
      const read = (name: string) => {
        const file = new URL(`cypher/${name}.cypher`, repo);
        this.addWatchFile(fileURLToPath(file));
        return conn.query(readFileSync(file, 'utf8')).rows;
      };
      const links = read('store_relationships');
      const constraints = read('store_constraints');
      const [{ ontology }] = read('store_ontology');
      const nodes = read('store_nodes').map(({ labels, props }) => {
        if (!Array.isArray(labels) || labels.some((label) => !['Rule', 'Quote', 'SurvivorshipRule'].includes(String(label)))) {
          throw new Error('The rules-only store contains a non-rule node.');
        }
        const properties: Record<string, Param> = {};
        const dates: { key: string; value: string }[] = [];
        for (const [key, part] of Object.entries(props as Record<string, unknown>)) {
          if (part instanceof CypherDate) {
            dates.push({ key, value: [String(part.year).padStart(4, '0'), String(part.month).padStart(2, '0'),
              String(part.day).padStart(2, '0')].join('-') });
          } else {
            properties[key] = exact(part);
          }
        }
        return { labels: exact(labels), properties, dates };
      });
      if (typeof ontology !== 'string' || !constraints.length || !nodes.length || !links.length) {
        throw new Error('The rules-only store is missing its ontology, constraints or rules.');
      }
      const wire = bind({ sha256, ontology, nodes, links: exact(links), constraints: exact(constraints.map(({ name }) => name).sort()) });
      // Keep wire JSON as text so JS never parses integers through floating point.
      return `export default ${JSON.stringify(wire)};`;
    },
  };
}
