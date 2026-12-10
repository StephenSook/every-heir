import type { BothWays as Ways, BothWaysBranch } from '../engine/protocol';
import { leftOutLine } from '../engine/left-out';
import { opinionPage } from './court-families';
import { CodeList } from './RefusalCodes';
import { deathNotWorkedOut, deathOf } from './refusal-text';
import { groupedReasons } from './stop-reasons';
import { messageSentence, notWorkedOutFor, ownWords } from './to-settle-text';

const skippedCode = 'earlier_death_refused';

// "J. W. Davis's estate"; "The estate of a daughter of ..." for a role the record names a person by,
// as deathOf words a death.
function estateOf(name: string) {
  return /^[a-z]/.test(name) || /\)$/.test(name) ? `The estate of ${name}` : `${name}'s estate`;
}

/** Each answer's heading: the widow's choice, or who died first. */
export function branchHeading(ways: Pick<Ways, 'about'>, answer: BothWaysBranch['answer'], person: string,
  name: (id: string) => string) {
  switch (answer) {
    case 'child_part': return `If ${name(ways.about)} took a child's part`;
    case 'dower': return `If ${name(ways.about)} took dower`;
    case 'outlived': return `If ${name(person)} died first`;
    case 'died_first': return `If ${name(ways.about)} died first`;
  }
}

function Branch({ ways, branch, person, name }: { ways: Ways; branch: BothWaysBranch; person: string; name: (id: string) => string }) {
  const heading = branchHeading(ways, branch.answer, person, name);
  if ('refused' in branch) {
    // The answer itself can't be entered or replayed: its own refusal, in the engine's words.
    return <div class="both-ways-branch" data-both-ways-answer={branch.answer}>
      <h3>{heading}</h3>
      <p>The engine stops on this answer.</p>
      {branch.refused.reasons.map(({ reason }, index) => <p key={index}>{reason}</p>)}
      <CodeList codes={branch.refused.detail.codes} />
    </div>;
  }
  const death = branch.deaths.find((entry) => entry.person === person);
  // Who took nothing at the death, in the CLI's words. A survival answer's relative is the heading's
  // own subject, so their line would only say it again.
  const leftOut = branch.leftOut.filter((row) => ways.question !== 'survivorship' || row.person !== ways.about);
  // The first refusal stops the replay. The deaths it skips carry only the marker code.
  const stopped = branch.deaths.filter((entry) => !entry.settled && entry.codes.length > 0);
  const blocker = stopped.find((entry) => entry.codes[0] !== skippedCode);
  const waiting = blocker ? ` waits on ${deathOf(name(blocker.person))}.` : ' is not worked out on this answer.';
  const said = death ? ownWords(death)?.messages : undefined;
  return <div class="both-ways-branch" data-both-ways-answer={branch.answer}>
    <h3>{heading}</h3>
    {death?.settled ? <>
      <p>{estateOf(name(person))} goes to:</p>
      <ul class="both-ways-shares" role="list">{death.shares.map(({ heir, num, den, quote_id }) => {
        const statute = branch.statutes[quote_id];
        return <li key={heir} data-both-ways-heir={heir}>
          <span>{name(heir)}</span> <strong>{num}/{den}</strong>
          {statute && <> <a class="both-ways-law" href={opinionPage(statute.url)} target="_blank" rel="noreferrer">{statute.cite}</a></>}
        </li>;
      })}</ul>
      {leftOut.map((row) => <p key={row.person} data-both-ways-left-out={row.person}>{messageSentence(leftOutLine(row))}</p>)}
    </> : death?.codes[0] === skippedCode ? <p>{deathOf(name(person), true)}{waiting}</p> : <>
      {/* The answer doesn't settle it: the death's own reasons on this answer, as its stop card words them. */}
      <p>{deathOf(name(person), true)} still stops.</p>
      {[...said ?? []].flatMap(([code, messages]) =>
        groupedReasons(code, messages).map((reason, index) => <p key={`${code} ${index}`}>{reason}</p>))}
      {death && <CodeList codes={death.codes} />}
    </>}
    {stopped.filter((entry) => entry.person !== person).map((entry) => {
      const who = name(entry.person);
      if (entry.codes[0] === skippedCode) {
        return <p key={entry.person}>{deathOf(who, true)}{waiting}</p>;
      }
      const messages = ownWords(entry)?.messages;
      return <div key={entry.person}>
        {[...new Set(entry.codes)].map((code) => {
          const reasons = messages?.get(code);
          if (!reasons?.length) return <p key={code}>{deathNotWorkedOut(who, code, false)}</p>;
          if (reasons.length === 1) return <p key={code}>{notWorkedOutFor(who, reasons)}</p>;
          return <div key={code}>
            <p>{deathOf(who, true)} is not worked out on this answer.</p>
            {groupedReasons(code, reasons).map((reason, index) => <p key={index}>{reason}</p>)}
          </div>;
        })}
        <CodeList codes={entry.codes} />
      </div>;
    })}
  </div>;
}

/** The section's title: who died first has two orders of death, an election two answers. */
export function bothWaysTitle(ways: Pick<Ways, 'question'>) {
  return ways.question === 'survivorship' ? 'Both orders of death' : 'Both answers';
}

/** Says plainly that the record decides neither answer, and what would. Survival: a court, or a paper
 * that shows who outlived whom (a date alone may not, if the days overlap). An election: a record of
 * it, without claiming one exists. */
export function undecidedText(ways: Pick<Ways, 'question' | 'about'>, person: string, name: (id: string) => string) {
  if (ways.question === 'survivorship') {
    return `No date in the record shows whether ${name(ways.about)} outlived ${name(person)}, so the record decides `
      + 'neither order. A court could decide it, or a paper that shows who outlived whom, such as the date one of them '
      + "died or a day one was alive after the other's death.";
  }
  return `The record does not show whether ${name(ways.about)} took a child's part or dower, so it decides neither `
    + 'answer. A record of that election, if there is one, would settle it.';
}

// Under a stop card whose death stops on one question with two answers: each answer, side by side,
// worked out by the page's own edit on a copy (both-ways.ts). The record is unchanged.
// aria-label, not aria-labelledby to a useId heading: the axe check crashed Playwright's Firefox on
// the labelled version once an answer was added (a test-tool crash, as in Ask the graph).
export function BothWays({ ways, person, names }: { ways: Ways; person: string; names: ReadonlyMap<string, string> }) {
  const name = (who: string) => names.get(who) ?? who;
  const title = bothWaysTitle(ways);
  return <section class="both-ways" aria-label={title} data-both-ways={person}>
    <h2>{title}</h2>
    <p data-both-ways-undecided>{undecidedText(ways, person, name)}</p>
    <p class="both-ways-note">These are what-ifs, not the record. Each one adds that answer and works the family out again.</p>
    <div class="both-ways-branches">
      {ways.branches.map((branch) => <Branch key={branch.answer} ways={ways} branch={branch} person={person} name={name} />)}
    </div>
  </section>;
}
