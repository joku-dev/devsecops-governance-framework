import { useEffect, useRef, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import type { NativeManualEntry } from './native-manual-result-types.ts';
import type { RuntimeSession } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

type Props = { repository: string; session: RuntimeSession; scope?: SessionScope };
export function NativeManualResultView(props: Props) {
  return <Panel key={JSON.stringify([props.repository, props.session.subject, props.session.service_identity, props.session.csrf])} {...props} />;
}
function Panel({ repository, session, scope }: Props) {
  const [state, setState] = useState<{ rows: NativeManualEntry[]; next: string | null; loading?: boolean; error?: boolean; pages: number } | null>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), [repository, session.subject, session.service_identity, session.csrf]);
  const available = !!repository && (!scope || scope.isCurrent());
  async function load(cursor: string | null) {
    if (!available) return;
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setState(previous => ({ rows: cursor ? previous?.rows || [] : [], next: cursor, pages: cursor ? previous?.pages || 0 : 0, loading: true }));
    try {
      const value = await runtimeApi.nativeManualResults(repository, cursor, controller.signal);
      if (controller.signal.aborted || request.current !== controller || scope && !scope.isCurrent()) return;
      setState(previous => {
        const rows = cursor ? previous?.rows || [] : [], ids = new Set(rows.map(row => row.intake_job_id));
        if (value.entries.some(row => ids.has(row.intake_job_id))) return { rows, next: cursor, pages: previous?.pages || 0, error: true };
        return { rows: [...rows, ...value.entries], next: value.next_cursor, pages: (cursor ? previous?.pages || 0 : 0)+1 };
      });
    } catch (error) {
      if (controller.signal.aborted || request.current !== controller || scope && !scope.isCurrent()) return;
      if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized();
      setState(previous => ({ rows: previous?.rows || [], next: cursor, pages: previous?.pages || 0, error: true }));
    }
  }
  return <section aria-label="Aufgenommene manuelle Bewertungen">
    <h3>Aufgenommene manuelle Bewertungen</h3>
    <p>Hier erscheinen dauerhaft aufgenommene L1-Bewertungen mit ihren ursprünglichen 16 Ergebnissen. Die Bezüge wurden bei der Aufnahme geprüft. Ein Eintrag bestätigt keine aktuelle Herkunft, Vollständigkeit des Verlaufs oder Governance-Freigabe.</p>
    <Button kind="tertiary" size="sm" disabled={!available || state?.loading} onClick={() => void load(null)}>{state ? 'Bewertungen aktualisieren' : 'Aufgenommene Bewertungen laden'}</Button>
    {available && state?.loading && <p role="status">Aufgenommene Bewertungen werden geladen …</p>}
    {available && state?.error && <InlineNotification kind="warning" title="Bewertungen nicht verfügbar" subtitle="Die gespeicherten Ergebnisse konnten nicht vollständig geprüft werden. Bitte aktualisieren." hideCloseButton />}
    {available && state && !state.loading && !state.error && !state.rows.length && <p role="status">Keine aufgenommenen manuellen Bewertungen in dieser Suche.</p>}
    {available && state?.rows.map(row => <article key={row.intake_job_id}>
      <h4>{row.entry_kind === 'conflict' ? 'Abweichung bei erneuter Aufnahme' : 'Manuelle Bewertung aufgenommen'}</h4>
      <p>Ursprünglicher Bericht: <code>{row.source_report_job_id}</code> · {row.recorded_report_at}</p>
      <p>Ursprüngliches Gesamturteil: {row.decision === 'findings' ? 'Befunde' : 'Keine Befunde in deklarierter Eingabe'}</p>
      <p>Baseline {row.baseline_id} · {row.summary.pass} bestanden · {row.summary.fail} Befunde · {row.summary.not_tested} ungeprüft · {row.summary.not_applicable} nicht anwendbar</p>
      {row.entry_kind === 'conflict' && <p>Die abweichende Variante wurde nicht als weiteres Bewertungsergebnis übernommen. Angezeigt wird der bewahrte ursprüngliche Datensatz.</p>}
      <details><summary>Alle 16 Ergebnisse und Bezüge</summary><table><thead><tr><th>Kontrolle</th><th>Ergebnis</th></tr></thead><tbody>{row.controls.map(control => <tr key={control.control_id}><td>{control.control_id}</td><td>{{ pass: 'Bestanden', fail: 'Befund', not_tested: 'Ungeprüft', not_applicable: 'Nicht anwendbar' }[control.status]}</td></tr>)}</tbody></table>
        <p>Aufnahmeauftrag <code>{row.intake_job_id}</code></p><p>Datensatz SHA-512 <code>{row.record_reference.content_digest.value}</code></p></details>
    </article>)}
    {available && state?.next && state.pages < 20 && <Button kind="tertiary" size="sm" disabled={state.loading} onClick={() => void load(state.next)}>Weitere Bewertungen laden</Button>}
    {available && state && state.pages >= 20 && state.next && <p>Die Ansicht ist auf 20 Seiten begrenzt. Aktualisieren beginnt eine neue Suche.</p>}
  </section>;
}
