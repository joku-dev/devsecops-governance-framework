import { useEffect, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import { scanSelection } from './measured-case.ts';
import type { ScanSelection, validateMeasuredCase } from './measured-case.ts';
import type { RuntimeJob, RuntimeRepository, RuntimeSession } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

type Props = { job: RuntimeJob; repository?: RuntimeRepository; session: RuntimeSession; scope?: SessionScope };
type Details = ReturnType<typeof validateMeasuredCase>;
const freshnessLabels = { pass: 'Bestanden', fail: 'Nicht bestanden', not_evaluated: 'Nicht bewertet' };

export function MeasuredCaseView({ job, repository, session, scope }: Props) {
  const selected = scanSelection(repository, job);
  if (!selected || session.service_identity || !session.repository_roles[selected.repository]?.includes('operator')) return null;
  const key = JSON.stringify([selected, session.subject, session.csrf, job.updated_at]);
  return <CaseDetails key={key} selected={selected} scope={scope} />;
}

function CaseDetails({ selected, scope }: { selected: ScanSelection; scope?: SessionScope }) {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState<Details | 'busy' | 'unavailable'>();
  const { job, repository, digest, run, commit } = selected;
  useEffect(() => {
    if (!open || (scope && !scope.isCurrent())) return;
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && (!scope || scope.isCurrent());
    const close = () => { if (document.hidden) { controller.abort(); setOpen(false); setValue(undefined); } };
    document.addEventListener('visibilitychange', close);
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(120_000)]);
    void runtimeApi.measuredCase({ job, repository, digest, run, commit }, signal).then(result => {
      if (current()) setValue(result);
    }).catch(error => {
      if (!current()) return;
      const status = error instanceof RuntimeApiError ? error.status : 0;
      setValue(status === 429 ? 'busy' : 'unavailable');
      if (status === 401) scope?.unauthorized();
    });
    return () => { controller.abort(); document.removeEventListener('visibilitychange', close); };
  }, [open, job, repository, digest, run, commit, scope]);

  return <section aria-label="Scanbefund DSCB-L1-REQ-010">
    <Button size="sm" kind="tertiary" aria-expanded={open} onClick={() => { setValue(undefined); setOpen(!open); }}>
      {open ? 'Scanbefund schließen' : 'Scanbefund 010 und Maßnahmen ansehen'}
    </Button>
    {open && !value && <p role="status">Die Runtime prüft den gespeicherten Befund und die Originalbelege …</p>}
    {open && typeof value === 'string' && <InlineNotification kind="warning" hideCloseButton
      title={value === 'busy' ? 'Eine andere Fallprüfung läuft.' : 'Der gespeicherte Befund lässt sich derzeit nicht bestätigen.'}
      subtitle="Schließe die Ansicht und öffne sie erneut, um die Prüfung zu wiederholen." />}
    {open && value && typeof value === 'object' && <>
      <h4>DSCB-L1-REQ-010 · Scanbefund im Report-only-Modus</h4>
      <p>GitHub Actions · Lauf {value.run} · Versuch 1 · main · <code>{value.commit}</code></p>
      <p>{value.references} Scanverweise · Frische im damaligen Bericht · {freshnessLabels[value.freshness]}</p>
      <p>Die aktuelle Frische wurde nicht geprüft. Die Herkunft beim Produzenten ist unbestätigt.</p>
      <h5>Maßnahme oder Ausnahme</h5>
      <p>Für diesen Befund liegt hier keine bestätigte Zuordnung vor. Zuständigkeit und Frist sind unbekannt.</p>
      <p>Für Zustimmung, Ausführung, Abschluss und Wiederöffnung fehlen verknüpfte Belege.
        Der Befund erteilt keine Freigabe und dokumentiert keine Risikoakzeptanz.</p>
    </>}
  </section>;
}
