import { useEffect, useRef, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import { runtimeJobLabels } from './runtime-types.ts';
import type { RuntimeSession } from './runtime-types.ts';
import type { UpdatePage, UpdateSelection, UpdateWork } from './package-update-types.ts';
import type { SessionScope } from './session.ts';

type Props = { session: RuntimeSession; scope?: SessionScope };
const phaseLabels = { blocked: 'Paketwechsel gesperrt', captured: 'Sicherung erstellt', restore_verified: 'Wiederherstellung geprüft', activated: 'Neues Paket aktiviert', admitted: 'Neue Aufträge zugelassen', held: 'Paketwechsel angehalten', aborted: 'Paketwechsel abgebrochen' };
const dispositionLabels = { retained_history: 'Historischer Auftrag bleibt erhalten', held_unknown: 'Unklarer Ausgang: menschliche Klärung erforderlich', reprepare: 'Erneute Vorbereitung möglich', fresh_capture: 'Neue Abfrage beim Anbieter erforderlich', input_revision: 'Überarbeitete Eingabe erforderlich', restage_required: 'Gespeicherten Upload erneut prüfen', refused: 'Aktiver Auftrag wird zurückgehalten' };
export function PackageUpdateView(props: Props) {
  return <Panel key={JSON.stringify([props.session.subject, props.session.service_identity, props.session.csrf])} {...props} />;
}
function Panel({ session, scope }: Props) {
  const [page, setPage] = useState<UpdatePage | null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState(false);
  const [confirmation, setConfirmation] = useState('');
  const [replacements, setReplacements] = useState<Record<string, string>>({});
  const [targets, setTargets] = useState<Record<string, string>>({});
  const request = useRef<AbortController | null>(null);
  const keys = useRef<Record<string, string>>({});
  const current = () => !scope || scope.isCurrent();
  useEffect(() => () => request.current?.abort(), []);
  async function perform(action: (signal: AbortSignal) => Promise<void>) {
    if (!current()) return;
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setBusy(true); setError(false);
    try { await action(controller.signal); }
    catch (cause) {
      if (controller.signal.aborted || request.current !== controller || !current()) return;
      if (cause instanceof RuntimeApiError && cause.status === 401) scope?.unauthorized();
      setError(true);
    } finally { if (!controller.signal.aborted && request.current === controller && current()) setBusy(false); }
  }
  function valid(signal: AbortSignal) { return !signal.aborted && current(); }
  async function load(signal: AbortSignal, more = false) {
    const value = await runtimeApi.packageUpdateStatus(more ? page?.next_cursor : null, more ? page?.update_id : undefined, signal);
    if (!valid(signal)) return;
    if (more && page) {
      if (value.update_id !== page.update_id || value.phase !== page.phase || value.s1_digest !== page.s1_digest || value.total_work_count !== page.total_work_count || value.work.some(row => page.work.some(old => old.job_id === row.job_id))) throw Error('update_page_changed');
      setPage({ ...value, work: [...page.work, ...value.work] });
    } else { setPage(value); setConfirmation(''); setReplacements({}); setTargets({}); }
  }
  const dependencyKey = (dep: UpdateWork['dependencies'][number]) => [dep.kind, dep.profile || '', dep.id].join(':');
  function dependencies(row: UpdateWork) {
    return [...new Map(row.dependencies.filter(dep => dep.kind !== 'stage').map(dep => [dependencyKey(dep), dep])).values()];
  }
  function selections(row: UpdateWork): UpdateSelection[] {
    return dependencies(row).filter(dep => !!targets[row.job_id + ':' + dependencyKey(dep)]?.trim()).map(dep => ({ source_kind: dep.kind as UpdateSelection['source_kind'], source_id: dep.id, target_id: targets[row.job_id + ':' + dependencyKey(dep)].trim(), ...(dep.profile ? { profile: dep.profile } : {}) }));
  }
  async function reprepare(row: UpdateWork, signal: AbortSignal) {
    if (!page) return;
    const selection = selections(row), signature = JSON.stringify([page.update_id, row.job_id, selection]);
    keys.current[signature] ||= crypto.randomUUID();
    const result = await runtimeApi.packageUpdateReprepare(page.update_id, row.job_id, keys.current[signature], session.csrf, selection.length ? selection : undefined, signal);
    if (valid(signal)) setReplacements(previous => ({ ...previous, [row.job_id]: result.new_job_id }));
  }
  const enabled = current();
  return <section aria-label="Kontrollierter Paketwechsel">
    <h3>Kontrollierter Paketwechsel</h3>
    <p>Bestehende Aufträge und Ergebnisse bleiben erhalten. Alte Freigaben werden nicht übertragen. Neue Aufträge erhalten aktuelle Eingaben und benötigen gegebenenfalls eine neue Prüfung.</p>
    <Button kind="tertiary" size="sm" disabled={!enabled || busy} onClick={() => void perform(signal => load(signal))}>Paketwechsel prüfen</Button>
    {enabled && busy && <p role="status">Paketwechsel wird geprüft …</p>}
    {enabled && error && <InlineNotification kind="warning" title="Paketwechsel nicht bestätigt" subtitle="Der aktuelle Zustand oder die erforderliche Berechtigung konnte nicht bestätigt werden. Bitte aktualisieren." hideCloseButton />}
    {enabled && page && <>
      <h4>{phaseLabels[page.phase]}</h4>
      <p>Vorgang <code>{page.update_id}</code></p>
      <details><summary>Geprüfte Pakete und Sicherung</summary><p>Bisheriges Paket <code>{page.pair.source.release_id}</code></p><p>Neues Paket <code>{page.pair.target.release_id}</code></p>
        <p>{page.checkpoint ? 'Sicherung erfasst' : 'Sicherung steht aus'} · {page.restore ? 'Wiederherstellung geprüft' : 'Wiederherstellungsprüfung steht aus'}</p></details>
      {page.phase === 'activated' && <div>
        <p>Die Zulassung ermöglicht neue Aufträge im aktivierten Paket. Zur Bestätigung die angezeigte Vorgangskennung eingeben.</p>
        <label className="runtime-field">Vorgangskennung bestätigen<input value={confirmation} onChange={event => setConfirmation(event.target.value)} /></label>
        <Button size="sm" disabled={busy || confirmation !== page.update_id} onClick={() => void perform(async signal => {
          const value = await runtimeApi.packageUpdateAdmit(page.update_id, session.csrf, signal);
          if (valid(signal) && value.update_id === page.update_id) await load(signal);
        })}>Neue Aufträge zulassen</Button>
      </div>}
      <p>{page.total_work_count} bestehende Aufträge · {page.work.length} angezeigt</p>
      {page.work.map(row => <article key={row.job_id}>
        <h4>{runtimeJobLabels[row.kind]}</h4><p><code>{row.job_id}</code> · {dispositionLabels[row.disposition]}</p>
        {page.admitted && ['reprepare', 'fresh_capture', 'input_revision', 'restage_required'].includes(row.disposition) && !replacements[row.job_id] && !row.new_job_id && <>
          {dependencies(row).map(dep => <label className="runtime-field" key={dependencyKey(dep)}>Neuer Bezug für {dep.id}<input value={targets[row.job_id + ':' + dependencyKey(dep)] || ''} maxLength={128} placeholder="Optional: Kennung des neuen Auftrags oder Eingangs" onChange={event => setTargets(previous => ({ ...previous, [row.job_id + ':' + dependencyKey(dep)]: event.target.value }))} /></label>)}
          <Button kind="tertiary" size="sm" disabled={busy} onClick={() => void perform(signal => reprepare(row, signal))}>{row.disposition === 'fresh_capture' ? 'Neue Anbieterabfrage vorbereiten' : 'Als neuen Auftrag vorbereiten'}</Button>
        </>}
        {(replacements[row.job_id] || row.new_job_id) && <p>Neuer Auftrag <code>{replacements[row.job_id] || row.new_job_id}</code>. Den aktuellen Zustand und erforderliche Freigaben in der Auftragsliste prüfen.</p>}
      </article>)}
      {page.next_cursor && page.work.length < 400 && <Button kind="tertiary" size="sm" disabled={busy} onClick={() => void perform(signal => load(signal, true))}>Weitere bestehende Aufträge laden</Button>}
      {page.next_cursor && page.work.length >= 400 && <p>Die Ansicht ist auf 400 Aufträge begrenzt. Aktualisieren beginnt eine neue Suche.</p>}
    </>}
  </section>;
}
