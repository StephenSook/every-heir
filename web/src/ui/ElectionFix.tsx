export type Election = 'child_part' | 'dower';
export type RecordElection = { busy: boolean; record: (election: Election) => void };

// Under a stop card's "add the election" fix: the election the record states, chosen, then added as an
// edit (record_election). Nothing is chosen at first, so the user picks what the record says.
export function ElectionFix({ person, busy, record }: RecordElection & { person: string }) {
  function submit(event: SubmitEvent & { currentTarget: HTMLFormElement }) {
    event.preventDefault();
    if (busy) return;
    const value = new FormData(event.currentTarget).get('election');
    if (value === 'child_part' || value === 'dower') record(value);
  }

  return <form class="land-stop-fix" data-election-fix={person} onSubmit={submit}>
    <label>Election <select name="election" required>
      <option value="">Choose</option>
      <option value="child_part">Child's part</option>
      <option value="dower">Dower</option>
    </select></label>
    <button type="submit" aria-disabled={busy}>{busy ? 'Replaying' : 'Add election'}</button>
  </form>;
}
