import { useState } from 'react';
import type { RecordedMeasuredProjection } from './native-manual-measured-result-types.ts';

export const resultLabels = { pass: 'Bestanden', fail: 'Nicht bestanden', not_evaluated: 'Nicht bewertet' };
const coverageLabels = { complete: 'Vollständig', partial: 'Teilweise', missing: 'Fehlend' };
export const levelLabels = { unverified: 'Ungeprüft', integrity_verified: 'Integrität geprüft', provenance_verified: 'Herkunft geprüft', attested: 'Attestiert' };

type Control = RecordedMeasuredProjection['assurance'][number];

export function MeasuredEvidenceDetails({ control }: { control: Control }) {
  const missing = control.evidence.filter(item => item.status === 'missing').length;
  const [open, setOpen] = useState(false);
  const summary = `${coverageLabels[control.coverage]} · Pflichtbelege ${control.evidence.length - missing}/${control.evidence.length}`;
  return <details onToggle={event => setOpen(event.currentTarget.open)}>
    <summary aria-label={`Belege für ${control.control_id} · ${summary}`}>{summary}</summary>
    {open && <>
      <p>Offene Prüfumfänge im Bericht · {control.missing_scope_count}</p>
      <ul>{control.evidence.map(item => <li key={item.ordinal}>
        <strong>Pflichtbeleg {item.ordinal} · {item.status === 'present' ? 'Vorhanden' : 'Fehlt'}</strong>
        <dl>
          <dt>Aufgezeichneter Vertrauensstand</dt><dd>{levelLabels[item.recorded_effective_level]}</dd>
          <dt>Integrität</dt><dd>{resultLabels[item.content_integrity]}</dd>
          <dt>Herkunft</dt><dd>{resultLabels[item.provenance]}</dd>
          <dt>Replay</dt><dd>{resultLabels[item.replay]}</dd>
          <dt>Verwahrung</dt><dd>{resultLabels[item.custody]}</dd>
          <dt>Attestierung</dt><dd>{resultLabels[item.attestation]}</dd>
          <dt>Frische bei der Prüfung</dt><dd>{resultLabels[item.freshness.result]} · {item.freshness.recorded_evaluated_at}</dd>
        </dl>
      </li>)}</ul>
    </>}
  </details>;
}
