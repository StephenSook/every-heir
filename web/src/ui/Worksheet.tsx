import type { FamilyExport, Person } from '../engine/export-types';
import type { Death } from '../engine/graph';
import type { Snapshot } from '../engine/protocol';
import type { Share } from '../engine/rational';
import { dateText } from './answer';
import { ActionBlock } from './ActionBlock';
import { worksheetLimit } from './limits';
import { AsOfRefusal } from './AsOfRefusal';
import { orderLandRows } from './land-layout';
import { papersToGather } from './papers';
import { PapersToGather } from './PapersToGather';
import { lawyerQuestions } from './lawyer-questions';
import { noSpouseLines } from './marriages';
import { heirStatements } from './heir-statements';
import { formatPathLine, fraction, pathDeathText } from './path-text';
import { deathNotWorkedOut } from './refusal-text';
import { ownerStatus, signatureLimit } from './SignatureList';
import { StatuteQuote } from './StatuteQuote';
import { LegalHelp, NoOtherHeirs } from './WorksheetHelp';
import { notWorkedOutFor, recordedMessages, toSettleOn } from './to-settle-text';
import { landWaiting } from './land-waiting';

const listed = new Intl.ListFormat('en', { type: 'conjunction' });

function decimal({ num, den }: Share) {
  const whole = num / den;
  let remainder = num % den;
  let digits = '';
  while (remainder && digits.length < 8) {
    remainder *= 10n;
    digits += String(remainder / den);
    remainder %= den;
  }
  return `${remainder ? '~' : ''}${whole}${digits ? `.${digits}` : ''}`;
}

export function Worksheet({ family, people, deaths = [], asof, snapshot, failed, edited, ownStore, exportSha256,
  married = family.facts.married, childLinks = family.facts.child_of }: {
  family: Pick<FamilyExport, 'title' | 'relate_version' | 'facts'> & Partial<Pick<FamilyExport, 'to_settle'>>;
  // The marriages and child links on screen, edits included; the family's own when not given.
  married?: readonly { a: string; b: string }[];
  childLinks?: FamilyExport['facts']['child_of'];
  deaths?: Death[];
  people: ReadonlyMap<string, Person>;
  asof?: string;
  snapshot?: Snapshot;
  failed: boolean;
  edited: boolean;
  ownStore?: string;
  // The court family's export file digest, which the page checked before loading it.
  exportSha256?: string;
}) {
  const unclear = !!snapshot?.unclear.length;
  const rows = unclear ? [] : orderLandRows(snapshot?.rows ?? []);
  const names = new Map(Array.from(people, ([id, { name }]) => [id, name]));
  const pathsShown = (snapshot?.paths ?? []).filter(({ owner, tract }) => rows.some((row) => row.owner === owner && row.tract === tract));
  // The papers these paths call for, owners named in the order of the shares table.
  const papers = papersToGather(rows.flatMap((row) => pathsShown.filter(({ owner, tract }) => owner === row.owner && tract === row.tract)), married);
  // The "no other heirs" lines, one set per decedent whose death record is on the papers list.
  const statements = heirStatements(papers.flatMap((paper) => paper.kind === 'death' ? [paper.person] : []),
    pathsShown.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps)), childLinks, [...people.values()]);
  const deathsShown = new Set(pathsShown.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps.map(({ from }) => from))));
  // An own family's heir who died with no marriage entered settles as if no spouse survived.
  const noSpouse = ownStore ? noSpouseLines(deaths, family.facts) : new Map<string, string>();
  // The engine's assumptions for each death these shares pass through, in death order.
  const assumed = deaths.filter(({ person, settled, assumptions }) => settled && deathsShown.has(person)
    && (assumptions?.length || noSpouse.has(person)));
  // A court family's line for what would settle the rest, on the shares' date, as on the land: never
  // for a family typed in here or an edited one, which the export doesn't describe.
  const toSettle = snapshot && !ownStore && !edited ? toSettleOn(family.to_settle, family.facts, snapshot.asof) : new Map<string, string>();
  // What the record's stuck land waits on, the death everything waits on first (land-waiting.ts). It
  // states the record, as the land's card does, so it shows on any date, never for an edited family.
  const waiting = !ownStore && !edited ? landWaiting(family.to_settle, family.facts) : undefined;
  // What an owner's section lists under "Facts still missing".
  function missingFacts(row: (typeof rows)[number]): string {
    const { missing: status } = ownerStatus(row, people.get(row.owner), snapshot!);
    // An owner whose own death was refused keeps the share; the refusal is the missing fact.
    const stopped = row.died_unsettled ? deaths.find(({ person, settled }) => person === row.owner && !settled) : undefined;
    // The line names every tract the estate holds, so it goes in the owner's first section only.
    const settle = row.died_unsettled && rows.find(({ owner }) => owner === row.owner) === row ? toSettle.get(row.owner) : undefined;
    const name = people.get(row.owner)?.name ?? row.owner;
    // A court family's own reasons, naming its people, where its export gives them; else the catalog's.
    const said = stopped && !ownStore ? recordedMessages(family.to_settle, row.owner, stopped.codes) : undefined;
    const reasons = said ? [...said.values()].map((messages) => notWorkedOutFor(name, messages))
      : (stopped?.codes ?? []).map((code) => deathNotWorkedOut(name, code, !!ownStore));
    return [...reasons, settle, status].filter(Boolean).join(' ');
  }
  // An owner whose own death isn't worked out keeps the share with that estate, as on the land bar.
  // The CLI and MCP list no owners on such a date; the worksheet marks the row instead.
  const open = rows.filter((row) => row.died_unsettled).map((row) => people.get(row.owner)?.name ?? row.owner);
  const openLine = open.length === 1 ? `The estate of ${open[0]} is not worked out, so that share stays with the estate.`
    : open.length ? `The estates of ${listed.format(open)} are not worked out, so those shares stay with the estates.` : '';
  const questions = snapshot && rows.length ? lawyerQuestions({
    missingFor: [...new Set(rows.filter((row) => missingFacts(row)).map((row) => people.get(row.owner)?.name ?? row.owner))],
    assumes: assumed.length > 0,
  }) : [];
  return <article class="record-page worksheet" data-worksheet>
    <header class="worksheet-heading">
      {ownStore && <p class="worksheet-private" data-worksheet-private><strong>Private.</strong> This lists your family's owners. Share it only with your lawyer.</p>}
      <p class="case-label">{family.title}{edited && ' · Edited family'}</p>
      <h1 tabIndex={-1}>Worksheet</h1>
      <p>{asof ? <>As of <time dateTime={asof}>{dateText(asof)}</time></> : 'Before any recorded death'}</p>
      <p class="record-label">Relate {family.relate_version} · {ownStore ? 'Rules export' : 'Export'} SHA-256 <code>{ownStore ?? exportSha256}</code></p>
      {ownStore && <p class="own-tract">{family.facts.tracts[0].name}</p>}
      <p data-share-limit>{worksheetLimit}</p>
      {openLine && <p data-worksheet-unsettled>{openLine}</p>}
      {snapshot && !unclear && <ActionBlock class="record-action" onClick={() => window.print()}>Print worksheet</ActionBlock>}
    </header>
    {!snapshot ? <p>{failed ? 'The shares could not be read.' : 'Reading shares'}</p>
      : unclear ? <AsOfRefusal snapshot={snapshot} people={people} codeShown />
      : rows.length === 0 ? <p>No recorded owners.</p>
      : <>
        <table class="record-table worksheet-shares">
          <caption>Owner shares</caption>
          <thead><tr><th scope="col">Owner</th><th scope="col">Share</th><th scope="col">Decimal</th></tr></thead>
          <tbody>{rows.map((row) => <tr key={`${row.tract}/${row.owner}`}>
            <th scope="row">{people.get(row.owner)?.name ?? row.owner}
              {row.died_unsettled && <>{' '}<small class="worksheet-estate">estate not worked out</small></>}</th>
            <td>{row.num}/{row.den}</td>
            <td>{decimal(row)}</td>
          </tr>)}</tbody>
        </table>
        <p class="record-limit">{signatureLimit}</p>
        {ownStore && <p class="record-limit">No sale or gift by an heir is recorded, and deeds are not read.</p>}
        {waiting && <section class="worksheet-waiting" data-settles-most>
          <h2>What the most land waits on</h2>
          <p>In the record:</p>
          <ol>{waiting.worksheet.map((line, index) => <li key={index}>{line}</li>)}</ol>
          <p>Adding one fact can show that another is missing.</p>
        </section>}
        <PapersToGather papers={papers} names={names} />
        <NoOtherHeirs statements={statements} />
        {assumed.length > 0 && <section class="worksheet-assumptions" data-worksheet-assumptions>
          <h2>What these shares assume</h2>
          {assumed.map(({ person, assumptions }) => <div key={person} data-assumptions-for={person}>
            <h3>{people.get(person)?.name ?? person}'s death</h3>
            <ul>{[...(noSpouse.has(person) ? [noSpouse.get(person)!] : []), ...(assumptions ?? [])]
              .map((line) => <li key={line}>{line}</li>)}</ul>
          </div>)}
        </section>}
        {rows.map((row) => {
          const lines = snapshot.paths.find(({ owner, tract }) => owner === row.owner && tract === row.tract)?.lines ?? [];
          const missing = missingFacts(row);
          return <section class="worksheet-owner" data-worksheet-owner={row.owner} key={`${row.tract}/${row.owner}`}>
            <h2>{people.get(row.owner)?.name ?? row.owner} <small>{row.num}/{row.den}</small></h2>
            <div class="worksheet-address"><span>Address ____________________</span><span>Age _____</span></div>
            {lines.map((line, index) => {
              const { start, initial, steps } = line;
              const { transfers, factors, product } = formatPathLine(line, names);
              return <div data-worksheet-line key={index}>
                <h3>Path {index + 1} · {product}</h3>
                <p>{names.get(start) ?? start} · {fraction(initial)}</p>
                {steps.length ? <ol>{steps.map((step, i) => {
                  const { to, statute } = step;
                  return <li key={to}>
                    <p><strong>{names.get(to) ?? to}</strong></p>
                    <p>{transfers[i]}</p>
                    <p>{pathDeathText(step, names)}</p>
                    <StatuteQuote statute={statute} fetchSourcePages={!edited && ownStore === undefined} />
                  </li>;
                })}</ol> : <p>{ownStore ? 'Original holding entered for this family.' : 'Original holding from the court record.'}</p>}
                <p>{factors} = <strong>{product}</strong></p>
              </div>;
            })}
            {missing ? <p data-missing-facts><strong>Facts still missing.</strong> {missing}</p>
              : <p data-missing-facts="none">No living status or estate to confirm for this owner.</p>}
          </section>;
        })}
        {questions.length > 0 && <section class="worksheet-questions" data-worksheet-questions>
          <h2>Questions for your lawyer</h2>
          <ul>{questions.map((question) => <li key={question}>{question}</li>)}</ul>
        </section>}
      </>}
    <LegalHelp />
  </article>;
}
