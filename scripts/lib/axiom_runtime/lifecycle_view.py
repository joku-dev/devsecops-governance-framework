"""Read-only, bounded replay of a stored synthetic finding. No live authority."""
import re

from jsonschema.exceptions import ValidationError

from lib.governance_lifecycle import kernel
from lib.governance_lifecycle.adapter import strict_json
from lib.governance_lifecycle.contracts import ROOT, record_ref, require
from .contracts import RuntimeFault, repository_identity
from .evidence import EvidenceError


PROFILE = 'axiom-synthetic-lifecycle-v1'
TEST_PROFILE = ROOT / 'model/governance/lifecycle/synthetic-grs002-profile.json'


def _projection(content, receipt, repository):
    meta = receipt['metadata']
    require(set(meta) == {'profile', 'repository_id', 'finding_id', 'head_digest'}
            and meta['profile'] == PROFILE and meta['repository_id'] == repository['id']
            and receipt['repository_id'] == repository['id'] == repository_identity(repository)[0],
            'Wrong selection')
    verification = receipt['verification']
    expected = 'unsigned' if receipt['signature'] is None else 'verified'
    require(verification['content'] == 'sha512_verified' and verification['signature'] == expected,
            'Invalid receipt')
    profile = strict_json(TEST_PROFILE.read_bytes())
    require(profile['environment'] == 'synthetic' and profile['live_intake_enabled'] is False
            and profile['enforcement'] == 'report_only' and profile['status'] == 'test_only'
            and repository['path'] == profile['repository_id'], 'Unexpected scope')
    require(len(content) <= 512 * 1024, 'History too large')
    packet = strict_json(content.decode('utf-8'))
    require(type(packet) is dict and set(packet) == {'transactions', 'as_of'}, 'Unexpected packet')
    chain = packet['transactions']
    require(type(chain) is list and 1 <= len(chain) <= 32
            and all(type(tx) is dict for tx in chain), 'Invalid transaction list')
    head = kernel.transaction_ref(chain[-1])
    require(head['digest'] == meta['head_digest'], 'Unexpected head')
    index = kernel.project(chain, profile, as_of=packet['as_of'])
    require(index['ledger_head_ref'] == head and index['counts']['transactions'] == len(chain)
            and not index['conflict_refs'] and len(index['findings']) == 1, 'Incomplete or ambiguous history')
    finding, = index['findings']
    key = finding['identity']['key']
    require(key['rule_id'] == 'GRS-002' and key['repository_id'] == repository['path']
            and finding['finding_id'] == meta['finding_id'] and finding['revision'] == len(chain),
            'Wrong finding')
    events = []
    plans = {}
    for tx in chain:
        event = tx['event']
        require(event['finding'] == finding['identity'], 'Mixed findings')
        record = tx.get('record') or tx['observation']
        if record['record_type'] == 'remediation':
            plans[record['record_id']] = record['body']['action']
        detail = {'observation': record['body'].get('result'),
                  'remediation': record['body'].get('progress')}.get(record['record_type'])
        events.append(dict(kind=event['body']['event_type'], revision=event['body']['revision'],
                           recorded_at=event['recorded_at'], effective_at=event['body']['effective_at'],
                           detail=detail, source=record_ref(record)['digest'], digest=kernel.transaction_ref(tx)['digest']))
    actions = []
    for action in finding.get('remediation_cases', []):
        require(re.fullmatch(r'[A-Za-z0-9:_.-]{1,128}', action['owner_id']), 'Unsupported owner')
        plan = plans[action['latest_record_ref']['id']]
        require(1 <= len(plan) <= 256 and plan.isprintable(), 'Unsupported plan')
        actions.append(dict(plan=plan, owner=action['owner_id'], target=action['target_at'], progress=action['progress'],
                            authorization=action['authorization_status'], decision=action['decision_ref']['digest'],
                            digest=action['latest_record_ref']['digest']))
    treatment = finding.get('exception_treatment', {})
    return dict(profile=PROFILE, repository_id=repository['id'], evidence_id=receipt['id'],
                digest=receipt['content_digest']['value'], head_digest=head['digest'],
                finding_id=finding['finding_id'], rule=key['rule_id'], as_of=index['as_of'],
                enforcement=index['enforcement'], official_state=index['official_state'],
                environment=index['environment'], state=finding['state'], events=events, actions=actions,
                decisions=[dict(disposition=d['disposition'], status=d['effective_status'],
                                digest=d['record_ref']['digest'])
                           for d in finding.get('decision_records', [])],
                coverage=treatment.get('coverage'),
                exceptions=[dict(disposition=e['disposition'], status=e['status'],
                                 start=e['valid_from'], end=e['expires_at'],
                                 digest=e['record_ref']['digest'])
                            for e in treatment.get('exception_records', [])])


def read_history(application, repository_id, evidence_id):
    application.assert_operating_lease()
    repository = application.jobs.repository(repository_id)
    try:
        content, receipt = application.evidence.get(repository_id, evidence_id)
        result = _projection(content, receipt, repository)
    except EvidenceError as exc:
        if str(exc) == 'evidence_not_found':
            raise RuntimeFault('evidence_not_found', 404) from None
        raise RuntimeFault('lifecycle_evidence_invalid', 409) from None
    except (ValidationError, ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError, OverflowError):
        raise RuntimeFault('lifecycle_evidence_invalid', 409) from None
    application.assert_operating_lease()
    if application.jobs.repository(repository_id) != repository:
        raise RuntimeFault('lifecycle_repository_changed', 409)
    return result
