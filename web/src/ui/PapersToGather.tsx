import type { ComponentChildren } from 'preact';
import { paperSources, sourcesFor, type Paper, type PaperSource } from './papers';

function Office({ source, children }: { source: PaperSource; children: ComponentChildren }) {
  return <a href={paperSources[source].url} target="_blank" rel="noopener noreferrer">{children}</a>;
}

// Each line leads with its words and ends on its links: on a phone every link is a full-size tap
// target, so no sentence runs on after one.
function Where({ paper }: { paper: Paper }) {
  if (paper.kind === 'marriage') {
    return <>
      <p>If a license was issued, ask <Office source="marriageCounty">the probate court of the county that issued it</Office></p>
      <p>June 1952 to August 1996: also <Office source="marriageState">the state office</Office></p>
    </>;
  }
  const state = <>Ask <Office source="state">the state vital records office</Office> or <Office source="county">a county vital records office</Office></>;
  const older = <>Ask <Office source="older">the county where the death happened</Office> or <Office source="statewide">the Georgia Archives</Office></>;
  if (paper.state && paper.older) {
    return <>
      <p>The death date range crosses 1919, when state records start.</p>
      <p>From 1919: {state}</p>
      <p>Before 1919: {older}</p>
    </>;
  }
  return paper.state ? <p>{state}</p> : <><p>Before 1919, when state records start.</p><p>{older}</p></>;
}

/** The papers to gather for the owner paths on the worksheet, each naming the owners whose paths use it. */
export function PapersToGather({ papers, names }: { papers: readonly Paper[]; names: ReadonlyMap<string, string> }) {
  if (!papers.length) return null;
  const name = (id: string) => names.get(id) ?? id;
  return <section class="worksheet-papers" data-worksheet-papers>
    <h2>Papers to gather</h2>
    <p>Start with these. Not legal advice.</p>
    <p>The offices named are Georgia's, for deaths and marriages in Georgia.</p>
    <ul>{papers.map((paper) => {
      const key = paper.kind === 'death' ? `death:${paper.person}` : `marriage:${paper.spouses.join('+')}`;
      return <li key={key} data-paper={key}>
        <p><strong>{paper.kind === 'death' ? `Death certificate: ${name(paper.person)}` : `Marriage record: ${paper.spouses.map(name).join(' and ')}`}</strong></p>
        <p data-paper-owners>On the paths of {paper.owners.map(name).join(' · ')}</p>
        <Where paper={paper} />
      </li>;
    })}</ul>
    <p>Estate papers go to <Office source="probate">the probate court in the county where the person lived</Office></p>
    <p>For someone who lived outside Georgia: <Office source="probateElsewhere">the county where the land is</Office></p>
    <details class="worksheet-sources">
      <summary>Sources</summary>
      <ul>{sourcesFor(papers).map((key) => {
        const { publisher, quote, url } = paperSources[key];
        return <li key={key} data-paper-source={key}><a href={url} target="_blank" rel="noopener noreferrer">{publisher}</a>: "{quote}"</li>;
      })}</ul>
      <p>Read December 5, 2026.</p>
    </details>
  </section>;
}
