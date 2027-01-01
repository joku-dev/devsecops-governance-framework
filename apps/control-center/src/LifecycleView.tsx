import { useCallback, useEffect, useState } from 'react';
import { Button, InlineNotification, Tag } from '@carbon/react';
import { lifecycleSelection, type LifecycleSelection, type validateLifecycle } from './lifecycle.ts';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import type { RuntimeRepository } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

type History = ReturnType<typeof validateLifecycle>;
const labels = {
  finding_opened: 'Befund eröffnet', observation_added: 'Beobachtung ergänzt', finding_reopened: 'Befund wieder geöffnet',
  finding_closed: 'Abschluss bestätigt', decision_recorded: 'Entscheidung', remediation_recorded: 'Maßnahme',
  exception_recorded: 'Ausnahme', pass: 'Bestanden', fail: 'Abweichung', unknown: 'Unbekannt', not_evaluated: 'Ungeprüft',
  approve: 'Zugestimmt', reject: 'Abgelehnt', revoke: 'Widerruf erfasst',
  planned: 'Geplant', in_progress: 'In Arbeit', completed: 'Ausgeführt', approved: 'Zugestimmt', rejected: 'Abgelehnt',
  withdrawal_recorded: 'Widerruf erfasst', revoked: 'Widerrufen', superseded: 'Ersetzt', expired: 'Abgelaufen',
  scheduled: 'Vorgemerkt', active: 'Wirksam', full: 'Vollständig', partial: 'Teilweise', none: 'Keine',
  not_applicable: 'Nicht zutreffend',
};
const date = new Intl.DateTimeFormat('de-DE', { timeZone: 'UTC', dateStyle: 'medium', timeStyle: 'medium' });
function Time({ value }: { value: string }) {
  return <time dateTime={value}>{date.format(new Date(value))} UTC</time>;
}

function RecordView({ history, selection }: { history: History; selection: LifecycleSelection }) {
  const { events, actions, decisions, exceptions, coverage } = history;
  return <article className="lifecycle-record">
    <div className="runtime-actions">
      <h5>GRS-002</h5>
      <Tag type={history.state === 'closed' ? 'gray' : 'blue'}>{history.state === 'closed' ? 'Abgeschlossen' : 'Offen'}</Tag>
      <span>Stand <Time value={history.asOf} /></span>
    </div>
    <p className="ax-initial-finding">
      Technischer Ausgangsbefund · <strong>{events[0].detail ? labels[events[0].detail] : 'Unbekannt'}</strong>
      <span>Fachlicher Zeitpunkt · <Time value={events[0].effective} /></span>
    </p>
    <div className="lifecycle-columns">
      <section>
        <h6>Maßnahmen und Zustimmung</h6>
        {!actions.length && <p>Keine verknüpfte Maßnahme belegt.</p>}
        {actions.map(a => <div key={a.digest}>
          <p>Testplan · <q>{a.plan}</q></p>
          <p>Umsetzung · <strong>{labels[a.progress]}</strong></p>
          <p>Entscheidung · <strong>{labels[a.authorization]}</strong></p>
          <p>Zuständig · <code>{a.owner}</code></p>
          <p>Frist · <Time value={a.target} /></p>
        </div>)}
        {!decisions.length && <p>Keine verknüpfte Entscheidung.</p>}
      </section>
      <section>
        <h6>Ausnahmen am Stichtag</h6>
        {coverage ? <p>Deckung der offenen Beobachtungen · <strong>{labels[coverage]}</strong></p>
          : <p>Keine Ausnahme belegt.</p>}
        {exceptions.map(e => <p key={e.digest}><strong>{labels[e.status]}</strong><br />
          <Time value={e.start} /> bis <Time value={e.end} /></p>)}
        {exceptions.length > 0 && <p>Eine Ausnahme schließt den Befund nicht.</p>}
      </section>
    </div>
    <h6>Verlauf nach Erfassung</h6>
    <ol className="ax-timeline">{events.map(e => {
      const decision = decisions.find(d => d.digest === e.source);
      const exception = exceptions.find(x => x.digest === e.source);
      const entry = decision ?? exception;
      const detail = entry?.disposition ?? e.detail;
      return <li key={e.digest} data-event={e.kind}>
        <details>
          <summary>
            <strong>{labels[e.kind]}{detail && ' · ' + labels[detail]}</strong>
            <span>Erfasst <Time value={e.recorded} /></span>
          </summary>
          {entry && <p>Status am Stichtag · {labels[entry.status]}</p>}
          <p>Fachlicher Zeitpunkt · <Time value={e.effective} /></p>
          <p>Quelldatensatz · <code>{e.source}</code></p>
          <p>Transaktion · <code>{e.digest}</code></p>
        </details>
      </li>;
    })}</ol>
    <details><summary>Zuordnung und Prüfsummen</summary>
      <p>Befund · <code>{selection.finding}</code></p>
      <p>Beleg · <code>{selection.id}</code></p>
      <p>Inhalt (SHA-512) · <code>{selection.digest}</code></p>
      <p>Letzte Transaktion · <code>{selection.head}</code></p>
    </details>
  </article>;
}

function HistoryRead({ selection, scope, close }: {
  selection: LifecycleSelection; scope?: SessionScope; close: () => void;
}) {
  const [history, setHistory] = useState<History | 'unavailable' | 'busy'>();
  const { repository, id, digest, finding, head } = selection;
  useEffect(() => {
    if (document.hidden || (scope && !scope.isCurrent())) { close(); return; }
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && (!scope || scope.isCurrent());
    const hide = () => { if (document.hidden) { controller.abort(); close(); } };
    document.addEventListener('visibilitychange', hide);
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(30_000)]);
    void runtimeApi.lifecycle({ repository, id, digest, finding, head }, signal).then(value => {
      if (current()) setHistory(value);
    }).catch(error => {
      if (!current()) return;
      const status = error instanceof RuntimeApiError ? error.status : 0;
      setHistory(status === 429 ? 'busy' : 'unavailable');
      if (status === 401) scope?.unauthorized();
    });
    return () => { controller.abort(); document.removeEventListener('visibilitychange', hide); };
  }, [repository, id, digest, finding, head, scope, close]);
  if (!history) return <p role="status">Die Runtime prüft Verlauf und Belege …</p>;
  if (typeof history === 'string') return <InlineNotification kind="warning" hideCloseButton
    title={history === 'busy' ? 'Eine andere Verlaufsprüfung läuft.' : 'Der Verlauf ist nicht bestätigt.'}
    subtitle="Schließe die Ansicht und öffne sie erneut, um die Prüfung zu wiederholen." />;
  return <RecordView history={history} selection={selection} />;
}

export function LifecycleView({ repository, receipts, scope }: {
  repository: RuntimeRepository; receipts: Record<string, unknown>[]; scope?: SessionScope;
}) {
  const [selected, setSelected] = useState('');
  const close = useCallback(() => setSelected(''), []);
  const choices = receipts.map(r => lifecycleSelection(repository, r)).filter(s => s !== null);
  const keys = choices.map(s => JSON.stringify(s));
  const available = keys.includes(selected);
  useEffect(() => {
    if (selected && !available) setSelected('');
  }, [selected, available]);
  if (!choices.length) return null;
  return <section className="runtime-job lifecycle-panel" aria-label="Synthetische Befundverläufe">
    <h3>Befundverläufe</h3>
    <p>Synthetische Testdaten · Report-only. Die Prüfung rekonstruiert den gespeicherten Stand.
      Sie bestätigt weder eine reale Identität noch eine Freigabe.</p>
    {choices.map((item, index) => {
      const key = keys[index];
      const open = selected === key;
      return <div key={key}>
        <Button size="sm" kind="tertiary" aria-expanded={open} onClick={() => setSelected(open ? '' : key)}>
          {open ? 'Verlauf schließen' : 'Verlauf prüfen'} · Beleg {item.id.slice(0, 12)}
        </Button>
        {open && <HistoryRead selection={item} scope={scope} close={close} />}
      </div>;
    })}
  </section>;
}
