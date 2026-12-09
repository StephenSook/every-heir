import { Fragment } from 'preact';
import { useState } from 'preact/hooks';
import type { FamilyExport } from '../engine/export-types';
import { worksheetStates } from '../engine/state-names';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { reedFamilyId } from '../engine/verify';
import { ActionBlock } from './ActionBlock';
import { AskGraph, type LinkYears } from './AskGraph';
import { explainUnsettled, ownersByAsk } from './death-status';
import { UnderTheHood, type HoodSource } from './UnderTheHood';

const repo = 'https://github.com/StephenSook/every-heir';
const quickStart = `git clone ${repo} && cd every-heir && bash scripts/judge-demo.sh`;
const cli = 'uv run everyheir holdings --family reed-v-norman --asof 1920-12-31';
const mcp = 'DO_NOT_TRACK=1 relate serve --mcp stdio --read-only --database data/every-heir.rl';
const reedDecedent = 'jj-reed';

type AskContext = {
  // The land's own worker, in its one line: Ask's questions, and the owner reads behind a death's
  // settled false, which go as Ask queries too.
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  // The family and date the graph holds. A change clears the box's last result, so no rows read
  // from another family or date stay on the page.
  family: string;
  // Its title, which an empty answer names.
  title: string;
  asof: string;
  // A death's date range covers asof, so the land shows no shares on it.
  unclear: boolean;
  facts: Pick<FamilyExport['facts'], 'tracts' | 'people'>;
  // The deaths the graph holds, settled or not, so a death's settled false can say why.
  deaths: FamilyExport['deaths'];
  years: LinkYears;
};

// A web address may also break after each slash, so a long one fits a phone; <wbr> adds no text.
function Word({ word }: { word: string }) {
  if (!word.includes('://')) return <span class="judge-word">{word}</span>;
  // "https://github.com/", "StephenSook/", "every-heir": never inside "://".
  const pieces = word.match(/.*?[^/:]\/|.+/g) ?? [word];
  return <>{pieces.map((piece, index) => <Fragment key={index}>{index > 0 && <wbr />}<span class="judge-word">{piece}</span></Fragment>)}</>;
}

function Command({ command }: { command: string }) {
  const [message, setMessage] = useState('Copy');
  // Each word keeps to one line, so a command breaks only at its spaces (and a web address after a
  // slash), never at a hyphen (judge-demo.sh) or inside a flag. The text is unchanged, so selecting
  // it copies it exactly.
  return <div class="judge-command">
    <code>{command.split(' ').map((word, index) => <Fragment key={index}>{index > 0 && ' '}<Word word={word} /></Fragment>)}</code>
    <ActionBlock aria-label={`${message}: ${command}`} onClick={async () => {
      try {
        await navigator.clipboard.writeText(command);
        setMessage('Copied');
      } catch {
        setMessage('Copy failed');
      }
    }}>{message}</ActionBlock>
  </div>;
}

export function JudgePage({ revealHood, revealAsk = false, live, ask }: {
  revealHood: boolean; revealAsk?: boolean; live: HoodSource; ask?: AskContext;
}) {
  return <article class="record-page">
    <p class="case-label">Three-minute walkthrough</p>
    <h1 tabIndex={-1}>For judges</h1>
    <ol class="judge-steps">
      <li>
        <h2>Watch the land split</h2>
        <p><a href="#/?asof=1919-12-31">Open the 1919 land</a> and press Next death.</p>
      </li>
      <li>
        <h2>Follow a share</h2>
        <p><a href="#/owner/jc-reed?asof=1920-12-31">Open J. C. Reed's two paths</a> or <a href="#/worksheet">print the worksheet</a>.</p>
      </li>
      <li>
        <h2>Check the result</h2>
        <p><a href="#/check">Open the court check</a> or run it from <a href={repo} target="_blank" rel="noopener noreferrer">the repo</a>.</p>
        <Command command={quickStart} />
        <p><a href="#/?family=brittain-bros-v-davis">Open a case the record can't settle</a>. It stops, names the missing fact and shows both answers.</p>
      </li>
      <li>
        <h2>Try your own family</h2>
        <p><a class="text-target" href="#/?start=own">Start your own family</a></p>
        <p>Press Try the 1899 court death, or enter a family.</p>
        {worksheetStates.includes('FL') && <>
          <p><a class="text-target" href="#/?example=ga-fl-shared-child">Open the Georgia and Florida worked example</a></p>
          <p>The same death gives different shares in Georgia and Florida.</p>
        </>}
      </li>
    </ol>
    {ask && <AskGraph reveal={revealAsk} scope={`${ask.family}|${ask.asof}`} send={ask.send} people={ask.facts.people}
      // Read as Ask queries, with Ask's time limit and restart, never as a plain land read.
      explainDeaths={(ids, signal) => explainUnsettled(ask.facts.people, ask.deaths, ids,
        ownersByAsk(ask.send, ask.facts.tracts.map(({ id }) => id), signal), signal)}
      family={ask.family === reedFamilyId ? undefined : ask.family} familyTitle={ask.title} years={ask.years} unclearDate={ask.unclear} defaults={{
      tract: ask.facts.tracts.length === 1 ? ask.facts.tracts[0].id : undefined,
      as_of: ask.asof,
      x: ask.facts.people.some(({ id }) => id === reedDecedent) ? reedDecedent : undefined,
    }} />}
    <details class="record-disclosure">
      <summary>Install for offline use</summary>
      <p>On iPhone, open Safari, tap Share, then tap Add to Home Screen.</p>
      <p>On Android, open Chrome and choose Install app from the menu when it appears.</p>
    </details>
    <details class="record-disclosure">
      <summary>Relate CLI and MCP</summary>
      <h2>Read the holdings</h2>
      <Command command={cli} />
      <h2>Open the store for an MCP client</h2>
      <Command command={mcp} />
    </details>
    <details class="record-disclosure">
      <summary>What to inspect</summary>
      <table class="record-table">
        <caption>Judging criteria</caption>
        <tbody>
          <tr><th scope="row">Relate and connected context</th><td>Step 2 and the commands. Trace a share and read the store.</td></tr>
          <tr><th scope="row">Functionality and completeness</th><td>Step 1. Replay the deaths in the browser.</td></tr>
          <tr><th scope="row">Usefulness</th><td>Step 2. Print the shares, rules and missing facts.</td></tr>
          <tr><th scope="row">Documentation and reproducibility</th><td>Step 3. Check the court figures with the quick start.</td></tr>
          <tr><th scope="row">Creativity</th><td>Step 2. Follow the rule in force at each death.</td></tr>
        </tbody>
      </table>
    </details>
    <UnderTheHood reveal={revealHood} live={live} />
  </article>;
}
