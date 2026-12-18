import { useEffect, useRef, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import type { NativeManualMeasuredEntry } from './native-manual-measured-result-types.ts';
import type { RuntimeSession } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

type Props = { repository: string; session: RuntimeSession; scope?: SessionScope };
const assessmentLabels = { measured: 'Gemessen', partial: 'Teilweise belegt', findings: 'Befunde', gap: 'Nachweislücke' };
const resultLabels = { pass: 'Bestanden', fail: 'Nicht bestanden', not_evaluated: 'Nicht bewertet' };
const coverageLabels = { complete: 'Vollständig', partial: 'Teilweise', missing: 'Fehlend' };
const levelLabels = { unverified: 'Ungeprüft', integrity_verified: 'Integrität geprüft', provenance_verified: 'Herkunft geprüft', attested: 'Attestiert' };
export function NativeManualMeasuredResultView(props: Props) {
  return <Panel key={JSON.stringify([props.repository, props.session.subject, props.session.service_identity, props.session.csrf])} {...props} />;
}
function Panel({ repository, session, scope }: Props) {
  const [state, setState] = useState<{ rows: NativeManualMeasuredEntry[]; next: string | null; pages: number; loading?: boolean; error?: boolean } | null>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), [repository, session.subject, session.service_identity, session.csrf]);
  const available = !!repository && (!scope || scope.isCurrent());
  async function load(cursor: string | null) {
    if (!available) return;
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setState(previous => ({ rows: cursor ? previous?.rows || [] : [], next: cursor, pages: cursor ? previous?.pages || 0 : 0, loading: true }));
    try {
      const value = await runtimeApi.nativeManualMeasuredResults(repository, cursor, controller.signal);
      if (controller.signal.aborted || request.current !== controller || scope && !scope.isCurrent()) return;
      setState(previous => {
        const rows = cursor ? previous?.rows || [] : [], ids = new Set(rows.map(row => row.intake_job_id));
        const records = new Set(rows.map(row => row.record_reference.id + ':' + (row.conflict_reference?.id || '')));
        if (value.entries.some(row => ids.has(row.intake_job_id) || records.has(row.record_reference.id + ':' + (row.conflict_reference?.id || ''))))
          return { rows, next: cursor, pages: previous?.pages || 0, error: true };
        return { rows: [...rows, ...value.entries], next: value.next_cursor, pages: (cursor ? previous?.pages || 0 : 0) + 1 };
      });
    } catch (error) {
      if (controller.signal.aborted || request.current !== controller || scope && !scope.isCurrent()) return;
      if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized();
      setState(previous => ({ rows: previous?.rows || [], next: cursor, pages: previous?.pages || 0, error: true }));
    }
  }
  return <section aria-label="Aufgenommene Mess- und konsolidierte Bewertungen">
    <h3>Aufgenommene Mess- und konsolidierte Bewertungen</h3>
    <p>Hier erscheinen dauerhaft aufgenommene Messberichte und konsolidierte L1-/Staging-Berichte mit allen 16 technischen Ergebnissen und 16 Nachweisbewertungen. Angezeigt werden die aufgezeichneten Werte. Die Aufnahme bestätigt keine aktuelle Herkunft, keine vollständige Historie und kein offizielles aktuelles Ergebnis. Frische und Governance-Freigabe werden nicht erneuert.</p>
    <Button kind="tertiary" size="sm" disabled={!available || state?.loading} onClick={() => void load(null)}>{state ? 'Messbewertungen aktualisieren' : 'Aufgenommene Messbewertungen laden'}</Button>
    {available && state?.loading && <p role="status">Aufgenommene Messbewertungen werden geladen …</p>}
    {available && state?.error && <InlineNotification kind="warning" title="Messbewertungen nicht verfügbar" subtitle="Die gespeicherten Ergebnisse konnten nicht vollständig geprüft werden. Bitte aktualisieren." hideCloseButton />}
    {available && state && !state.loading && !state.error && !state.rows.length && <p role="status">Keine aufgenommenen Messbewertungen in dieser Suche.</p>}
    {available && state?.rows.map(row => {
      const p = row.recorded_projection, context = p.recorded_context;
      return <article key={row.intake_job_id}>
        <h4>{p.source_kind === 'assess_consolidated' ? 'Konsolidierte L1-/Staging-Bewertung' : 'L1-Messbewertung'}{row.entry_kind === 'conflict' ? ' — abweichende Wiederholung' : ' aufgenommen'}</h4>
        <p>Bericht <code>{row.source_report_job_id}</code> · aufgezeichnet am {row.recorded_report_at}</p>
        <p>Aufgezeichneter Bewertungskontext: Lauf {context.id}, Versuch {context.attempt}, {context.branch}/{context.event} · Commit <code>{context.commit}</code>. Dies ist keine neue unabhängige Bestätigung dieses Kontexts.</p>
        <p>Technik: {p.summary.technical.measured} gemessen · {p.summary.technical.partial} teilweise belegt · {p.summary.technical.findings} mit Befunden · {p.summary.technical.gap} Nachweislücken. Baseline {p.baseline_ref}.</p>
        {row.entry_kind === 'conflict' && <p>Die abweichende Variante wurde nicht als weiteres Bewertungsergebnis übernommen. Angezeigt wird der bewahrte ursprüngliche Datensatz.</p>}
        <details><summary>Alle 16 technischen Ergebnisse und 16 Nachweisbewertungen</summary>
          <table aria-label="Aufgezeichnete technische Messbewertungen"><thead><tr><th>Kontrolle</th><th>Technisches Ergebnis</th></tr></thead><tbody>{p.technical.map(control => <tr key={control.control_id}><td>{control.control_id}</td><td>{assessmentLabels[control.assessment]}</td></tr>)}</tbody></table>
          <table aria-label="Aufgezeichnete Nachweisbewertungen"><thead><tr><th>Kontrolle</th><th>Abdeckung</th><th>Integrität</th><th>Herkunft</th><th>Replay</th><th>Verwahrung</th><th>Attestierung</th><th>Aufgezeichnetes Niveau</th><th>Aufgezeichnete Frische</th></tr></thead><tbody>{p.assurance.map(control => <tr key={control.control_id}>
            <td>{control.control_id}</td><td>{coverageLabels[control.coverage]}</td><td>{resultLabels[control.content_integrity]}</td><td>{resultLabels[control.provenance]}</td><td>{resultLabels[control.replay]}</td><td>{resultLabels[control.custody]}</td><td>{resultLabels[control.attestation]}</td><td>{levelLabels[control.recorded_effective_level]}</td><td>{resultLabels[control.freshness.result]} · {control.freshness.recorded_evaluated_at}{control.freshness.age_seconds !== undefined && control.freshness.age_seconds !== null ? ` · damaliges Alter ${control.freshness.age_seconds} s` : ''}</td>
          </tr>)}</tbody></table>
          <p>Aufgezeichnete Originalbezüge: {p.coverage.measured_original_count} Messoriginale, {p.coverage.staging_original_count} Staging-Originale und {p.coverage.compose_original_count} Compose-Original. {p.scope_unknown_count} unbekannte Prüfumfänge bleiben unbekannt.</p>
          <p>Aufnahmeauftrag <code>{row.intake_job_id}</code> · Bewertungsauftrag <code>{row.source_parent_job_id}</code></p>
          <p>Datensatz SHA-512 <code>{row.record_reference.content_digest.value}</code></p>
          <p>Aufgezeichnetes Modell SHA-512 <code>{row.commitments.model_source_digest}</code> · Eingabebindung SHA-512 <code>{row.commitments.input_binding_digest}</code></p>
        </details>
      </article>;
    })}
    {available && state?.next && state.pages < 20 && <Button kind="tertiary" size="sm" disabled={state.loading} onClick={() => void load(state.next)}>Weitere Messbewertungen laden</Button>}
    {available && state && state.pages >= 20 && state.next && <p>Die Ansicht ist auf 20 Seiten begrenzt. Aktualisieren beginnt eine neue Suche.</p>}
  </section>;
}
