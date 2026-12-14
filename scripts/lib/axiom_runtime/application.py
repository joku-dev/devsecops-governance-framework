"""Shared runtime handlers; HTTP and CLI never derive governance independently."""
from __future__ import annotations

import base64
import json

from .contracts import JobCancelled, MutationNotStarted, RuntimeFault, digest


def strict_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise RuntimeFault('duplicate_json_key')
            result[key] = value
        return result
    def nonfinite(_):
        raise RuntimeFault('nonfinite_json_number')
    return json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)


class RuntimeApplication:
    def __init__(self, jobs, evidence, *, opa=None, providers=None, ci=None, authorize=None, runtime_lease=None, originals=None, ci_streaming=None, measured_small_byte_budget=64 * 1024**2, configuration=None):
        self.jobs, self.evidence, self.opa = jobs, evidence, opa
        self.providers, self.authorize = providers, authorize
        self.ci = ci
        self.originals = originals
        self.ci_streaming = ci_streaming
        self.measured_small_byte_budget = measured_small_byte_budget
        self.runtime_lease = runtime_lease
        self._configuration = configuration
        self._closed = False

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            try:
                if self.evidence is not None:
                    self.evidence.close()
            finally:
                try:
                    if self.originals is not None:
                        self.originals.close()
                finally:
                    self.jobs.store.close()
        finally:
            if self.runtime_lease is not None:
                self.runtime_lease.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def assert_operating_lease(self):
        if self.runtime_lease is not None:
            self.runtime_lease.assert_current()

    def operator_configuration(self):
        """Private current configuration for authenticated operator services."""
        self.assert_operating_lease()
        if not callable(self._configuration):
            raise RuntimeFault('package_update_configuration_unavailable', 503)
        value = self._configuration()
        if type(value) is not dict:
            raise RuntimeFault('package_update_configuration_unavailable', 503)
        return value

    def package_update_status(self, *, actor, update_id=None, limit=20, cursor=None, check=lambda: None):
        from .package_updates import application_status
        return application_status(self, update_id, actor=actor, limit=limit, cursor=cursor, check=check)

    def package_update_admit(self, update_id, *, actor, check=lambda: None):
        from .package_updates import application_admit
        return application_admit(self, update_id, actor=actor, check=check)

    def package_update_reprepare(self, update_id, old_job_id, idempotency_key, *, actor, check=lambda: None, selection=None):
        from .package_updates import application_reprepare
        return application_reprepare(self, update_id, old_job_id, idempotency_key,
                                     actor=actor, check=check, selection=selection)

    def ci_registry(self):
        if self.ci is None:
            raise RuntimeFault('ci_adapter_unavailable', 503)
        return self.ci() if callable(self.ci) else self.ci

    def provider_registry(self):
        if self.providers is None:
            raise RuntimeFault('proposal_execution_adapter_unavailable', 503)
        return self.providers() if callable(self.providers) else self.providers

    def prepare_submission(self, kind, repository_id, payload, *, actor=None, idempotency_key=None):
        self.assert_operating_lease()
        repository = self.jobs.repository(repository_id)
        from .assurance_join_jobs import is_joined
        if is_joined(kind, payload):
            from .assurance_join_jobs import prepare
            return prepare(self, kind, repository_id, payload, actor=actor)
        allowed = {
            'capture_assurance_history': ({'source_id', 'revision'}, {'source_id', 'revision'}),
            'verify_assurance_proof': ({'profile', 'subject_kind', 'service', 'run_facts_job_id', 'source_job_id', 'attestation', 'subject'}, {'profile', 'subject_kind', 'run_facts_job_id', 'source_job_id', 'attestation', 'subject'}),
            'intake_native_result': ({'profile', 'report_job_id'}, {'profile', 'report_job_id'}),
            'capture_ci_facts': ({'run_id', 'attempt', 'revision'}, {'run_id', 'attempt', 'revision'}),
            'capture_scm_source': ({'commit', 'path'}, {'commit', 'path'}),
            'collect_ci_originals': ({'run_id', 'attempt', 'revision', 'job_id', 'artifact_id'}, {'run_id', 'attempt', 'revision', 'job_id', 'artifact_id'}),
            'assess_measured': ({'profile', 'scope', 'run_facts_job_id', 'source_job_id', 'originals', 'baseline_run_facts_job_id'}, {'profile', 'scope', 'run_facts_job_id', 'source_job_id', 'originals'}),
            'assess_consolidated': ({'profile', 'measured_job_id', 'staging_originals', 'compose_original'}, {'profile', 'measured_job_id', 'staging_originals', 'compose_original'}),
            'import_original': ({'staged_facts'}, {'staged_facts'}),
            'intake_evidence': ({'content_base64', 'metadata', 'signature'}, {'content_base64', 'metadata'}),
            'intake_source': ({'source_id', 'format', 'content_base64', 'version', 'source_path'}, {'source_id', 'format', 'content_base64'}),
            'compare_sources': ({'old_source_job_id', 'new_source_job_id'}, {'old_source_job_id', 'new_source_job_id'}),
            'record_source_review': ({'comparison_job_id', 'comparison_digest', 'decision', 'rationale', 'decision_ref'}, {'comparison_job_id', 'comparison_digest', 'decision', 'rationale'}),
            'evaluate': ({'evidence_id'}, {'evidence_id'}),
            'assess_evidence': ({'evidence_id'}, {'evidence_id'}),
            'verify_evidence': ({'profile', 'scan_evidence_id', 'subject_evidence_id', 'revision'}, {'profile', 'scan_evidence_id', 'subject_evidence_id', 'revision'}),
            'prepare_proposal': ({'evaluation_job_id', 'description'}, {'evaluation_job_id', 'description'}),
            'apply_proposal': ({'proposal_job_id'}, {'proposal_job_id'}),
            'inspect_ci': ({'run_id', 'attempt', 'revision'}, {'run_id', 'attempt', 'revision'}),
            'catalog_ci': ({'run_id', 'attempt', 'revision'}, {'run_id', 'attempt', 'revision'}),
            'collect_ci': ({'run_id', 'attempt', 'revision', 'job_id', 'artifact_id'},
                           {'run_id', 'attempt', 'revision', 'job_id', 'artifact_id'}),
        }
        if kind not in allowed or type(payload) is not dict:
            raise RuntimeFault('unsupported_submission')
        permitted, required = allowed[kind]
        if kind == 'prepare_proposal' and 'export_profile' in payload:
            permitted = required = {'evaluation_job_id', 'export_profile'}
        if set(payload) - permitted or not required <= payload.keys():
            raise RuntimeFault('submission_fields_invalid')
        prepared = dict(payload)
        if kind in ('inspect_ci', 'catalog_ci', 'collect_ci'):
            from .ci import validate_selector
            from .contracts import label
            prepared = validate_selector({key: payload[key] for key in ('run_id', 'attempt', 'revision')})
            if kind == 'collect_ci':
                for key in ('job_id', 'artifact_id'):
                    prepared[key] = label(payload[key], maximum=128, code='ci_selection_invalid')
        if kind in ('intake_source', 'intake_evidence'):
            try:
                raw = base64.b64decode(payload['content_base64'], validate=True)
            except (ValueError, TypeError):
                raise RuntimeFault('content_encoding_invalid') from None
            if len(raw) > 16 * 1024 * 1024:
                raise RuntimeFault('content_too_large', 413)
        if kind == 'intake_evidence' and type(payload['metadata']) is not dict:
            raise RuntimeFault('metadata_invalid')
        if kind == 'intake_evidence' and 'signature' in payload and type(payload['signature']) is not dict:
            raise RuntimeFault('signature_invalid')
        if kind in ('intake_source', 'compare_sources', 'record_source_review'):
            from .source_jobs import prepare
            from .sources import SourceError
            try:
                prepared = prepare(self, kind, repository_id, payload, actor=actor)
            except SourceError:
                raise RuntimeFault('source_request_invalid', 400) from None
        if kind in ('capture_ci_facts', 'capture_scm_source'):
            from .provider_fact_jobs import prepare
            prepared = prepare(self, kind, repository_id, payload)
        if kind == 'collect_ci_originals':
            from .ci_original_jobs import prepare
            prepared = prepare(self, repository_id, payload)
        if kind == 'capture_assurance_history':
            from .assurance_history_jobs import prepare
            return prepare(self, repository_id, payload, actor=actor)
        if kind == 'verify_assurance_proof':
            from .assurance_proofs import prepare
            prepared = prepare(self, repository_id, payload, actor=actor)
        if kind == 'assess_measured':
            from .measured_jobs import prepare
            prepared = prepare(self, repository_id, payload, actor=actor)
        if kind == 'assess_consolidated':
            from .consolidated_jobs import prepare
            prepared = prepare(self, repository_id, payload, actor=actor)
        if kind == 'intake_native_result':
            from .native_result_intake import prepare
            prepared = prepare(self, repository_id, payload, actor=actor)
        if kind == 'import_original':
            from .original_jobs import prepare
            prepared = prepare(self, repository_id, payload, actor=actor, idempotency_key=idempotency_key)
        if kind == 'verify_evidence':
            from .evidence_assurance_jobs import prepare
            prepared = prepare(self, repository_id, payload)
        if kind == 'assess_evidence':
            if not self.opa:
                raise RuntimeFault('opa_not_configured', 503)
            from .assessments import prepare_assessment
            raw, receipt = self.evidence.get(repository_id, payload['evidence_id'])
            try:
                bundle = strict_json(raw)
            except (ValueError, TypeError, UnicodeError):
                raise RuntimeFault('assessment_bundle_invalid') from None
            from .evidence_context import verify_acquired_context
            verify_acquired_context(bundle, receipt, self.jobs)
            def lineage_check():
                # Preparing a working-model binding now captures immutable
                # lineage. Recheck the existing configured operator before
                # every shared-store publication; never infer authority from
                # a caller-supplied lineage field or an earlier browser role.
                self.assert_operating_lease()
                if not callable(self.authorize):
                    raise RuntimeFault('assessment_preparation_authority_required', 503)
                self.authorize({'kind': kind, 'repository_id': repository_id, 'actor': actor})
                return False
            prepared['binding'] = prepare_assessment(bundle, repository, opa=self.opa,
                cancelled=lineage_check if bundle.get('profile') == 'repository-model' else lambda: False,
                lineage_store=self.evidence)
        if kind == 'evaluate':
            raw, receipt = self.evidence.get(repository_id, payload['evidence_id'])
            try:
                bundle = strict_json(raw)
                from .evidence_context import verify_acquired_context
                verify_acquired_context(bundle, receipt, self.jobs)
                context = bundle['context']
                scm = context['scm']
                from .contracts import repository_identity
                if repository_identity(scm)[0] != repository_id:
                    raise RuntimeFault('evaluation_repository_mismatch')
                from lib.portable.runtime import baseline, context_errors, source_digest
                errors = context_errors(context)
                if errors:
                    raise RuntimeFault('evaluation_context_incomplete')
                _, binding = baseline(baseline_id=context['governance']['baseline_id'])
                if context['governance']['baseline_digest'] != binding['digest']:
                    raise RuntimeFault('evaluation_baseline_mismatch')
                if context['governance']['runtime_source_digest'] != source_digest():
                    raise RuntimeFault('evaluation_runtime_mismatch')
                if not all(name in bundle for name in ('payload', 'subjects')):
                    raise RuntimeFault('evaluation_bundle_invalid')
                prepared['binding'] = {'revision': context['revision']['tested'],
                                       'baseline': binding, 'content_digest': digest(bundle)}
            except (KeyError, TypeError, json.JSONDecodeError):
                raise RuntimeFault('evaluation_bundle_invalid') from None
        if kind in ('prepare_proposal', 'apply_proposal'):
            if kind == 'prepare_proposal' and 'export_profile' in payload:
                from .native_report_jobs import prepare
                return prepare(self, repository_id, payload)
            parent_id = payload['evaluation_job_id'] if kind == 'prepare_proposal' else payload['proposal_job_id']
            parent = self.jobs.get(parent_id)
            expected = ('evaluate', 'assess_evidence') if kind == 'prepare_proposal' else ('prepare_proposal',)
            if parent['repository_id'] != repository_id or parent['kind'] not in expected or parent['state'] != 'succeeded':
                raise RuntimeFault('proposal_parent_invalid', 409)
            if kind == 'apply_proposal':
                from .native_report_jobs import is_native_job, validate_apply
                if is_native_job(self, parent):
                    validate_apply(self, parent)
            prepared['parent_result_digest'] = digest(parent['result'])
        return prepared

    def list_evidence(self, repository_id):
        self.assert_operating_lease()
        return self.evidence.list(repository_id)

    def get_evidence(self, repository_id, evidence_id):
        self.assert_operating_lease()
        receipt = self.evidence.get(repository_id, evidence_id)[1]
        metadata = receipt['metadata']
        reserved = metadata.get('_deterministic_receipt')
        from .source_lineage import PROFILE, MANIFEST_PURPOSE, validate_manifest_retained
        if ((type(reserved) is dict and reserved.get('purpose') == MANIFEST_PURPOSE)
                or (metadata.get('profile') == PROFILE and metadata.get('kind') == 'manifest')):
            # The existing authenticated metadata route is also lineage
            # navigation. Missing child bodies must not look like a complete
            # retained chain merely because this manifest itself survived.
            validate_manifest_retained(self.evidence, repository_id, evidence_id,
                                       check=self.assert_operating_lease)
        return receipt

    @property
    def handlers(self):
        return {name: self.execute for name in ('capture_assurance_history', 'verify_assurance_proof', 'intake_evidence', 'intake_source', 'intake_native_result', 'evaluate',
                                                'prepare_proposal', 'apply_proposal', 'inspect_ci', 'catalog_ci', 'collect_ci', 'assess_evidence', 'compare_sources', 'record_source_review', 'verify_evidence', 'import_original', 'capture_ci_facts', 'capture_scm_source', 'collect_ci_originals', 'assess_measured', 'assess_consolidated')}

    def execute(self, job, cancelled):
        self.assert_operating_lease()
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        payload, repository_id = job['payload'], job['repository_id']
        if self.authorize is not None:
            self.authorize(job)
        from .assurance_join_jobs import is_joined
        if is_joined(job['kind'], payload):
            from .assurance_join_jobs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'inspect_ci':
            result = self.ci_registry().inspect(self.jobs.repository(repository_id), payload, cancelled=cancelled)
            if cancelled():
                # The read completed and owns no child process or remote write.
                raise JobCancelled(cleanup_confirmed=True)
            return result
        if job['kind'] == 'catalog_ci':
            return self.ci_registry().catalog(self.jobs.repository(repository_id), payload, cancelled=cancelled)
        if job['kind'] == 'collect_ci':
            selector = {key: payload[key] for key in ('run_id', 'attempt', 'revision')}
            raw, members, metadata = self.ci_registry().collect(self.jobs.repository(repository_id), selector,
                job_id=payload['job_id'], artifact_id=payload['artifact_id'], cancelled=cancelled)
            if cancelled():
                raise JobCancelled(cleanup_confirmed=True)
            metadata = {**metadata, 'capture_job_id': job['id'], 'origin': 'ci_artifact_acquisition'}
            archive = self.evidence.put(repository_id, raw, {**metadata, 'role': 'original_archive'})
            retained = []
            for name, content in members:
                receipt = self.evidence.put(repository_id, content,
                    {**metadata, 'role': 'archive_member', 'member': name, 'archive_evidence_id': archive['id']})
                retained.append({'name': name, 'evidence_id': receipt['id'], 'content_digest': receipt['content_digest'],
                                 'verification': receipt['verification']})
            return {'schema_version': 1, 'repository_id': repository_id, 'archive_evidence_id': archive['id'],
                    'members': retained, 'acquisition': metadata, 'governance_assessment': False,
                    'blocking_authorized': False}
        if job['kind'] in ('capture_ci_facts', 'capture_scm_source'):
            from .provider_fact_jobs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'collect_ci_originals':
            from .ci_original_jobs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'capture_assurance_history':
            from .assurance_history_jobs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'verify_assurance_proof':
            from .assurance_proofs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'assess_measured':
            from .measured_jobs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'assess_consolidated':
            from .consolidated_jobs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'import_original':
            from .original_jobs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'intake_native_result':
            from .native_result_intake import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'intake_evidence':
            return self.evidence.put(repository_id, base64.b64decode(payload['content_base64'], validate=True),
                                      payload['metadata'], signature=payload.get('signature'))
        if job['kind'] in ('intake_source', 'compare_sources', 'record_source_review'):
            from .source_jobs import execute
            from .sources import SourceError
            try:
                return execute(self, job, cancelled)
            except SourceError:
                raise RuntimeFault('source_processing_invalid', 400) from None
        if job['kind'] == 'verify_evidence':
            from .evidence_assurance_jobs import execute
            return execute(self, job, cancelled)
        if job['kind'] == 'assess_evidence':
            from .assessments import assess
            from .evidence_context import verify_acquired_context
            content, receipt = self.evidence.get(repository_id, payload['evidence_id'])
            bundle = strict_json(content)
            verify_acquired_context(bundle, receipt, self.jobs)
            result = assess(bundle, self.jobs.repository(repository_id), opa=self.opa,
                            expected_binding=payload['binding'], cancelled=cancelled,
                            lineage_store=self.evidence)
            self.assert_operating_lease()
            return result
        if job['kind'] == 'evaluate':
            if not self.opa:
                raise RuntimeFault('opa_not_configured', 503)
            from lib.portable.runtime import evaluate
            content, receipt = self.evidence.get(repository_id, payload['evidence_id'])
            bundle = strict_json(content)
            from .evidence_context import verify_acquired_context
            verify_acquired_context(bundle, receipt, self.jobs)
            if digest(bundle) != payload['binding']['content_digest']:
                raise RuntimeFault('evaluation_input_changed', 409)
            result = evaluate(bundle['context'], bundle['payload'], bundle['subjects'], opa=self.opa, mode='report-only')
            if cancelled():
                raise JobCancelled(cleanup_confirmed=True)
            return {'evaluation': result, 'provenance': 'declared_input', 'blocking_authorized': False}
        if job['kind'] == 'prepare_proposal':
            from .native_report_jobs import execute, is_native_job
            if is_native_job(self, job):
                return execute(self, job, cancelled)
            parent = self.jobs.get(payload['evaluation_job_id'])
            if digest(parent['result']) != payload['parent_result_digest']:
                raise RuntimeFault('proposal_parent_changed', 409)
            repository = self.jobs.repository(repository_id)
            plan = self.provider_registry().prepare(repository, parent['result'], payload['description'])
            return {'evaluation_job_id': parent['id'], 'description': payload['description'],
                    'action': 'create_candidate_change', 'plan': plan,
                    'automatic_execution_supported': True,
                    'parent_result_digest': payload['parent_result_digest']}
        if job['kind'] == 'apply_proposal':
            parent = self.jobs.get(payload['proposal_job_id'])
            if parent['repository_id'] != repository_id or parent['state'] != 'succeeded' or digest(parent['result']) != payload['parent_result_digest']:
                raise MutationNotStarted('proposal_parent_changed', 409)
            if self.authorize is not None:
                self.authorize(self.jobs.get(job['id']))
            def authorised_cancel_check():
                if self.authorize is not None:
                    try:
                        self.authorize(self.jobs.get(job['id']))
                    except MutationNotStarted as error:
                        # The provider may already have written: do not certify
                        # an effect-free failure after an authority change.
                        raise RuntimeFault(error.code, error.status) from None
                return cancelled()
            from .native_report_jobs import is_native_job, validate_apply
            try:
                if is_native_job(self, parent):
                    validate_apply(self, parent, check=authorised_cancel_check)
            except RuntimeFault as error:
                # No provider write has begun; preserve that known outcome.
                raise MutationNotStarted(error.code, error.status) from None
            registry = self.provider_registry()
            plan = parent['result']['plan']
            origin = None
            if plan.get('version') == 2:
                from .native_reports import JOINED_PROFILE
                if parent['payload'].get('export_profile') != JOINED_PROFILE: raise MutationNotStarted('proposal_joined_origin_required', 409)
                changes = {item['path']: base64.b64decode(item['content_base64'], validate=True) for item in plan['files']}
                try:
                    origin = registry._joined_origin(self, parent, parent['result']['native_export']['descriptor'], changes, stored=True, cancelled=authorised_cancel_check)
                except RuntimeFault as error: raise MutationNotStarted(error.code, error.status) from None
            return registry.apply(self.jobs.repository(repository_id), plan, authorised_cancel_check, **({'origin': origin} if origin is not None else {}))
        raise RuntimeFault('unsupported_submission')
