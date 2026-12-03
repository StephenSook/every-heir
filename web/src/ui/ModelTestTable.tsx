import evidence from '../evidence/model-test.json';

type Score = { right: number; total: number };

const { full, pilot } = evidence.sets;
const score = ({ right, total }: Score) => `${right} of ${total}`;

export function ModelTestTable() {
  return <section class="model-test" data-model-test>
    <table class="record-table">
      <caption>Model test</caption>
      <thead>
        <tr>
          <th scope="col">{full.model}</th>
          <th scope="col">Held-out court figures</th>
          <th scope="col">Reed v. Norman</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row">Alone</th>
          <td>{score(full.held_out.A)}</td>
          <td>{score(full.development.A)}</td>
        </tr>
        <tr>
          <th scope="row">With the graph</th>
          <td>{score(full.held_out.B)}</td>
          <td>{score(full.development.B)}</td>
        </tr>
      </tbody>
    </table>
    <p>Alone, it gave the court's figure on {full.held_out.A.court_figure_stated} held-out answers where
      the recorded facts don't decide one. The right answer there was a refusal.</p>
    <p>Full run: {full.runs} runs, {full.runs_per_case} per case and arm, {'$'}{full.usd}. Pilot: {pilot.runs_per_case} per case
      and arm, alone {score(pilot.held_out.A)}, with the graph {score(pilot.held_out.B)}. Registered
      in <code>{evidence.registration}</code>.</p>
  </section>;
}
