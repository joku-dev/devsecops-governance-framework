"""Exact signed policy derivations through the existing formal authoring route.

Prepared plans are hypothetical. Apply reconstructs the complete bundle, verifies
every owner group, validates the post-state with the real lifecycle validator and
stages policies, mappings, review and receipts in the existing Publication.
"""
from __future__ import annotations

import base64
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

from jsonschema import Draft202012Validator, FormatChecker
import yaml

from . import requirement_owner as owner
from .requirement_artifacts import superseded_entries

NAMESPACE = 'axiom-requirement-derivation-v1'
RECEIPTS = 'model/requirements/derivation-approvals'
SCHEMA = 'requirement-derivation-approval.schema.json'
MAX_SNAPSHOT = 128 * 1024 * 1024
REGISTER = 'model/requirements/requirement-to-artifact-register.yaml'
CATALOG = 'model/requirements/governance-requirement-catalog.yaml'


def bytes_sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pairs(values):
    result = {}
    for value in values:
        key, separator, item = value.partition('=')
        if not separator or not re.fullmatch(owner.IDENTIFIER, key) or not item or key in result:
            raise ValueError('owner arguments must be unique group=value pairs')
        result[key] = item
    return result


def signature_file(name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('owner signature must be a regular file')
        return stream.read(owner.MAX_SIGNATURE + 1)


def validate(value, schema):
    error = next(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value), None)
    if error is not None:
        raise ValueError(f'derivation schema mismatch at {error.json_path}: {error.message[:180]}')


def receipt_name(receipt):
    return f'{RECEIPTS}/{owner.sha(receipt)}.json'


def verify_receipt(root, read, receipt):
    schema = owner.strict_json(read(Path(root) / 'schemas' / SCHEMA))
    validate(receipt, schema)
    plan = receipt['payload']
    policy = owner.authority(root, read, reference=plan['authority_ref'])
    if plan['bundle_id'] != owner.sha(plan['bundle']):
        raise ValueError('derivation bundle identity mismatch')
    if plan['bundle']['owners'].get(plan['owner_group']) != plan['principal_id']:
        raise ValueError('derivation owner is outside the complete bundle')
    bundle = plan['bundle']
    for path, candidate in bundle['candidates'].items():
        if (not re.fullmatch(r'policies/opa/[A-Za-z0-9_./-]+\.rego', path)
                or Path(path).as_posix() != path or '..' in Path(path).parts
                or candidate['sha256'] != bytes_sha(candidate['content'].encode())):
            raise ValueError('derivation candidate commitment mismatch')
    expected_review = f"docs/governance/review-packets/{bundle['manifest']['review_id']}/review.json"
    raw_review = (json.dumps(bundle['review']['content'],sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
    if bundle['review']['path'] != expected_review or bytes_sha(raw_review) != bundle['review']['sha256']:
        raise ValueError('derivation review commitment mismatch')
    signature = base64.b64decode(receipt['signature'], validate=True)
    owner.signed_receipt(policy, plan, signature, NAMESPACE)
    return receipt_name(receipt)


def authorization_errors(root, review_path, review, register, catalog, read):
    """Historical evidence join; not permission to perform another action."""
    if not review.get('owner_approval_required', False):
        return []
    records = {}
    path = Path(root) / review_path
    digest = bytes_sha(read(path))
    for p in (Path(root) / RECEIPTS).glob('*.json'):
        receipt = owner.strict_json(read(p))
        verify_receipt(root, read, receipt)
        plan = receipt['payload']; bundle = plan['bundle']
        if bundle['review']['path'] != review_path or bundle['review']['sha256'] != digest:
            continue
        group = records.setdefault(plan['bundle_id'], {'bundle': bundle, 'groups': set(), 'duplicate': False})
        group['duplicate'] |= plan['owner_group'] in group['groups']
        group['groups'].add(plan['owner_group'])
    actual = {row['id']: row for row in register['entries']}
    recorded = {f"{r['id']}@rev{v['revision']}":v for r in catalog['requirements'] for v in r['revisions']}
    for item in records.values():
        bundle = item['bundle']
        references = [row['requirement_ref'] for row in bundle['new_entries'] + bundle['previous_entries']]
        groups = {recorded[r]['owner'] for r in references if r in recorded}
        if (not item['duplicate'] and item['groups'] == set(bundle['owners'])
                and len([r for r in references if r in recorded]) == len(references)
                and set(bundle['owners']) == groups
                and all(actual.get(row['id']) == row for row in bundle['new_entries'] + bundle['previous_entries'])
                and all(recorded.get(ref) == revision for ref,revision in bundle['requirements'].items())
                and bundle['review']['content'] == review):
            return []
    return [f"{review['review_id']} lacks complete exact signed derivation authorization"]


class Derivation:
    def __init__(self, root, publication, validate_source):
        self.root = Path(root)
        self.publication = publication
        self.validate_source = validate_source
        self.files = {}
        self.effects = {}

    def path(self, name):
        if type(name) is not str or Path(name).as_posix() != name or Path(name).is_absolute() or '..' in Path(name).parts:
            raise ValueError('derivation paths must be canonical repository-relative names')
        return self.publication.path(name)

    def read(self, path):
        path = self.path(Path(path).relative_to(self.root).as_posix() if Path(path).is_absolute() else path)
        with path.open('rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) or os.fstat(stream.fileno()).st_size > owner.MAX_PAYLOAD:
                raise ValueError('derivation inputs must be regular files within 8 MiB')
            raw = stream.read(owner.MAX_PAYLOAD + 1)
        if len(raw) > owner.MAX_PAYLOAD:
            raise ValueError('derivation input exceeds 8 MiB')
        self.publication.observe(path)
        if self.publication.observed[path][0] != raw:
            raise ValueError('derivation input changed while being read')
        self.files[path.relative_to(self.root).as_posix()] = raw
        if len(self.files) > 10000 or sum(map(len, self.files.values())) > MAX_SNAPSHOT:
            raise ValueError('derivation validation snapshot exceeds its bound')
        return raw

    def json(self, name):
        return owner.strict_json(self.read(name))

    def yaml(self, name):
        return yaml.safe_load(self.read(name))

    def dependencies(self, catalog, register, cases):
        for prefix, pattern in [('schemas', '*.json'), ('model/requirements', '**/*'),
                                ('docs/governance/change-requests', '*.md'),
                                ('policies/opa', '**/*.rego'),
                                ('docs/governance/review-packets', '**/review.json'),
                                ('model/controls', 'dscb-*.yaml')]:
            for path in sorted((self.root / prefix).glob(pattern)):
                if path.is_file() or path.is_symlink():
                    self.read(path)
        for name in ['scripts/manage_requirement_lifecycle.py', 'scripts/validate_requirement_lifecycle.py',
                     'scripts/lib/requirement_derivation.py', 'scripts/lib/requirement_owner.py',
                     'scripts/lib/requirement_publication.py', 'scripts/lib/requirement_artifacts.py',
                     'scripts/lib/requirement_lifecycle.py', 'scripts/control_evaluation.py',
                     'model/documents/source-document-register.yaml',
                     'model/requirements/requirement-authority-ledger.yaml',
                     'docs/publishing/governance-requirement-catalog/publication.yaml']:
            self.read(name)
        for case in cases:
            self.read(case['source']['source_path'])
        for row in register['entries']:
            self.read(row['artifact']['path'])
        ledger = self.yaml('model/requirements/requirement-authority-ledger.yaml')
        for row in ledger['sources']:
            self.read(row['source_path'])
        for name, raw in list(self.files.items()):
            if re.fullmatch(r'docs/governance/review-packets/PRA-[^/]+/review.json', name):
                self.read(owner.strict_json(raw)['source']['source_path'])

    def prepare(self, manifest_name, assignments):
        if not re.fullmatch(r'docs/governance/review-packets/OPA-[A-Z0-9-]+/manifest\.json', manifest_name):
            raise ValueError('derivation manifest must be a canonical OPA review-packet manifest')
        manifest = self.json(manifest_name)
        validate(manifest, self.json('schemas/requirement-policy-derivation.schema.json'))
        packet = f"docs/governance/review-packets/{manifest['review_id']}/"
        if not manifest_name.startswith(packet):
            raise ValueError('derivation manifest must be in its own OPA review packet')
        review_path = packet + 'review.json'
        if self.path(review_path).exists():
            raise ValueError('derivation review already exists; preserve history and use a new review ID')
        self.publication.observe(self.path(review_path))
        decision_ref = manifest['decision_ref']
        if not decision_ref.startswith('docs/governance/change-requests/') or not decision_ref.endswith('.md'):
            raise ValueError('derivation needs an existing versioned governance decision reference')
        self.read(decision_ref)
        policy = owner.authority(self.root, self.read)
        self.read(policy['profile']['assignment_ref'])
        catalog = self.yaml(CATALOG); register = self.yaml(REGISTER)
        validate(register, self.json('schemas/requirement-artifact-register.schema.json'))
        cases = [self.json(p.relative_to(self.root).as_posix())
                 for p in sorted((self.root/'model/requirements/lifecycle-cases').glob('*.json'))]
        self.dependencies(catalog, register, cases)
        active = {f"{r['id']}@rev{v['revision']}": v for r in catalog['requirements']
                  for v in r['revisions'] if v['revision'] == r['active_revision'] and v['status'] == 'effective'}
        recorded = {f"{r['id']}@rev{v['revision']}": v for r in catalog['requirements'] for v in r['revisions']}
        issues = []; retired = superseded_entries(register['entries'], issues)
        if issues:
            raise ValueError('current artifact register has invalid successor history')
        previous = [r for r in register['entries'] if r['id'] not in retired and r['decision']['status'] == 'effective']
        targets, used, revisions, groups = {}, set(), {}, set()
        controls = {r['id'] for p in (self.root/'model/controls').glob('dscb-*.yaml')
                    for r in self.yaml(p.relative_to(self.root).as_posix()).get('requirements', [])}
        for mapping in manifest['mappings']:
            ref, target = mapping['requirement_ref'], mapping['policy_path']
            self.path(target)
            if not re.fullmatch(r'policies/opa/[A-Za-z0-9_./-]+\.rego', target):
                raise ValueError('derivation target must be an OPA policy file')
            if (ref, target) in used or ref not in active:
                raise ValueError('derivation mapping is duplicated or not an active effective revision')
            used.add((ref, target)); revision = active[ref]; revisions[ref] = revision
            if 'policies' not in revision['authorized_derivations'] or revision['runtime_enforcement'] == 'blocking':
                raise ValueError('canonical revision does not authorize this policy derivation/enforcement')
            if mapping['control_id'] not in controls:
                raise ValueError('derivation control is not in the current control model')
            self.read(revision['decision_ref']); groups.add(revision['owner'])
            for case in cases:
                for proposal in case['proposals']:
                    a = proposal['activation']
                    if a and f"{a['requirement_id']}@rev{a['revision']}" == ref:
                        if (not proposal['decision'] or proposal['decision']['disposition'] != 'approve'
                                or case['source']['owner'] != revision['owner']
                                or proposal['statement'] != revision['statement']):
                            raise ValueError('derivation activation does not match the approved source proposal')
                        self.validate_source(case)
            candidate = mapping['candidate_path']
            if not candidate.startswith(packet + 'candidates/'):
                raise ValueError('policy candidate must stay in its own review packet')
            raw = self.read(candidate)
            text = raw.decode('utf-8')
            if '\x00' in text:
                raise ValueError('policy candidate contains NUL')
            if target in targets and targets[target]['candidate_path'] != candidate:
                raise ValueError('a policy target has conflicting candidates')
            targets[target] = {'candidate_path': candidate, 'sha256': bytes_sha(raw), 'content': text}
            if self.path(target).exists():
                self.read(target)
            else:
                self.publication.observe(self.path(target))
        touched = [r for r in previous if r['artifact']['path'] in targets]
        for row in touched:
            old_ref = row['requirement_ref']
            if old_ref not in recorded or bytes_sha(self.read(row['artifact']['path'])) != row['artifact']['sha256']:
                raise ValueError('current policy mapping does not match its recorded policy bytes/revision')
            groups.add(recorded[old_ref]['owner'])
            matches = [(r, t) for r, t in used if t == row['artifact']['path'] and r.split('@')[0] == old_ref.split('@')[0]]
            if len(matches) != 1:
                raise ValueError('derivation omits a current mapping affected by the policy change')
        actors = pairs(assignments)
        if set(actors) != groups:
            raise ValueError('derivation requires exactly affected owner groups: ' + ', '.join(sorted(groups)))
        owners = {g: owner.principal(policy, g, actors[g])['subject_id'] for g in sorted(groups)}
        evidence = {}
        for name in manifest['evidence_paths']:
            if not name.startswith(packet):
                raise ValueError('derivation evidence must stay in its review packet')
            evidence[name] = bytes_sha(self.read(name))
        rows = []
        sequence = max([int(r['id'].split('-')[1]) for r in register['entries']], default=0)
        for mapping in manifest['mappings']:
            sequence += 1
            if sequence > 999999:
                raise ValueError('artifact mapping sequence exhausted')
            ref, target = mapping['requirement_ref'], mapping['policy_path']; revision = active[ref]
            row = {'id': f'RTA-{sequence:06d}', 'requirement_ref': ref,
                'source_requirement_refs': revision['source_refs'], 'artifact': {'path': target,
                'type': 'policies', 'artifact_id': mapping['control_id'], 'sha256': targets[target]['sha256']},
                'relationship': 'enforces', 'decision': {'kind': 'derivation', 'status': 'effective',
                'decided_by': owners[revision['owner']], 'decision_role': 'assigned-source-owner',
                'decided_at': manifest['decided_at'], 'decision_ref': decision_ref, 'equivalence': 'equivalent',
                'equivalence_evidence': [review_path]}, 'enforcement': revision['runtime_enforcement']}
            predecessors = sorted(r['id'] for r in touched if r['artifact']['path'] == target
                                  and r['requirement_ref'].split('@')[0] == ref.split('@')[0])
            if predecessors: row['supersedes'] = predecessors
            rows.append(row)
        staged = deepcopy(register); staged['entries'].extend(rows)
        version = [int(x) for x in register['version'].split('.')]; version[2] += 1
        staged['version'] = '.'.join(map(str, version))
        validate(staged, self.json('schemas/requirement-artifact-register.schema.json'))
        refs = sorted(revisions)
        review = {'schema_version': '1.0.0', 'review_id': manifest['review_id'], 'status': 'decided',
            'reviewed_at': manifest['decided_at'][:10], 'scope': manifest['scope'],
            'summary': {'mapping_count': len(rows), 'policy_file_count': len(targets), 'equivalent': len(rows),
            'partial': 0, 'not_equivalent': 0, 'effective_register_entries': len(rows)},
            'runtime_change_authorized': True, 'owner_approval_required': True,
            'mappings': [{k: m[k] for k in ('requirement_ref','control_id','policy_path','basis','limitations')}
                         | {'policy_sha256': targets[m['policy_path']]['sha256'], 'assessment':'equivalent',
                            'recommendation':'approve_adoption'} for m in manifest['mappings']],
            'test_evidence': {'evidence_files': evidence, 'preflight': 'OPA syntax and structural lifecycle checks; semantic equivalence is the signed owner assertion'},
            'decision_options': {'recommended_now': refs, 'remediation_required': [], 'reject_or_correct': []},
            'decision': {'decided_by': ','.join(sorted(set(owners.values()))), 'decision_role': 'assigned-source-owners',
            'decided_at': manifest['decided_at'], 'decision_ref': decision_ref, 'approved': refs,
            'withheld': [], 'rejected': [], 'correction_required': []}}
        validate(review, self.json('schemas/requirement-policy-equivalence-review.schema.json'))
        self.effects = {p: d['content'].encode() for p, d in targets.items()}
        self.effects[REGISTER] = yaml.safe_dump(staged,allow_unicode=True,sort_keys=False,width=120).encode()
        self.effects[review_path] = (json.dumps(review,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
        bundle = {'manifest': manifest, 'input_hashes': {p: bytes_sha(raw) for p,raw in sorted(self.files.items())},
            'requirements': revisions, 'previous_entries': touched, 'new_entries': rows, 'candidates': targets,
            'owners': owners, 'review': {'path': review_path, 'sha256':bytes_sha(self.effects[review_path]),'content':review},
            'register_sha256': bytes_sha(self.effects[REGISTER]), 'opa_version': '1.18.2'}
        self.policy, self.bundle = policy, bundle
        self.plans = {g: {'schema_version':1,'namespace':NAMESPACE,'purpose':'derive_policies',
            'repository_id':policy['profile']['repository_id'],'authority_ref':policy['reference'],
            'authority_sha256':policy['sha256'],'owner_group':g,'principal_id':principal,
            'bundle_id':owner.sha(bundle),'bundle':bundle} for g,principal in owners.items()}
        schema = self.json('schemas/' + SCHEMA)['properties']['payload']
        for plan in self.plans.values(): validate(plan, schema)
        self.validate_snapshot(pending=True)
        return self.plans

    def validate_snapshot(self, *, pending):
        with tempfile.TemporaryDirectory(prefix='axiom-derivation-draft-') as name:
            root = Path(name)
            for path,raw in {**self.files, **self.effects}.items():
                p = root/path; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(raw)
            env = {**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1'}
            env.pop('PYTHONPATH',None)
            version = subprocess.run(['opa','version'],capture_output=True,text=True,timeout=10,env=env)
            if version.returncode or not re.search(r'(?m)^Version: 1\.18\.2\s*$',version.stdout):
                raise ValueError('policy derivation requires pinned OPA 1.18.2')
            syntax = subprocess.run(['opa','check',str(root/'policies/opa')],capture_output=True,text=True,timeout=30,env=env)
            if syntax.returncode:
                raise ValueError('proposed policy syntax is invalid: '+syntax.stderr[:400])
            driver = '''
import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import validate_requirement_lifecycle as v
v.ROOT=Path(sys.argv[2])
for key,path in {'CATALOG':'model/requirements/governance-requirement-catalog.yaml','LEDGER':'model/requirements/requirement-authority-ledger.yaml','CASES':'model/requirements/lifecycle-cases','PUBLICATION':'docs/publishing/governance-requirement-catalog/publication.yaml','ARTIFACT_REGISTER':'model/requirements/requirement-to-artifact-register.yaml','POLICY_REVIEW_ROOT':'docs/governance/review-packets'}.items():setattr(v,key,v.ROOT/path)
pending=set(json.loads(sys.argv[3]));sys.argv=[sys.argv[0]]
raise SystemExit(v._main(pending_derivation=pending))
'''
            result = subprocess.run([sys.executable,'-B','-c',driver,str(self.root/'scripts'),str(root),
                json.dumps([self.bundle['manifest']['review_id']] if pending else [])],env=env,
                capture_output=True,text=True,timeout=60)
            if result.returncode:
                raise ValueError('proposed derivation fails lifecycle validation: '+result.stderr[:1200])

    def apply(self, signatures):
        supplied = pairs(signatures)
        if set(supplied) != set(self.plans):
            raise ValueError('derivation needs a separate signature for every affected owner group')
        receipts = {}
        for group, plan in self.plans.items():
            receipt = owner.signed_receipt(self.policy,plan,signature_file(supplied[group]),NAMESPACE)
            verify_receipt(self.root,self.read,receipt)
            name, raw = receipt_name(receipt), owner.canonical(receipt)
            if self.path(name).exists() and self.read(name) != raw:
                raise ValueError('immutable derivation receipt differs')
            receipts[name] = raw
        self.effects.update(receipts)
        self.validate_snapshot(pending=False)
        for name,raw in self.effects.items():
            self.publication.put(self.root/name,raw)
