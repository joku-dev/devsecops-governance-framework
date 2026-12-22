"""Bounded recorded formal ancestry, separate from executable content identity.

The shared EvidenceStore owns custody. Preparation alone may publish immutable
bodies. Worker comparisons and historical validation never write that store.
Recorded signatures establish their original declared authority, not Trust or
permission for a current action.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

import yaml

from lib import requirement_owner as owner, requirement_derivation as derivation
from lib.requirement_artifacts import superseded_entries
from lib.requirement_lifecycle import activate_case
from .contracts import RuntimeFault, JobCancelled

PROFILE = 'axiom-native-source-lineage-v1'
BODY_PURPOSE = 'native-source-lineage-body-v1'
MANIFEST_PURPOSE = 'native-source-lineage-manifest-v1'
BODY_CAP = 8 * 1024 * 1024
MANIFEST_CAP = 96 * 1024  # reserve room for the complete HTTP receipt envelope
HTTP_CAP = 128 * 1024
CLOSURE_CAP = 32 * 1024 * 1024
FILE_CAP = 256
CATALOG = 'model/requirements/governance-requirement-catalog.yaml'
REGISTER = 'model/requirements/requirement-to-artifact-register.yaml'
CASES = 'model/requirements/lifecycle-cases/'
PREFIXES = ('model/requirements/', 'model/documents/', 'docs/governance/source-documents/',
            'docs/governance/change-requests/', 'docs/governance/review-packets/',
            'docs/governance/requirements/native-sources/',
            'policies/opa/', 'schemas/', 'model/controls/', 'architecture/')
LINEAGE_FIELDS = {'profile', 'manifest_reference', 'manifest_sha256', 'lineage_digest',
                  'completeness', 'mapped_items', 'selected_items'}


def fail(code='invalid'):
    raise RuntimeFault('assessment_lineage_' + code, 409)


def checkpoint(check):
    if check is not None and check():
        raise JobCancelled(cleanup_confirmed=True)


def encoded(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False,
                       separators=(',', ':'), allow_nan=False) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def name(value):
    if (type(value) is not str or len(value) > 1024 or not value.startswith(PREFIXES)
            or Path(value).as_posix() != value or '..' in Path(value).parts
            or Path(value).is_absolute() or '\\' in value or any(ord(c)<32 or ord(c)==127 for c in value)):
        fail('path_invalid')
    return value


def json_value(raw):
    return owner.strict_json(raw)


class Files:
    def __init__(self, root):
        self.root, self.raw, self.views = Path(root), {}, set()

    def read(self, value):
        value = name(str(value.relative_to(self.root)) if isinstance(value, Path) and value.is_absolute() else str(value))
        if value in self.raw:
            return self.raw[value]
        path = self.root / value
        for parent in (path, *path.parents):
            if parent == self.root: break
            if parent.is_symlink(): fail('path_invalid')
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > BODY_CAP: fail('body_limit')
            raw = stream.read(BODY_CAP + 1)
        self.keep(value, raw)
        return raw

    def keep(self, value, raw, *, view=False):
        name(value)
        if len(raw) > BODY_CAP: fail('body_limit')
        self.raw[value] = raw
        if view: self.views.add(value)
        if len(self.raw) > FILE_CAP or sum(map(len, self.raw.values())) > CLOSURE_CAP:
            fail('closure_limit')

    def load(self, value):
        return yaml.safe_load(self.read(value))

    def scan(self, path):
        value = path.relative_to(self.root).as_posix()
        existed = value in self.raw
        raw = self.read(value)
        if not existed: self.raw.pop(value)
        return json_value(raw)


def _index(rows, key):
    values = {row[key]: row for row in rows}
    if len(values) != len(rows): fail('ambiguous')
    return values


def _revision(catalog, reference):
    rid, rev = reference.split('@rev')
    rows = [v for r in catalog['requirements'] if r['id'] == rid
            for v in r['revisions'] if v['revision'] == int(rev)]
    if len(rows) != 1: fail('requirement_missing')
    return rows[0]


def _read_callback(files, root):
    def read(path):
        value = name(Path(path).relative_to(root).as_posix())
        if value not in files: fail('reference_missing')
        return files[value]
    return read


def _owner_chain(files, case, proposal, revision):
    """Use recorded signatures and actual lifecycle activation, never live grants."""
    root = Path('/recorded-lineage')
    read = _read_callback(files, root)
    receipts = [json_value(raw) for path, raw in files.items() if path.startswith(owner.RECEIPT_ROOT + '/')]
    decisions, activations = [], []
    for receipt in receipts:
        plan = receipt['payload']
        if plan['context']['case_id'] != case['case_id'] or plan['context']['source'] != case['source']:
            continue
        owner.verify_receipt(root, read, receipt)
        request = plan['request']
        selected = [p for p in plan['context']['proposals'] if p['proposal_id'] == proposal['proposal_id']]
        if len(selected) != 1 or ({k:v for k,v in selected[0].items() if k not in ('decision','activation')} !=
                                  {k:v for k,v in proposal.items() if k not in ('decision','activation')}):
            continue
        if plan['purpose'] == 'decide' and request.get('proposal_id') == proposal['proposal_id']:
            if request['decision'] == {k:v for k,v in proposal['decision'].items() if k != 'decided_at'}:
                decisions.append(receipt)
        if plan['purpose'] == 'activate' and proposal['proposal_id'] in request.get('proposal_ids', []):
            staged = {'source': deepcopy(case['source']), 'proposals': deepcopy(plan['context']['proposals'])}
            catalog = deepcopy(plan['context']['catalog'])
            activate_case(staged, catalog, effective_from=request['effective_from'], commit=request['commit'],
                          proposal_ids=request['proposal_ids'])
            result = next(p for p in staged['proposals'] if p['proposal_id'] == proposal['proposal_id'])
            if (owner.sha(catalog) == plan['effect']['catalog_sha256']
                    and result['activation'] == proposal['activation']
                    and result['decision'] == proposal['decision']
                    and _revision(catalog, proposal['activation']['requirement_id'] + '@rev' + str(proposal['activation']['revision'])) == revision):
                activations.append(receipt)
    if not decisions or not activations: fail('owner_chain_missing')


def _legacy_derivation(files, row):
    """Signed derivation can preserve an explicitly historical canonical basis.

    This is not a fallback for missing modern receipts: the signed bundle must
    commit the original case/source bytes and every declared owner receipt.
    """
    if row['decision']['kind'] != 'derivation': return False
    cases = [(path, json_value(raw)) for path,raw in files.items() if path.startswith(CASES)]
    for path,raw in files.items():
        if not path.startswith(derivation.RECEIPTS + '/'): continue
        bundle = json_value(raw)['payload']['bundle']
        if row not in bundle['new_entries']: continue
        inputs = bundle['input_hashes']; matched = False; modern = False
        declared = []
        for name, digest in inputs.items():
            if not name.startswith(owner.RECEIPT_ROOT + '/'): continue
            if name not in files or sha(files[name]) != digest: fail('declared_owner_receipt_missing')
            declared.append(json_value(files[name])['payload'])
        for case_path,case in cases:
            proposals = [p for p in case['proposals'] if p['source_requirement_id'] in row['source_requirement_refs']]
            if not proposals: continue
            matched = True
            source = case['source']
            if (inputs.get(case_path) != sha(files[case_path]) or
                    inputs.get(source['source_path']) != sha(files[source['source_path']])):
                return False
            for proposal in proposals:
                activation = proposal.get('activation')
                if not activation or activation['requirement_id']+'@rev'+str(activation['revision']) != row['requirement_ref']:
                    continue
                for plan in declared:
                    if plan['context']['case_id'] != case['case_id']: continue
                    request = plan['request']
                    if (plan['purpose']=='decide' and request.get('proposal_id')==proposal['proposal_id'] or
                            plan['purpose']=='activate' and proposal['proposal_id'] in request.get('proposal_ids',[])):
                        modern = True
        if matched and not modern: return True
    return False


def _verify(files, edges, selected_ids):
    """Verify a closed, already selected retained view with recorded authority."""
    catalog = yaml.safe_load(files[CATALOG]); register = yaml.safe_load(files[REGISTER])
    rows = _index(register['entries'], 'id'); errors = []
    retired = superseded_entries(register['entries'], errors)
    if errors: fail('successor_invalid')
    cases = [json_value(raw) for path, raw in files.items() if path.startswith(CASES)]
    complete = set()
    ledger = yaml.safe_load(files['model/requirements/requirement-authority-ledger.yaml'])['sources']
    git_sources = {row['source_id'] for row in ledger if row['authority_mode'] == 'git_authoritative'}
    source_map = {proposal['source_requirement_id']: case['source']['source_id']
                  for case in cases for proposal in case['proposals']}
    root = Path('/recorded-lineage'); read = _read_callback(files, root)
    for edge in edges:
        row = rows[edge['id']]
        if (edge['requirement_ref'] != row['requirement_ref'] or edge['artifact_path'] != row['artifact']['path']
                or edge['item_id'] != row['artifact']['artifact_id']): fail('edge_invalid')
        if row['id'] in retired or row['decision']['status'] != 'effective' or row['decision']['equivalence'] != 'equivalent':
            fail('effective_mapping_invalid')
        artifact = row['artifact']; revision = _revision(catalog, row['requirement_ref'])
        if artifact['sha256'] != sha(files[artifact['path']]): fail('artifact_changed')
        if (artifact['type'] not in revision['authorized_derivations']
                or row['enforcement'] != revision['runtime_enforcement']): fail('mapping_invalid')
        if row['decision']['decision_ref'] not in files or revision['decision_ref'] not in files:
            fail('decision_missing')
        matches = [(case, p) for case in cases for p in case['proposals']
                   if p['source_requirement_id'] in row['source_requirement_refs']]
        if not matches and row['decision']['kind'] == 'derivation': fail('source_missing')
        if edge['origins'] != _origins(files,row): fail('origin_invalid')
        # Preserve the formal validator's exact source mapping and direct-ID
        # fallback. Missing historical adoption is incomplete, never an escape
        # from a source's recorded git-authoritative derivation requirement.
        entry_sources = {source_map.get(ref, ref) for ref in row['source_requirement_refs']}
        if git_sources.intersection(entry_sources) and row['decision']['kind'] != 'derivation':
            fail('git_authoritative_derivation_required')
        for case, proposal in matches:
            source = case['source']
            if sha(files[source['source_path']]) != source['source_sha256']: fail('source_changed')
            if source['decision_ref'] not in files: fail('decision_missing')
        if row['decision']['kind'] != 'derivation':
            if edge['status'] != 'legacy_unsigned': fail('completeness_invalid')
            continue
        activated = [(c,p) for c,p in matches if p.get('activation') and
                     p['activation']['requirement_id'] + '@rev' + str(p['activation']['revision']) == row['requirement_ref']]
        legacy = _legacy_derivation(files,row)
        if not legacy:
            if len(activated) != 1: fail('activation_missing')
            case, proposal = activated[0]
            if case['source']['owner'] != revision['owner']: fail('source_owner_invalid')
            _owner_chain(files, case, proposal, revision)
        reviews = [path for path in row['decision']['equivalence_evidence']
                   if path.startswith('docs/governance/review-packets/') and path.endswith('/review.json')]
        if not reviews: fail('derivation_missing')
        signed_rows = [json_value(raw)['payload']['bundle'] for path,raw in files.items()
                       if path.startswith(derivation.RECEIPTS + '/')]
        if not any(row in bundle['new_entries'] and
                   bundle['candidates'].get(artifact['path'], {}).get('sha256') == artifact['sha256']
                   for bundle in signed_rows): fail('derivation_edge_missing')
        # Reuse the formal module's exact all-owner-groups historical join.
        # Only receipt-name markers are materialized; read returns retained bytes.
        with tempfile.TemporaryDirectory(prefix='axiom-lineage-verify-') as folder:
            temp = Path(folder); (temp / derivation.RECEIPTS).mkdir(parents=True)
            for path, raw in files.items():
                if path.startswith(derivation.RECEIPTS + '/'):
                    (temp / path).touch()
                    receipt = json_value(raw)
                    if derivation.verify_receipt(temp, _read_callback(files,temp), receipt) != path:
                        fail('receipt_identity_invalid')
            for path in reviews:
                review = json_value(files[path])
                if not review.get('owner_approval_required'): fail('derivation_missing')
                if derivation.authorization_errors(temp,path,review,register,catalog,_read_callback(files,temp)):
                    fail('derivation_invalid')
        expected = 'signed_derivation_legacy_requirement' if legacy else 'signed_formal'
        if edge['status'] != expected: fail('completeness_invalid')
        if not legacy and artifact['artifact_id'] in selected_ids: complete.add(artifact['artifact_id'])
    return complete


def collect(root, repository_id, domain, artifacts, selected_ids, *, check=None):
    """Pure current-generation read; caller holds the Publication read guard."""
    checkpoint(check)
    try:
        files = Files(root)
        catalog = files.load(CATALOG); register = files.load(REGISTER)
        errors = []; retired = superseded_entries(register['entries'], errors)
        if errors: fail('successor_invalid')
        _index(register['entries'],'id'); _index(catalog['requirements'],'id')
        leaves = [row for row in register['entries'] if row['id'] not in retired
                  and row['artifact']['path'] in artifacts
                  and (row['artifact']['artifact_id'] in selected_ids or row['artifact']['artifact_id'] is None)
                  and row['decision']['status'] == 'effective']
        wanted = {row['id'] for row in leaves}; indexed = _index(register['entries'],'id')
        pending = list(wanted)
        while pending:
            for ref in indexed[pending.pop()].get('supersedes',[]):
                if ref not in wanted: wanted.add(ref); pending.append(ref)
        refs = {indexed[k]['requirement_ref'] for k in wanted}
        review_paths = {path for row in leaves if row['decision']['kind']=='derivation'
                        for path in row['decision']['equivalence_evidence']
                        if path.startswith('docs/governance/review-packets/') and path.endswith('/review.json')}
        receipts = sorted((files.root/derivation.RECEIPTS).glob('*.json'))
        if len(receipts)>FILE_CAP: fail('closure_limit')
        for path in receipts:
            receipt = files.scan(path)
            bundle = receipt['payload']['bundle']
            if bundle['review']['path'] not in review_paths: continue
            files.read(path); derivation.verify_receipt(files.root,files.read,receipt)
            for declared_path,digest in bundle['input_hashes'].items():
                if declared_path.startswith(owner.RECEIPT_ROOT+'/'):
                    if sha(files.read(declared_path)) != digest: fail('declared_owner_receipt_missing')
                    owner.verify_receipt(files.root,files.read,json_value(files.raw[declared_path]))
            for row in bundle['new_entries'] + bundle['previous_entries']:
                if indexed.get(row['id']) != row: fail('derivation_mapping_changed')
                wanted.add(row['id']); refs.add(row['requirement_ref'])
        selected_cases = []
        source_refs = {s for ref in refs for s in _revision(catalog,ref)['source_refs']}
        source_refs.update(s for row in leaves for s in row['source_requirement_refs'])
        case_paths = sorted((files.root/CASES).glob('*.json'))
        if len(case_paths)>FILE_CAP: fail('closure_limit')
        for path in case_paths:
            case = files.scan(path)
            proposals = [p for p in case['proposals'] if p['source_requirement_id'] in source_refs]
            if not proposals: continue
            selected_cases.append({**case, 'proposals':proposals})
            if review_paths:
                # Exact signed input commitments are needed to distinguish a
                # historical basis from removal of declared modern activation.
                files.read(path)
            else:
                files.keep(str(path.relative_to(files.root)),encoded({**case,'proposals':proposals}),view=True)
            files.read(case['source']['source_path']); files.read(case['source']['decision_ref'])
            for proposal in proposals:
                if proposal.get('decision'): files.read(proposal['decision']['decision_ref'])
        source_ids = {c['source']['source_id'] for c in selected_cases}
        # A legacy source reference can be a direct registered source ID, with
        # no lifecycle case. Retain the actual selected ledger row; do not infer
        # associations from identifier spelling or erase its authority mode.
        direct_refs = {s for ref in refs for s in _revision(catalog,ref)['source_refs']}
        direct_refs.update(s for key in wanted for s in indexed[key]['source_requirement_refs'])
        ledger_rows = files.load('model/requirements/requirement-authority-ledger.yaml')['sources']
        source_ids.update(r['source_id'] for r in ledger_rows if r['source_id'] in direct_refs)
        for path, key, identity in [('model/documents/source-document-register.yaml','documents','id'),
                                    ('model/requirements/requirement-authority-ledger.yaml','sources','source_id')]:
            value = files.load(path)
            files.keep(path,encoded({key:[r for r in value[key] if r[identity] in source_ids]}),view=True)
        case_ids = {c['case_id'] for c in selected_cases}
        owner_paths = sorted((files.root/owner.RECEIPT_ROOT).glob('*.json'))
        if len(owner_paths)>FILE_CAP: fail('closure_limit')
        for path in owner_paths:
            receipt = files.scan(path)
            if receipt['payload']['context']['case_id'] not in case_ids: continue
            files.read(path)
            if owner.verify_receipt(files.root,files.read,receipt) != path.relative_to(files.root).as_posix():
                fail('receipt_identity_invalid')
            for decision_path in receipt['payload']['context']['decision_refs']:
                if sha(files.read(decision_path)) != receipt['payload']['context']['decision_refs'][decision_path]:
                    fail('decision_changed')
        # Current registration may already describe a later source candidate.
        # For a signed effective revision, preserve its admission version, not
        # that later mutable register/ledger row.
        registered = files.load('model/documents/source-document-register.yaml')['documents']
        ledger = files.load('model/requirements/requirement-authority-ledger.yaml')['sources']
        recorded = {}
        for row in leaves:
            if row['decision']['kind'] != 'derivation' or _legacy_derivation(files.raw,row): continue
            for case in selected_cases:
                for proposal in case['proposals']:
                    activation = proposal.get('activation')
                    if activation and activation['requirement_id']+'@rev'+str(activation['revision']) == row['requirement_ref']:
                        admission = _recorded_admission(files.raw,case,proposal)
                        if admission is not None:
                            recorded.setdefault(case['source']['source_id'],[]).append(admission)
        registered = [r for r in registered if r['id'] not in recorded]
        ledger = [r for r in ledger if r['source_id'] not in recorded]
        for admissions in recorded.values():
            for admission in admissions:
                if admission['register'] not in registered:registered.append(admission['register'])
                if admission['ledger'] not in ledger:ledger.append(admission['ledger'])
        files.keep('model/documents/source-document-register.yaml',encoded({'documents':sorted(registered,key=lambda r:encoded(r))}),view=True)
        files.keep('model/requirements/requirement-authority-ledger.yaml',encoded({'sources':sorted(ledger,key=lambda r:encoded(r))}),view=True)
        for row in leaves:
            files.read(row['artifact']['path']); files.read(row['decision']['decision_ref'])
        for ref in refs: files.read(_revision(catalog,ref)['decision_ref'])
        for path in review_paths: files.read(path)
        # Stable selected views do not acquire today's active_revision/version.
        projected = {'requirements':[{'id':rid,'revisions':[deepcopy(v) for v in r['revisions']
                      if rid+'@rev'+str(v['revision']) in refs]} for r in catalog['requirements']
                      for rid in [r['id']] if any(ref.startswith(rid+'@rev') for ref in refs)]}
        files.keep(CATALOG,encoded(projected),view=True)
        files.keep(REGISTER,encoded({'entries':[indexed[k] for k in sorted(wanted)]}),view=True)
        edges = [{'id':row['id'],'requirement_ref':row['requirement_ref'],
                  'artifact_path':row['artifact']['path'],'item_id':row['artifact']['artifact_id'],
                  'status':('signed_derivation_legacy_requirement' if _legacy_derivation(files.raw,row) else 'signed_formal')
                           if row['decision']['kind']=='derivation' else 'legacy_unsigned',
                  'origins':_origins(files.raw,row)}
                 for row in sorted(leaves,key=lambda r:r['id'])]
        complete = _verify(files.raw,edges,selected_ids)
        docs=[]; bodies={}
        from .evidence import EvidenceStore
        for path,raw in sorted(files.raw.items()):
            key=sha(raw); identifier=EvidenceStore._deterministic_id(repository_id,BODY_PURPOSE,key)
            docs.append({'path':path,'representation':'selected_rows' if path in files.views else 'original',
                         'id':identifier,'sha256':key,'size_bytes':len(raw)})
            bodies[key]=raw
        manifest={'schema_version':1,'profile':PROFILE,'repository_id':repository_id,'domain':domain,
                  'selected_ids':sorted(selected_ids),'edges':edges,'documents':docs,
                  'complete_items':sorted(complete),'completeness':'complete' if set(selected_ids)==complete else 'incomplete',
                  'authority':'recorded_source_lineage_not_governance_acceptance'}
        _manifest_shape(manifest)
        raw=encoded(manifest)
        if len(raw)>MANIFEST_CAP: fail('manifest_limit')
        checkpoint(check)
        return manifest,bodies
    except RuntimeFault:
        raise
    except (OSError,ValueError,TypeError,KeyError,IndexError,yaml.YAMLError):
        fail('invalid')


def summary(manifest):
    from .evidence import EvidenceStore
    key=sha(encoded(manifest))
    return {'profile':PROFILE,'manifest_reference':EvidenceStore._deterministic_id(manifest['repository_id'],MANIFEST_PURPOSE,key),
            'manifest_sha256':key,'lineage_digest':key,'completeness':manifest['completeness'],
            'mapped_items':len({e['item_id'] for e in manifest['edges'] if e['item_id'] in manifest['selected_ids']}),
            'selected_items':len(manifest['selected_ids'])}


def _metadata(kind,manifest=None):
    value={'profile':PROFILE,'kind':kind}
    if manifest is not None:value['lineage']=manifest
    return value


def _store_one(store,repo,purpose,key,raw,metadata,check):
    from .evidence import EvidenceError
    identifier=store._deterministic_id(repo,purpose,key)
    try:
        existing,receipt=store.get(repo,identifier)
    except EvidenceError as error:
        if str(error)!='evidence_not_found': raise
        result=store.put_deterministic(repo,purpose=purpose,key=key,content=raw,metadata=metadata,check=lambda:checkpoint(check))
        receipt=result['receipt'];existing=raw
    expected={**metadata,'_deterministic_receipt':{'version':1,'purpose':purpose,'key':key,'repository_id':repo,'profile':PROFILE}}
    if existing!=raw or receipt['metadata']!=expected:fail('custody_conflict')
    if len(encoded({'evidence':receipt}))>HTTP_CAP:fail('response_limit')
    return receipt


def capture(store,manifest,bodies,*,check=None):
    repo=manifest['repository_id']
    for key,raw in sorted(bodies.items()):
        checkpoint(check);_store_one(store,repo,BODY_PURPOSE,key,raw,_metadata('body'),check)
    raw=encoded(manifest)
    _store_one(store,repo,MANIFEST_PURPOSE,sha(raw),raw,_metadata('manifest',manifest),check)
    return summary(manifest)


def validate_binding_shape(binding):
    if type(binding) is not dict or type(binding.get('version')) is not int:fail('binding_invalid')
    if binding.get('version')==1:
        if 'lineage' in binding:fail('legacy_binding_invalid')
        return {'completeness':'lineage_not_recorded'}
    lineage=binding.get('lineage')
    if (binding.get('version')!=2 or binding.get('profile')!='repository-model'
            or type(lineage) is not dict or set(lineage)!=LINEAGE_FIELDS
            or lineage['profile']!=PROFILE or type(lineage['manifest_reference']) is not str or not re.fullmatch('[a-f0-9]{32}',lineage['manifest_reference'])
            or type(lineage['manifest_sha256']) is not str or not re.fullmatch('[a-f0-9]{64}',lineage['manifest_sha256'])
            or lineage['lineage_digest']!=lineage['manifest_sha256']
            or lineage['completeness'] not in ('complete','incomplete')
            or type(lineage['mapped_items']) is not int or type(lineage['selected_items']) is not int
            or not 0<=lineage['mapped_items']<=lineage['selected_items']<=256
            or lineage['selected_items']!=binding['selected_item_count']):fail('binding_invalid')
    return lineage


def validate_binding_metadata(store, repository_id, binding, *, check=None):
    """HTTP preparation validates encrypted receipts, never original bodies."""
    lineage=validate_binding_shape(binding)
    if binding['version']==1:return lineage
    if binding.get('repository_id')!=repository_id:fail('repository_mismatch')
    try:
        checkpoint(check)
        receipt=store._record(repository_id,lineage['manifest_reference'])
        manifest=receipt['metadata']['lineage'];_manifest_shape(manifest)
        raw=encoded(manifest)
        if (manifest['repository_id']!=repository_id or manifest['domain']!=binding['domain']
                or summary(manifest)!=lineage or receipt['size_bytes']!=len(raw)
                or receipt['content_digest']!={'algorithm':'sha512','value':hashlib.sha512(raw).hexdigest()}):
            fail('manifest_invalid')
        _check_receipt(receipt,repository_id,MANIFEST_PURPOSE,sha(raw),_metadata('manifest',manifest))
        for doc in manifest['documents']:
            checkpoint(check);actual=store._record(repository_id,doc['id'])
            _check_receipt(actual,repository_id,BODY_PURPOSE,doc['sha256'],_metadata('body'))
            if (actual['size_bytes']!=doc['size_bytes'] or type(actual['content_digest']) is not dict
                    or set(actual['content_digest'])!={'algorithm','value'}
                    or actual['content_digest']['algorithm']!='sha512'
                    or type(actual['content_digest']['value']) is not str
                    or not re.fullmatch('[a-f0-9]{128}',actual['content_digest']['value'])):fail('receipt_invalid')
        return deepcopy(lineage)
    except RuntimeFault:raise
    except (OSError,ValueError,TypeError,KeyError,IndexError):fail('retained_invalid')


def validate_binding_retained(store,repository_id,binding,*,check=None):
    lineage=validate_binding_shape(binding)
    if binding['version']==1:return lineage
    if binding.get('repository_id')!=repository_id:fail('repository_mismatch')
    try:
        raw,receipt=store.get(repository_id,lineage['manifest_reference'])
        if len(raw)>MANIFEST_CAP or sha(raw)!=lineage['manifest_sha256']:fail('manifest_changed')
        manifest=json_value(raw);_manifest_shape(manifest)
        if (encoded(manifest)!=raw or manifest['repository_id']!=repository_id
                or manifest['domain']!=binding['domain'] or summary(manifest)!=lineage):fail('manifest_invalid')
        _check_receipt(receipt,repository_id,MANIFEST_PURPOSE,sha(raw),_metadata('manifest',manifest))
        documents=manifest['documents']
        if len(documents)>FILE_CAP or sum(d['size_bytes'] for d in documents)>CLOSURE_CAP:fail('closure_limit')
        files={}
        for doc in documents:
            checkpoint(check);path=name(doc['path'])
            if path in files or doc['representation'] not in ('original','selected_rows'):fail('manifest_invalid')
            body,actual=store.get(repository_id,doc['id'])
            if len(body)>BODY_CAP or len(body)!=doc['size_bytes'] or sha(body)!=doc['sha256']:fail('body_changed')
            _check_receipt(actual,repository_id,BODY_PURPOSE,doc['sha256'],_metadata('body'))
            files[path]=body
        complete=_verify(files,manifest['edges'],manifest['selected_ids'])
        if sorted(complete)!=manifest['complete_items'] or (set(manifest['selected_ids'])==complete)!=(manifest['completeness']=='complete'):
            fail('completeness_invalid')
        return deepcopy(lineage)
    except RuntimeFault:
        raise
    except (OSError,ValueError,TypeError,KeyError,IndexError,yaml.YAMLError):fail('retained_invalid')


def _check_receipt(receipt,repo,purpose,key,metadata):
    from .evidence import EvidenceStore
    if (receipt['repository_id']!=repo or receipt['id']!=EvidenceStore._deterministic_id(repo,purpose,key)
            or receipt['metadata']!={**metadata,'_deterministic_receipt':{'version':1,'purpose':purpose,'key':key,'repository_id':repo,'profile':PROFILE}}):
        fail('receipt_invalid')
    if len(encoded({'evidence':receipt}))>HTTP_CAP:fail('response_limit')


def validate_job(application,job,*,check=lambda:False):
    if job['kind']!='assess_evidence':return
    binding=job['payload']['binding']
    if binding['repository_id']!=job['repository_id']:fail('repository_mismatch')
    validate_binding_retained(application.evidence,job['repository_id'],binding,check=check)
    if job['state']=='succeeded' and job['result']['evaluation']['binding']!=binding:fail('result_binding_invalid')


def validate_manifest_retained(store,repo,evidence_id,*,check=lambda:False):
    """Authenticated public navigation verifies physical closure before exposure."""
    try:
        raw,receipt=store.get(repo,evidence_id)
        if len(raw)>MANIFEST_CAP:fail('manifest_limit')
        manifest=json_value(raw);_manifest_shape(manifest)
        lineage=summary(manifest)
        if lineage['manifest_reference']!=evidence_id:fail('manifest_invalid')
        binding={'version':2,'profile':'repository-model','repository_id':repo,
                 'domain':manifest['domain'],'selected_item_count':len(manifest['selected_ids']),
                 'lineage':lineage}
        return validate_binding_retained(store,repo,binding,check=check)
    except RuntimeFault:
        raise
    except (OSError,ValueError,TypeError,KeyError,IndexError):fail('retained_invalid')


def _manifest_shape(value):
    fields={'schema_version','profile','repository_id','domain','selected_ids','edges','documents',
            'complete_items','completeness','authority'}
    if (type(value) is not dict or set(value)!=fields or type(value['schema_version']) is not int
            or value['schema_version']!=1 or value['profile']!=PROFILE
            or value['domain'] not in ('devsecops','architecture')
            or type(value['repository_id']) is not str or not re.fullmatch('repo_[a-f0-9]{128}',value['repository_id'])
            or value['authority']!='recorded_source_lineage_not_governance_acceptance'
            or value['completeness'] not in ('complete','incomplete')):fail('manifest_invalid')
    for key in ('selected_ids','complete_items'):
        ids=value[key]
        if (type(ids) is not list or len(ids)>256 or any(type(i) is not str or not re.fullmatch('[A-Za-z0-9._:-]{1,128}',i) for i in ids)
                or ids!=sorted(set(ids))):fail('manifest_invalid')
    if not value['selected_ids'] or not set(value['complete_items']).issubset(value['selected_ids']):fail('manifest_invalid')
    if type(value['edges']) is not list or len(value['edges'])>256:fail('manifest_invalid')
    seen=set()
    for edge in value['edges']:
        if (type(edge) is not dict or set(edge)!={'id','requirement_ref','artifact_path','item_id','status','origins'}
                or type(edge['id']) is not str or not re.fullmatch('RTA-[0-9]{6}',edge['id'])
                or edge['id'] in seen or type(edge['requirement_ref']) is not str
                or not re.fullmatch('GRQ-[0-9]{6}@rev[1-9][0-9]*',edge['requirement_ref'])
                or edge['item_id'] is not None and edge['item_id'] not in value['selected_ids']
                or edge['status'] not in ('legacy_unsigned','signed_formal','signed_derivation_legacy_requirement')):fail('manifest_invalid')
        name(edge['artifact_path']);seen.add(edge['id'])
        minimum = 0 if edge['status'] == 'legacy_unsigned' else 1
        if type(edge['origins']) is not list or not minimum<=len(edge['origins'])<=256:fail('origin_invalid')
        for origin in edge['origins']:
            if (type(origin) is not dict or set(origin)!={'case_id','source_id','source_path','source_sha256','source_version','version_basis','locator'}
                    or origin['version_basis'] not in ('signed_admission','content_digest','legacy_declared','unrecorded')
                    or type(origin['source_sha256']) is not str or not re.fullmatch('[a-f0-9]{64}',origin['source_sha256'])
                    or origin['source_version'] is not None and (type(origin['source_version']) is not str or len(origin['source_version'])>128)
                    or any(type(origin[k]) is not str or not 1<=len(origin[k])<=256 for k in ('case_id','source_id','locator'))):fail('origin_invalid')
            name(origin['source_path'])
    if type(value['documents']) is not list or len(value['documents'])>FILE_CAP:fail('closure_limit')
    total=0;seen=set()
    for doc in value['documents']:
        if (type(doc) is not dict or set(doc)!={'path','representation','id','sha256','size_bytes'}
                or doc['representation'] not in ('original','selected_rows')
                or type(doc['id']) is not str or not re.fullmatch('[a-f0-9]{32}',doc['id'])
                or type(doc['sha256']) is not str or not re.fullmatch('[a-f0-9]{64}',doc['sha256'])
                or type(doc['size_bytes']) is not int or not 0<=doc['size_bytes']<=BODY_CAP):fail('manifest_invalid')
        path=name(doc['path'])
        if path in seen:fail('manifest_invalid')
        seen.add(path);total+=doc['size_bytes']
    if total>CLOSURE_CAP or len(encoded(value))>MANIFEST_CAP:fail('closure_limit')


def _recorded_admission(files,case,proposal):
    matches=[]
    for path,raw in files.items():
        if not path.startswith(owner.RECEIPT_ROOT+'/'):continue
        plan=json_value(raw)['payload'];request=plan['request']
        if (plan['purpose']=='activate' and plan['context']['case_id']==case['case_id']
                and plan['context']['source']==case['source']
                and proposal['proposal_id'] in request.get('proposal_ids',[])
                and request['effective_from']==proposal['activation']['effective_from']
                and request['commit']==proposal['activation']['commit']):
            matches.append(plan['context']['admission'])
    if not matches or any(value!=matches[0] for value in matches):fail('source_admission_missing')
    admission=matches[0];source=case['source']
    if case['intake_type']=='native_git':
        if admission is not None:fail('source_admission_invalid')
        return None
    if type(admission) is not dict or set(admission)!={'register','ledger'}:fail('source_admission_invalid')
    register,ledger=admission['register'],admission['ledger']
    if (register['id']!=source['source_id'] or register['status']!='approved'
            or register['source_path']!=source['source_path'] or register['owner']!=source['owner']
            or ledger['source_id']!=source['source_id'] or ledger['source_path']!=source['source_path']
            or ledger['owner']!=source['owner'] or ledger['document_sha256']!=source['source_sha256']
            or register['version']!=ledger['source_version']):fail('source_admission_invalid')
    return admission


def _origins(files,row):
    cases=[json_value(raw) for path,raw in files.items() if path.startswith(CASES)]
    docs=yaml.safe_load(files['model/documents/source-document-register.yaml'])['documents']
    origins=[]
    for case in cases:
        for proposal in case['proposals']:
            if proposal['source_requirement_id'] not in row['source_requirement_refs']:continue
            source=case['source'];version=None;basis='unrecorded'
            if row['decision']['kind']=='derivation' and not _legacy_derivation(files,row):
                activation=proposal.get('activation')
                if not activation or activation['requirement_id']+'@rev'+str(activation['revision'])!=row['requirement_ref']:continue
                admission=_recorded_admission(files,case,proposal)
                if admission is None:version=source['source_sha256'];basis='content_digest'
                else:version=admission['register']['version'];basis='signed_admission'
            elif row['decision']['kind']!='derivation':
                matches=[d for d in docs if d['id']==source['source_id'] and d['source_path']==source['source_path']]
                if len(matches)==1:version=matches[0]['version'];basis='legacy_declared'
            origins.append({'case_id':case['case_id'],'source_id':source['source_id'],
                'source_path':source['source_path'],'source_sha256':source['source_sha256'],
                'source_version':version,'version_basis':basis,'locator':proposal['source_requirement_id']})
    return sorted(origins,key=lambda o:encoded(o))
