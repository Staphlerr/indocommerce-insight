(() => {
  const root = document.querySelector('[data-run-console]');
  if (!root) return;
  const error = root.querySelector('[data-run-error]');
  const set = (name, value) => {
    const node = root.querySelector(`[data-run-metric="${name}"]`);
    if (node) node.textContent = value ?? '—';
  };
  const time = value => new Date(value).toLocaleTimeString([], {hour12: false});
  const cell = (row, value, className = '') => {
    const td = document.createElement('td');
    td.textContent = String(value ?? '—');
    td.className = className;
    row.appendChild(td);
  };
  let finished = false;
  async function refresh() {
    try {
      const response = await fetch(root.dataset.statusUrl, {headers: {'Accept': 'application/json'}, cache: 'no-store'});
      if (!response.ok) throw new Error('Run status is temporarily unavailable. Showing the last received measurements; retrying.');
      const data = await response.json();
      error.classList.add('hidden');
      root.querySelector('[data-run-state]').textContent = data.state;
      const s = data.summary;
      set('commits', `${s.committed ?? 0} / ${s.total ?? 0}`);
      set('retries', s.retries ?? 0); set('p95', `${s.p95_ms ?? 0} ms`); set('unknown', s.unknown ?? 0);
      set('before', s.balance_before); set('after', s.balance_after);
      set('elapsed', s.elapsed_s === undefined ? '—' : `${s.elapsed_s} s`);
      set('rate', s.requests_per_second);
      set('invariant', s.invariant_ok === true ? 'Total balance preserved' : s.invariant_ok === false ? 'Balance mismatch — investigate' : 'Not yet verified');
      const body = root.querySelector('[data-run-attempts]');
      body.replaceChildren();
      for (const attempt of data.attempts) {
        const row = document.createElement('tr');
        cell(row, time(attempt.created_at), 'mono');
        cell(row, String(attempt.request_id).slice(0, 12), 'mono');
        row.title = `${attempt.request_id}: ${attempt.message}`;
        cell(row, attempt.status); cell(row, attempt.retries, 'numeric');
        cell(row, `${Number(attempt.latency_ms).toFixed(1)} ms`, 'numeric'); cell(row, attempt.sqlstate || '—', 'mono');
        body.appendChild(row);
      }
      if (!data.attempts.length) {
        const row = document.createElement('tr'); cell(row, 'No recorded attempts yet.', 'empty-cell'); row.firstChild.colSpan = 6; body.appendChild(row);
      }
      const events = root.querySelector('[data-run-events]'); events.replaceChildren();
      for (const event of data.events) {
        const item = document.createElement('li');
        item.textContent = `${time(event.created_at)} · ${event.kind} ${event.node || ''} — ${event.note || 'Operator observation'}`;
        events.appendChild(item);
      }
      if (!data.events.length) { const item = document.createElement('li'); item.textContent = 'No observations recorded.'; item.className = 'muted'; events.appendChild(item); }
      if (data.state === 'STALE') { error.textContent = 'The runner has not reported recently. It may have stopped or lost database access.'; error.classList.remove('hidden'); }
      if (s.message) { error.textContent = s.message; error.classList.remove('hidden'); }
      finished = ['COMPLETED', 'ERROR'].includes(data.state);
    } catch (exception) {
      error.textContent = exception.message || 'Could not read run status.';
      error.classList.remove('hidden');
    } finally {
      if (!finished) window.setTimeout(refresh, 2000);
    }
  }
  const form = root.querySelector('[data-event-form]');
  form?.addEventListener('submit', async event => {
    event.preventDefault();
    const output = form.querySelector('[data-event-result]');
    const button = form.querySelector('button'); button.disabled = true;
    try {
      const response = await fetch(form.action, {method: 'POST', body: new FormData(form), headers: {'Accept': 'application/json'}});
      const data = await response.json();
      output.textContent = data.message || data.error;
      if (response.ok) { form.querySelector('[name="note"]').value = ''; if (finished) refresh(); }
    } catch { output.textContent = 'Could not confirm the observation was saved. Inspect the timeline before submitting again.'; }
    finally { button.disabled = false; }
  });
  refresh();
})();
