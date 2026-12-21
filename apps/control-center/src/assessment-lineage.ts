import type { RuntimeJob } from './runtime-types.ts';

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

const unavailable = 'Quellenzuordnung nicht auswertbar.';

// Describe the recorded assessment only. Never infer signed coverage from a count
// or consult current source data to fill gaps in a historical result.
export function assessmentLineage(job: RuntimeJob, repository: string): string | null {
  if (job.kind !== 'assess_evidence' || job.state !== 'succeeded' || !repository || job.repository_id !== repository) return null;
  const assessment = job.result?.evaluation;
  if (!record(assessment) || assessment.schema_version !== 1 || assessment.execution !== 'complete') return unavailable;
  const { domain, profile, binding, scope_coverage: scope } = assessment;
  if (!record(binding) || !record(scope) || binding.repository_id !== repository ||
      binding.domain !== domain || binding.profile !== profile ||
      (domain !== 'architecture' && domain !== 'devsecops')) return unavailable;

  const architecture = domain === 'architecture';
  const items = architecture ? assessment.requirements : assessment.controls;
  const total = binding.selected_item_count;
  if (!Array.isArray(items) || items.length !== total || total < 1 || total > 256 ||
      (architecture ? scope.selected_requirements : scope.selected_controls) !== total ||
      (architecture && scope.individually_assessed_requirements !== 0)) return unavailable;

  const limit = architecture
    ? 'Die Architektur-Gates bewerten die Anforderungen nicht einzeln.'
    : 'Die Zuordnung sagt nichts über das Prüfergebnis der Controls aus.';
  if (profile === 'released-l1') {
    const id = architecture ? 'architecture-baseline-l1-v0.1.0' : 'l1-baseline-v1.1.3';
    if (binding.version !== 1 || 'lineage' in binding || !record(binding.baseline) ||
        binding.baseline.id !== id || binding.authority !== 'released_snapshot') return unavailable;
    return 'L1-Paket ' + id + ' · Keine Zuordnungsquote für das Repository-Modell. ' + limit;
  }
  if (profile !== 'repository-model' || binding.baseline !== null ||
      binding.authority !== 'repository_source_snapshot_not_released_baseline') return unavailable;
  if (binding.version === 1 && !('lineage' in binding)) {
    return 'Repository-Modell · Quellenzuordnung bei dieser Bewertung nicht erfasst. ' + limit;
  }
  const link = binding.lineage;
  if (binding.version !== 2 || !record(link) || Object.keys(link).length !== 7 ||
      link.profile !== 'axiom-native-source-lineage-v1' ||
      typeof link.manifest_reference !== 'string' || !/^[a-f0-9]{32}$/.test(link.manifest_reference) ||
      typeof link.manifest_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(link.manifest_sha256) ||
      link.lineage_digest !== link.manifest_sha256 || link.selected_items !== total) return unavailable;
  const { mapped_items: mapped, completeness } = link;
  if (typeof mapped !== 'number' || !Number.isInteger(mapped) || mapped < 0 || mapped > total ||
      (completeness !== 'incomplete' && completeness !== 'complete') ||
      (completeness === 'complete' && mapped !== total)) return unavailable;

  const status = completeness === 'complete' ? 'vollständig' : 'unvollständig';
  const unit = architecture ? 'Anforderungen' : 'Controls';
  return `Repository-Modell · Quellenzuordnung ${status}. ${mapped} von ${total} ${unit} mit registrierter Zuordnung. ${limit} Die Zuordnung erteilt keine Freigabe.`;
}
