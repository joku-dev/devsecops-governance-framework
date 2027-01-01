import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import { Button, Dropdown, Header, HeaderName, InlineNotification, Search, Tab, TabList, TabPanel, TabPanels, Tabs, Table, TableBody, TableCell, TableContainer, TableHead, TableHeader, TableRow, Theme } from '@carbon/react';
import { api, ApiError } from './api.ts';
import { RuntimeView } from './RuntimeView.tsx';
import { Overview } from './Overview.tsx';
import { ControlView } from './ControlView.tsx';
import { EmptyState, ErrorState, EvaluationCard, LoadingState, RunContext, SourceReference, StatusTag } from './components.tsx';
import { dateTime, measuredStatus, parseRoute, routeHash } from './presentation.ts';
import { loginErrorMessage } from './session.ts';
import { useSession } from './useSession.ts';
import type { Route } from './presentation.ts';
import type { SessionScope } from './session.ts';
import type { Meta, RepositoriesResponse, RepositoryDetail, RepositoryResponse, RepositorySummary } from './types.ts';

const filterOptions = [
  { id: 'all', label: 'Alle Bewertungen' }, { id: 'measured', label: 'Technisch belegt' },
  { id: 'partial', label: 'Teilweise belegt' }, { id: 'findings', label: 'Befunde offen' }, { id: 'gap', label: 'Nachweis fehlt' },
];

function useRoute() {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash));
  useEffect(() => {
    const change = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  const navigate = useCallback((next: Route, replace = false) => {
    if (replace) { window.history.replaceState(null, '', routeHash(next)); setRoute(next); }
    else if (window.location.hash !== routeHash(next)) window.location.hash = routeHash(next);
  }, []);
  return [route, navigate] as const;
}

function RepoNavigator({ repositories, selected, onSelect }: { repositories: RepositorySummary[]; selected: string | null; onSelect: (id: string) => void }) {
  const [query, setQuery] = useState('');
  const visible = repositories.filter(repo => repo.repository_id.toLowerCase().includes(query.trim().toLowerCase()));
  return <aside className="repository-navigator" aria-label="Repository auswählen">
    <div className="navigator-heading"><span className="eyebrow">Repositories</span><span>{repositories.length}</span></div>
    <Search id="repository-search" labelText="Repository suchen" placeholder="Repository suchen" closeButtonLabelText="Suche löschen" size="md" value={query} onChange={event => setQuery(event.target.value)} />
    <nav aria-label="Erfasste Repositories"><ul className="repository-list">{visible.map(repo => {
      const [owner, name] = repo.repository_id.split('/');
      return <li key={repo.repository_id}><button className="repository-button" aria-current={repo.repository_id === selected ? 'page' : undefined} onClick={() => onSelect(repo.repository_id)}><span className="repo-owner">{owner}</span><strong>{name}</strong><span className="repo-availability">{repo.measured_l1 ? 'Gemessene L1-Controls vorhanden' : 'Offizielle Ergebnisstände'}</span><span className="repo-arrow" aria-hidden="true">→</span></button></li>;
    })}</ul></nav>
    {!visible.length && <p className="navigator-empty" role="status">Kein Repository zur Suche gefunden.</p>}
    <div className="navigator-note"><span className="eyebrow">Datenumfang</span><p>Angenommene öffentliche Ergebnisse und gespeicherte Messungen.</p><p>Keine Live-Abfrage der Consumer.</p></div>
  </aside>;
}

function ProjectionMeta({ meta }: { meta: Meta }) {
  return <div className="projection-meta"><span>Snapshot in API geladen: {dateTime(meta.loaded_at)}</span><span>{meta.source_revision && meta.source_revision_verified ? <>Datenbasis <code title={meta.source_revision}>{meta.source_revision.slice(0, 12)}</code></> : 'Quellrevision nicht verifiziert verfügbar'}</span></div>;
}

function Controls({ repository, route, navigate, refresh, retry, scope }: { repository: RepositoryDetail; route: Route; navigate: (route: Route) => void; refresh: number; retry: () => void; scope: SessionScope }) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState(filterOptions[0]);
  const lastButton = useRef<HTMLButtonElement | null>(null);
  const assessment = repository.measured_l1;
  if (!assessment) return <EmptyState title="Keine gemessene L1-Bewertung erfasst">Für dieses Repository ist keine Messung in der bereitgestellten Projektion vorhanden. Offizielle Ergebnisse bleiben als eigene Aussagen verfügbar.</EmptyState>;
  const controls = assessment.controls.filter(control => (filter.id === 'all' || control.assessment === filter.id)
    && `${control.control_id} ${control.title} ${control.observation} ${control.remaining} ${control.tools.join(' ')}`.toLowerCase().includes(query.trim().toLowerCase()));
  const mismatch = Object.values(repository.official_results).some(result => result && result.commit_id !== assessment.run.commit);

  const close = () => {
    navigate({ ...route, controlId: null });
    requestAnimationFrame(() => lastButton.current?.focus());
  };

  return <div className="controls-workspace">
    <section className="measured-context">
      <div className="section-heading"><div><span className="eyebrow">Eigener Messstand</span><h3 id="measurement-title" tabIndex={-1}>Gemessene L1-Controls</h3></div><span className="mode-label">{assessment.enforcement}</span></div>
      <p className="section-intro">Technische Nachweise aus einem konkreten Messlauf. Diese Bewertung ersetzt den offiziellen Governance-Stand nicht.</p>
      <RunContext run={assessment.run} baseline={assessment.reference_baseline} />
      {mismatch && <InlineNotification kind="warning" title="Unterschiedliche Softwarestände" subtitle="Mindestens ein offizielles Ergebnis gehört zu einem anderen Commit als diese Messung. Die Stände bilden keine gemeinsame Freigabe." hideCloseButton />}
    </section>
    <section className="control-list-section" aria-labelledby="control-list-title">
      <div className="control-toolbar"><div><h3 id="control-list-title">Kontrollen und Nachweislage</h3><p className="muted" role="status">{controls.length} von {assessment.controls.length} Kontrollen</p></div><div className="control-filters"><Search id="control-search" labelText="Kontrolle suchen" placeholder="ID, Kontrolle oder Prüfmittel" closeButtonLabelText="Suche löschen" size="md" value={query} onChange={event => setQuery(event.target.value)} /><Dropdown id="control-filter" titleText="Bewertung filtern" hideLabel label="Bewertung filtern" size="md" items={filterOptions} itemToString={item => item?.label || ''} selectedItem={filter} onChange={({ selectedItem }) => { if (selectedItem) setFilter(selectedItem); }} /></div></div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Gemessene Controls, bei Bedarf horizontal scrollen"><TableContainer><Table size="lg" aria-label="Gemessene L1-Controls"><TableHead><TableRow><TableHeader>Control</TableHeader><TableHeader>Gemessene Bewertung</TableHeader><TableHeader>Nachweisreferenzen</TableHeader></TableRow></TableHead><TableBody>{controls.map(control => <TableRow key={control.control_id} className={route.controlId === control.control_id ? 'selected-control' : undefined}><TableCell><button className="control-select" aria-pressed={route.controlId === control.control_id} onClick={event => { lastButton.current = event.currentTarget; navigate({ ...route, section: 'controls', controlId: control.control_id }); }}><span className="mono">{control.control_id}</span><strong>{control.title}</strong></button></TableCell><TableCell><StatusTag status={measuredStatus(control.assessment)} /></TableCell><TableCell><span className="evidence-count">{control.evidence_refs.length}<span className="muted"> gespeicherte Referenzen</span></span></TableCell></TableRow>)}</TableBody></Table></TableContainer></div>
      {!controls.length && <EmptyState title="Keine Kontrollen für diese Auswahl">Suche oder Bewertungsfilter ändern. Der gespeicherte Messbestand bleibt unverändert.</EmptyState>}
    </section>
    {route.controlId && <ControlView key={`${repository.repository_id}:${route.controlId}`} repositoryId={repository.repository_id} controlId={route.controlId} expected={assessment} refresh={refresh} onClose={close} onRetry={retry} scope={scope} />}
    {!route.controlId && <p className="selection-hint">Eine Kontrolle auswählen, um Beobachtung, Prüfgrenzen und die gebundenen Nachweise zu öffnen.</p>}
    <div className="measured-source"><SourceReference source={assessment.source} label="Vollständige Messbewertung als Quelle öffnen" /></div>
  </div>;
}

function RepositoryWorkspace({ id, route, navigate, refresh, retry, scope }: { id: string; route: Route; navigate: (route: Route) => void; refresh: number; retry: () => void; scope: SessionScope }) {
  const focusMeasurement = useRef(false);
  useEffect(() => {
    if (focusMeasurement.current && route.section === 'controls' && !route.controlId) {
      document.getElementById('measurement-title')?.focus();
    }
    focusMeasurement.current = false;
  }, [route]);
  const [state, setState] = useState<{ data?: RepositoryResponse; error?: Error }>({});
  useEffect(() => {
    const controller = new AbortController(); setState({});
    api.repository(id, controller.signal).then(data => {
      if (!controller.signal.aborted && scope.isCurrent()) setState({ data });
    }).catch(error => {
      if (controller.signal.aborted || !scope.isCurrent()) return;
      if (error instanceof ApiError && error.status === 401) { scope.unauthorized(); return; }
      setState({ error: error instanceof Error ? error : new Error('Repository konnte nicht geladen werden.') });
    });
    return () => controller.abort();
  }, [id, refresh, scope]);
  if (state.error) return <ErrorState error={state.error} retry={retry} />;
  if (!state.data) return <LoadingState />;
  const repo = state.data.repository;
  return <article className="repository-workspace" aria-labelledby="repository-title">
    <Overview repository={repo} meta={state.data.meta} onControls={() => {
      if (route.section === 'controls' && !route.controlId) {
        document.getElementById('measurement-title')?.focus();
        return;
      }
      focusMeasurement.current = true;
      navigate({ repositoryId: id, section: 'controls', controlId: null });
    }} />
    <Tabs selectedIndex={route.section === 'controls' ? 1 : 0} onChange={({ selectedIndex }) => navigate({ repositoryId: id, section: selectedIndex === 1 ? 'controls' : 'results', controlId: null })}>
      <TabList aria-label="Repository-Ansichten" contained><Tab>Offizielle Ergebnisse</Tab><Tab>Gemessene L1-Controls</Tab></TabList>
      <TabPanels><TabPanel><div className="results-section"><div className="section-heading"><div><span className="eyebrow">Angenommene Ergebnisse</span><h3>Governance nach Domäne</h3></div></div><p className="section-intro">Die Domänen können unterschiedliche Runs, Baselines und Zeitstände haben.</p><div className="evaluation-grid"><EvaluationCard domain="DevSecOps" result={repo.official_results.devsecops} /><EvaluationCard domain="Architektur" result={repo.official_results.architecture} /></div><div className="context-footnote"><span aria-hidden="true">i</span><p>Ein Governance-PASS ist keine allgemeine Produktionsfreigabe. Trust und Replay bleiben getrennte Aussagen; das Alter eines Ergebnisses ist keine neu berechnete Freshness-Bewertung.</p></div></div></TabPanel><TabPanel><Controls repository={repo} route={route} navigate={navigate} refresh={refresh} retry={retry} scope={scope} /></TabPanel></TabPanels>
    </Tabs>
    <ProjectionMeta meta={state.data.meta} />
  </article>;
}

function RepositoryApplication({ protectedMode, scope }: { protectedMode: boolean; scope: SessionScope }) {
  const [state, setState] = useState<{ data?: RepositoriesResponse; error?: Error }>({});
  const [refresh, setRefresh] = useState(0);
  const [route, navigate] = useRoute();
  const retry = () => setRefresh(value => value + 1);

  useEffect(() => {
    const controller = new AbortController(); setState({});
    api.repositories(controller.signal).then(data => {
      if (!controller.signal.aborted && scope.isCurrent()) setState({ data });
    }).catch(error => {
      if (controller.signal.aborted || !scope.isCurrent()) return;
      if (error instanceof ApiError && error.status === 401) { scope.unauthorized(); return; }
      setState({ error: error instanceof Error ? error : new Error('Repository-Liste konnte nicht geladen werden.') });
    });
    return () => controller.abort();
  }, [refresh, scope]);

  useEffect(() => {
    if (state.data && !route.repositoryId && state.data.repositories.length) {
      const initial = state.data.repositories.find(repo => repo.measured_l1) || state.data.repositories[0];
      navigate({ repositoryId: initial.repository_id, section: 'results', controlId: null }, true);
    }
  }, [state.data, route.repositoryId, navigate]);

  return <>
      <div className="page-heading"><div><h1>Repositories</h1></div><Button kind="tertiary" size="md" onClick={retry} disabled={!state.data && !state.error}>Ansicht aktualisieren</Button></div>
      {state.error ? <ErrorState error={state.error} retry={retry} /> : !state.data ? <LoadingState label="Repository-Verzeichnis wird geladen …" /> : !state.data.repositories.length ? protectedMode
        ? <EmptyState title="Keine Repositories freigegeben">Die Anmeldung ist gültig. Für dieses Konto liefert der Server keine lesbaren Repositories. Bitte die zuständige Administration um eine Repository-Freigabe bitten.</EmptyState>
        : <EmptyState title="Keine Repositories erfasst">Die API hat ein gültiges, leeres öffentliches Repository-Verzeichnis geliefert.</EmptyState>
        : <div className="workspace-layout"><RepoNavigator repositories={state.data.repositories} selected={route.repositoryId} onSelect={id => navigate({ repositoryId: id, section: 'results', controlId: null })} /><div className="workspace-main">{route.repositoryId && <RepositoryWorkspace key={route.repositoryId} id={route.repositoryId} route={route} navigate={navigate} refresh={refresh} retry={retry} scope={scope} />}</div></div>}
  </>;
}

function SessionScreen({ identity, loginError }: { identity: ReturnType<typeof useSession>; loginError: string | null }) {
  const { state, login, logout, check } = identity;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (state.kind !== 'checking' && state.kind !== 'logging_out') heading.current?.focus({ preventScroll: true });
  }, [state.kind]);
  if (state.kind === 'checking') return <LoadingState label="Anmeldestatus wird geprüft …" />;
  if (state.kind === 'logging_out') return <LoadingState label="Sitzung wird beendet …" />;
  if (state.kind === 'error') return <ErrorState error={state.error} retry={() => void check()} />;
  if (state.kind === 'logout_failed') return <section className="session-panel state-panel" aria-labelledby="session-title">
    <span className="eyebrow">Anmeldung</span><h1 id="session-title" ref={heading} tabIndex={-1}>Abmeldung nicht bestätigt</h1>
    <p>Die Repository-Ansicht ist geschlossen. Der Server konnte das Ende der Sitzung noch nicht bestätigen.</p>
    <InlineNotification kind="error" title="Abmeldung fehlgeschlagen" subtitle={state.error.message} hideCloseButton />
    <Button onClick={() => void logout()}>Abmeldung erneut versuchen</Button>
  </section>;
  const reason = state.kind === 'signed_out' ? state.reason : null;
  return <section className="session-panel state-panel" aria-labelledby="session-title">
    <span className="eyebrow">AXIOM Control Center</span>
    <h1 id="session-title" ref={heading} tabIndex={-1}>{reason === 'expired' ? 'Sitzung abgelaufen' : reason === 'logged_out' ? 'Abgemeldet' : 'Anmelden'}</h1>
    <p>{reason === 'expired' ? 'Bitte melde dich erneut an, um deine freigegebenen Repositories zu öffnen.' : reason === 'logged_out' ? 'Deine Control-Center-Sitzung ist beendet. Eine Sitzung beim Anmeldedienst kann weiterhin bestehen.' : 'Melde dich mit deinem Konto an. Die freigegebenen Repositories werden anschließend vom Server bereitgestellt.'}</p>
    {!reason && loginError && <InlineNotification kind="error" title="Anmeldung nicht abgeschlossen" subtitle={loginError} hideCloseButton />}
    <Button onClick={login}>Mit Organisationskonto anmelden</Button>
    <p className="fine-print">Governance-Ergebnisse und freigegebene Arbeitsbereiche öffnen.</p>
  </section>;
}

export default function App() {
  const identity = useSession();
  const { state, scope } = identity;
  const [, routeChanged] = useReducer((generation: number) => generation + 1, 0);
  const runtimeMode = window.location.hash === '#runtime';
  useEffect(() => {
    const change = () => routeChanged();
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  const [loginError] = useState(() => loginErrorMessage(window.location.search));
  const session = state.kind === 'ready' ? state.session : null;
  const allowed = session && (session.mode === 'public' || session.authenticated);

  return <Theme theme="g10"><div className="control-center">
    <a href="#main-content" className="skip-link" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus(); }}>Zum Inhalt</a>
    <Header aria-label="AXIOM Control Center" className="axiom-header"><HeaderName href="#repositories" prefix="">
      <svg className="axiom-sign" width="25" height="28" viewBox="0 0 25 28" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="3.5">
        <path d="M3 26 17 2M8 2l14 24M2 19h21" />
      </svg>AXIOM<span className="header-divider" /><span className="header-product">Control Center · V2.1</span></HeaderName>
      {session?.authenticated ? <div className="header-account" aria-label="Aktuelle Sitzung"><span className="account-name" title={session.user.display_name}>{session.user.display_name || 'Angemeldet'}</span><Button kind="ghost" size="sm" onClick={() => void identity.logout()}>Abmelden</Button></div>
        : session?.mode === 'public' ? <div className="header-status"><span className="public-mode">Öffentliche Ansicht</span><span className="snapshot-label">Gespeicherte öffentliche Ergebnisse</span></div>
          : <div className="header-status"><span>{state.kind === 'checking' ? 'Sitzung wird geprüft' : state.kind === 'logging_out' ? 'Abmeldung läuft' : state.kind === 'logout_failed' ? 'Abmeldung ausstehend' : 'Anmeldung erforderlich'}</span></div>}
    </Header>
    <main id="main-content" tabIndex={-1} className="app-main">
      {allowed ? <>
        {session.authenticated && session.runtime_enabled && <nav className="workspace-switch" aria-label="Arbeitsbereiche">
          <Button aria-current={!runtimeMode ? 'page' : undefined} kind={!runtimeMode ? 'tertiary' : 'ghost'} size="sm" onClick={() => { window.location.hash = 'repositories'; }}>Gespeicherte Ergebnisse</Button>
          <Button aria-current={runtimeMode ? 'page' : undefined} kind={runtimeMode ? 'tertiary' : 'ghost'} size="sm" onClick={() => { window.location.hash = 'runtime'; }}>Runtime und Aufträge</Button>
        </nav>}
        {runtimeMode && session.authenticated && session.runtime_enabled
          ? <RuntimeView key={state.generation} scope={scope} logout={() => void identity.logout()} />
          : <RepositoryApplication key={state.generation} protectedMode={session.mode === 'oidc'} scope={scope} />}
      </> : <SessionScreen identity={identity} loginError={loginError} />}
      <footer className="app-footer"><span>AXIOM V2.1 · {runtimeMode && session?.authenticated && session.runtime_enabled ? 'Runtime und Evidenz' : 'Gespeicherte Ergebnisdaten'}</span><span>{runtimeMode && session?.authenticated && session.runtime_enabled ? 'Berechtigte Aufträge · nachvollziehbare Ausführung' : 'Lesend · keine Live-Beobachtung · keine operative Steuerung'}</span></footer>
    </main>
  </div></Theme>;
}
