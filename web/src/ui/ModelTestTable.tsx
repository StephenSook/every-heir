import evidence from '../evidence/model-test.json';

type Split = { decided_right: number; decided_total: number; open_refused: number; open_total: number };

const { full, pilot } = evidence.sets;
// Each run is one court family's question to one arm, so the families are the runs over both arms.
const families = full.runs / (2 * full.runs_per_case);
const matchedOf = ({ decided_right, decided_total }: Split) => `${decided_right} of ${decided_total}`;
const stoppedOf = ({ open_refused, open_total }: Split) => `${open_refused} of ${open_total}`;

function ModelTestCard({ heading, score }: { heading: string; score: Split & { stated_where_undecided: number } }) {
  return <article class="model-test-card">
    <h3>{heading}</h3>
    <p class="model-test-model">{full.model}</p>
    <p class="model-test-score model-test-score-lead">
      <strong>{score.stated_where_undecided}</strong> <span>gave a figure the recorded facts don't support</span>
    </p>
    <p class="model-test-score">
      <strong>{stoppedOf(score)}</strong> <span>stopped where the recorded facts don't decide</span>
    </p>
    <p class="model-test-score">
      <strong>{matchedOf(score)}</strong> <span>matched the court where the recorded facts decide</span>
    </p>
  </article>;
}

export function ModelTestTable() {
  const alone = full.held_out.A;
  const graph = full.held_out.B;
  return <section class="model-test" data-model-test>
    <h2>Model test</h2>
    <div class="model-test-cards">
      <ModelTestCard heading="Claude alone" score={alone} />
      <ModelTestCard heading="Claude with the graph" score={graph} />
    </div>
    {/* Where 35, 20 and 15 come from, before the paragraph that uses them. */}
    <p data-model-test-counts>Each arm answered the {evidence.held_out.targets} figures a court decided in
      the {evidence.held_out.families} held-out families {full.runs_per_case} times: {alone.total} answers.
      In {alone.open_total} of them the recorded facts don't decide the share; in the
      other {alone.decided_total} they do.</p>
    <p>In {alone.stated_where_undecided} of the {alone.open_total} answers where the recorded facts don't decide the
      share, Claude alone still printed a number. Each time the number matched the court's, but the facts Claude
      was given don't say who died first, so they don't support any number and the right answer was to stop.
      When Claude entered the same facts into the Relate graph, the engine refused all {graph.open_total} times
      and named the missing fact.</p>
    <p>What was run: Claude answered each of the {families} court families: Reed v. Norman, kept apart, and
      the {evidence.held_out.families} held-out families with a figure a court decided, {full.runs_per_case} times alone and
      {' '}{full.runs_per_case} times with the graph: {full.runs} runs in all, for {'$'}{full.usd} of API use.
      A first pilot asked once each: alone stopped {stoppedOf(pilot.held_out.A)}, with the
      graph {stoppedOf(pilot.held_out.B)}. Reed v. Norman, kept apart: alone {matchedOf(full.development.A)},
      with the graph {matchedOf(full.development.B)}. Registered in <code>{evidence.registration}</code>.</p>
    <details class="record-disclosure">
      <summary>The same numbers as a table</summary>
      <table class="record-table">
        <caption>Answers the recorded facts support</caption>
        <thead>
          <tr>
            <th scope="col">{full.model}, held-out families</th>
            <th scope="col">Alone</th>
            <th scope="col">With the graph</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Matched the court where the recorded facts decide</th>
            <td>{matchedOf(alone)}</td>
            <td>{matchedOf(graph)}</td>
          </tr>
          <tr>
            <th scope="row">Stopped where the recorded facts don't decide</th>
            <td>{stoppedOf(alone)}</td>
            <td>{stoppedOf(graph)}</td>
          </tr>
          <tr>
            <th scope="row">Gave a figure the recorded facts don't support</th>
            <td>{alone.stated_where_undecided}</td>
            <td>{graph.stated_where_undecided}</td>
          </tr>
        </tbody>
      </table>
    </details>
  </section>;
}
