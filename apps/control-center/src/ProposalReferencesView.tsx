import { useEffect, useRef, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { NativeResultView } from './NativeResultView.tsx';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import type { ProposalReference } from './proposal-reference-types.ts';
import type { RuntimeJob, RuntimeSession, RuntimeReportArtifact } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

type BrowseState = { binding: string; rows: ProposalReference[]; next: string | null; loading?: boolean; error?: string };
type SelectionState = { binding: string; id: string; job?: RuntimeJob; loading?: boolean; error?: string };

type Props = { repository: string; session: RuntimeSession; scope?: SessionScope };

export function ProposalReferencesView(props: Props) {
  // Remount the private browse state on each repository/principal/session change.
  // Returning to an earlier identity must not revive its cursor or selection.
  const key = JSON.stringify([props.session.subject, props.session.service_identity, props.session.csrf, props.repository]);
  return <ProposalReferencesPanel key={key} {...props} />;
}

function ProposalReferencesPanel({ repository, session, scope }: Props) {
  const binding = JSON.stringify([session.subject, session.service_identity, repository]);
  const current = useRef(binding); current.current = binding;
  const pageRequest = useRef<AbortController | null>(null), selectionRequest = useRef<AbortController | null>(null);
  const [browse, setBrowse] = useState<BrowseState | null>(null);
  const [selection, setSelection] = useState<SelectionState | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  useEffect(() => () => { pageRequest.current?.abort(); selectionRequest.current?.abort(); }, [binding]);
  const available = !!repository && (!scope || scope.isCurrent());
  const visible = available && browse?.binding === binding ? browse : null;
  const selected = available && selection?.binding === binding ? selection : null;
  const live = (controller: AbortController) => !controller.signal.aborted && current.current === binding && (!scope || scope.isCurrent());
  const failed = (error: unknown) => { if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized(); };

  const page = async (cursor: string | null) => {
    if (!available) return;
    pageRequest.current?.abort(); const controller = new AbortController(); pageRequest.current = controller;
    if (cursor === null) { selectionRequest.current?.abort(); setSelection(null); setDownloadError(null); }
    setBrowse(previous => ({ binding, rows: cursor && previous?.binding === binding ? previous.rows : [], next: cursor, loading: true }));
    try {
      const value = await runtimeApi.proposalReferences(repository, cursor, controller.signal);
      if (!live(controller) || pageRequest.current !== controller) return;
      setBrowse(previous => {
        const rows = cursor && previous?.binding === binding ? previous.rows : [];
        const ids = new Set(rows.map(row => row.job_id));
        if (value.references.some(row => ids.has(row.job_id))) return { binding, rows, next: cursor, error: 'Die Vorschlagsbezüge haben sich überlappt. Bitte die Suche aktualisieren.' };
        return { binding, rows: [...rows, ...value.references], next: value.next_cursor };
      });
    } catch (error) {
      if (!live(controller) || pageRequest.current !== controller) return;
      failed(error); setBrowse(previous => ({ binding, rows: previous?.binding === binding ? previous.rows : [], next: cursor, error: 'Die gespeicherten Vorschlagsbezüge konnten nicht geladen werden.' }));
    }
  };
  const open = async (ref: ProposalReference) => {
    if (!available) return;
    selectionRequest.current?.abort(); const controller = new AbortController(); selectionRequest.current = controller;
    setDownloadError(null); setSelection({ binding, id: ref.job_id, loading: true });
    try {
      const job = await runtimeApi.proposalReferenceJob(ref, controller.signal);
      if (live(controller) && selectionRequest.current === controller) setSelection({ binding, id: ref.job_id, job });
    } catch (error) {
      if (!live(controller) || selectionRequest.current !== controller) return;
      failed(error); setSelection({ binding, id: ref.job_id, error: 'Der ausgewählte Vorschlag konnte nicht an den gespeicherten Bezug gebunden werden. Bitte die Suche aktualisieren.' });
    }
  };
  const download = async (job: RuntimeJob, name: RuntimeReportArtifact) => {
    const controller = selectionRequest.current;
    if (!available || !controller || controller.signal.aborted) return;
    try {
      const blob = await runtimeApi.reportArtifact(job.id, name);
      if (current.current !== binding || scope && !scope.isCurrent() || selectionRequest.current !== controller || controller.signal.aborted) return;
      const url = URL.createObjectURL(blob), anchor = document.createElement('a');
      try { anchor.href = url; anchor.download = 'axiom-' + job.id + '-' + name; anchor.click(); }
      finally { URL.revokeObjectURL(url); }
    } catch (error) {
      if (current.current !== binding || scope && !scope.isCurrent() || selectionRequest.current !== controller || controller.signal.aborted) return;
      failed(error); setDownloadError('Der gespeicherte Bericht konnte nicht geprüft und heruntergeladen werden.');
    }
  };
  return <section aria-label="Gespeicherte Vorschläge suchen">
    <h3>Gespeicherte Vorschläge</h3>
    <p>Hier finden Sie auch ältere Vorschläge. Der Berichtsinhalt und sein Profil werden beim Öffnen geprüft. Aktualisieren Sie die Suche, um inzwischen abgeschlossene Aufträge einzubeziehen.</p>
    <Button kind="tertiary" size="sm" disabled={!available || visible?.loading} onClick={() => void page(null)}>{visible ? 'Vorschlagssuche aktualisieren' : 'Gespeicherte Vorschläge suchen'}</Button>
    {visible?.loading && <p role="status">Gespeicherte Vorschlagsbezüge werden geladen …</p>}
    {visible?.error && <InlineNotification kind="warning" title="Vorschlagssuche nicht verfügbar" subtitle={visible.error} hideCloseButton />}
    {visible && !visible.loading && !visible.error && !visible.rows.length && <p role="status">In dieser Suche sind keine weiteren Vorschlagsbezüge verfügbar.</p>}
    {visible && visible.rows.length > 0 && <table><caption>Gespeicherte Vorschlagsbezüge · Berichtsinhalt ungeprüft</caption><thead><tr><th>Auftrag</th><th>Angelegt</th><th>Aktualisiert</th><th>Öffnen</th></tr></thead><tbody>
      {visible.rows.map(ref => <tr key={ref.job_id}><td><code>{ref.job_id}</code></td><td>{ref.recorded_created_at}</td><td>{ref.recorded_updated_at}</td><td><Button kind="ghost" size="sm" onClick={() => void open(ref)}>Vorschlag öffnen</Button></td></tr>)}
    </tbody></table>}
    {visible?.next && <Button kind="tertiary" size="sm" disabled={visible.loading} onClick={() => void page(visible.next)}>Weitere Vorschläge laden</Button>}
    {selected && <section aria-label="Ausgewählten Vorschlag ansehen">
      <h4>Gespeicherter Vorschlag <code>{selected.id}</code></h4>
      <Button kind="ghost" size="sm" onClick={() => { selectionRequest.current?.abort(); setSelection(null); setDownloadError(null); }}>Auswahl schließen</Button>
      {selected.loading && <p role="status">Vorschlag wird geprüft …</p>}
      {selected.error && <InlineNotification kind="warning" title="Vorschlag nicht verfügbar" subtitle={selected.error} hideCloseButton />}
      {selected.job && <><NativeResultView job={selected.job} session={session} scope={scope} />
        <p>Die Auswahl bestätigt keinen offiziellen Ergebnisstand. Der vorhandene Berichtsleser prüft den tatsächlichen gespeicherten Vertrag; unpassende oder beschädigte Berichte werden abgewiesen.</p>
        <Button kind="tertiary" size="sm" onClick={() => void download(selected.job!, 'report.md')}>Gespeicherten Bericht herunterladen</Button>
        <Button kind="tertiary" size="sm" onClick={() => void download(selected.job!, 'assessment.json')}>Gespeicherte Bewertung herunterladen</Button>
      </>}
      {downloadError && <InlineNotification kind="warning" title="Download nicht verfügbar" subtitle={downloadError} hideCloseButton />}
    </section>}
  </section>;
}
