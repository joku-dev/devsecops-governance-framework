#!/usr/bin/env python3
"""Validate and render the descriptive, unaccepted AXIOM V2.1 coverage ledger.

Historical source identity is frozen; current source bindings can be intentionally
versioned. File retention and test definitions never confer functional acceptance.
This program reads repository files, not private Goal/review packages or Git state.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = 'config/axiom-v2.1-functional-inventory.reference.json'
COVERAGE = 'config/axiom-v2.1-functional-coverage.json'
SCHEMA = 'schemas/axiom-v2.1-functional-coverage.schema.json'
JSON_REPORT = 'generated/reports/axiom-v2.1-functional-coverage.json'
MD_REPORT = 'generated/reports/axiom-v2.1-functional-coverage.md'
REFERENCE_DIGEST = '9c074f1474a6203bf45939c08e65099fd657bb6e143b1beea0003cba5517c102'
EXPECTED_COUNTS = {'areas': 22, 'entrypoints': 135, 'ci_workflows': 37, 'operating_workflows': 16}
OPERATIONS = ('install', 'repeat-install', 'start-stop-restart', 'paused-shadow-collect',
              'publication-reconcile', 'update', 'failed-activation-recover', 'backup-verify',
              'restore-inactive', 'compatible-state-cutover', 'credential-isolation-rotation',
              'rollback', 'source-authoring-review', 'release-candidate-publish',
              'accepted-result-intake', 'lifecycle-consent-action-close-reopen')
MAX_FILE_BYTES = 16 * 1024 * 1024
PATH_PATTERN = re.compile(r'^(?:\.agents|\.github|apps|architecture|config|doc-as-code/scripts|docs|generated|infra|model|pipeline-baseline|policies|releases|schemas|scripts|services|tests)/[A-Za-z0-9_./-]+$')
PRIVATE_PATH = re.compile(r'(?:file|vscode)://|(?<![A-Za-z0-9])[A-Za-z]:[\\/]|\\\\|(?:^|\s)[/~][A-Za-z_.]|/(?:Users|private|home|root|tmp|var|etc|opt|mnt|Volumes)(?:/|\b)')
POINTER = re.compile(r'^/(areas|entrypoints|ci_workflows|operating_workflows)/[0-9]+$')


class CoverageError(ValueError):
    """Stable diagnostics; never disclose native paths or private input values."""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _deny_native_paths(value):
    if isinstance(value, dict):
        for key, child in value.items():
            _deny_native_paths(key); _deny_native_paths(child)
    elif isinstance(value, list):
        for child in value: _deny_native_paths(child)
    elif isinstance(value, str) and not POINTER.fullmatch(value) and PRIVATE_PATH.search(value):
        raise CoverageError('private_or_native_path_forbidden')


def _path(root, name, *, directory=False):
    if (type(name) is not str or not PATH_PATTERN.fullmatch(name) or '\\' in name
            or str(PurePosixPath(name)) != name or any(part in ('', '.', '..') for part in name.split('/'))):
        raise CoverageError('repository_path_invalid')
    root = Path(root).resolve()
    selected = root / name
    cursor = selected
    while cursor != root:
        if cursor.is_symlink(): raise CoverageError('source_symlink_forbidden')
        cursor = cursor.parent
    if not selected.resolve().is_relative_to(root): raise CoverageError('source_path_escape')
    if directory:
        if not selected.is_dir(): raise CoverageError('source_directory_missing')
    else:
        if not selected.is_file(): raise CoverageError('source_file_missing')
        info = selected.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
            raise CoverageError('source_file_invalid')
    return selected


def _json(root, name):
    def unique(pairs):
        value = {}
        for key, child in pairs:
            if key in value: raise CoverageError('duplicate_json_key')
            value[key] = child
        return value
    def nonfinite(_): raise CoverageError('nonfinite_json_number')
    try:
        value = json.loads(_path(root, name).read_bytes(), object_pairs_hook=unique, parse_constant=nonfinite)
        _deny_native_paths(value)
        return value
    except CoverageError:
        raise
    except (UnicodeError, ValueError, RecursionError):
        raise CoverageError('invalid_json_document') from None


def _unique(rows, key):
    mapped = {row[key]: row for row in rows}
    if len(mapped) != len(rows): raise CoverageError('duplicate_identifier')
    return mapped


def _symbols(path):
    try: tree = ast.parse(path.read_bytes())
    except (SyntaxError, UnicodeError): raise CoverageError('referenced_python_invalid') from None
    found = set()
    def walk(node, prefix=''):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name; found.add(name); walk(child, name + '.')
            else: walk(child, prefix)
    walk(tree)
    return found


def _validate_reference(reference):
    if digest(reference) != REFERENCE_DIGEST: raise CoverageError('historical_reference_digest_mismatch')
    subjects = _unique(reference['subjects'], 'subject_id')
    expected = ({f'FP-{n:02}' for n in range(1, 23)} | {f'EP-{n:03}' for n in range(1, 136)}
                | {f'CI-{n:03}' for n in range(1, 38)} | {'OP-' + value for value in OPERATIONS})
    if set(subjects) != expected: raise CoverageError('inventory_subject_set_mismatch')
    if dict(Counter(row['kind'] for row in subjects.values())) != EXPECTED_COUNTS:
        raise CoverageError('inventory_counts_mismatch')
    _unique(reference['subjects'], 'original_json_pointer')
    files = [row for row in subjects.values() if 'original_path' in row]
    _unique(files, 'original_path')
    return subjects


def build_report(root=ROOT):
    """Return deterministic candidate data after schema, identity and source checks."""
    reference, coverage, schema = (_json(root, path) for path in (REFERENCE, COVERAGE, SCHEMA))
    def local_schema_refs(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == '$ref' and (not isinstance(child, str) or not child.startswith('#/')):
                    raise CoverageError('external_schema_reference_forbidden')
                local_schema_refs(child)
        elif isinstance(value, list):
            for child in value: local_schema_refs(child)
    local_schema_refs(schema)
    try:
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for document in (reference, coverage):
            if next(validator.iter_errors(document), None) is not None:
                raise CoverageError('coverage_schema_invalid')
    except CoverageError: raise
    except Exception: raise CoverageError('coverage_schema_invalid') from None
    subjects = _validate_reference(reference)
    if coverage['reference']['canonical_sha256'] != REFERENCE_DIGEST:
        raise CoverageError('coverage_reference_mismatch')
    services = _unique(coverage['services'], 'service_id')
    evidence = _unique(coverage['evidence'], 'evidence_id')
    gaps = _unique(coverage['gaps'], 'gap_id')
    mappings = _unique(coverage['mappings'], 'subject_id')
    if set(mappings) != set(subjects): raise CoverageError('coverage_subject_set_mismatch')
    symbols = {}
    def check_symbol(path, symbol):
        if path not in symbols: symbols[path] = _symbols(_path(root, path))
        if symbol not in symbols[path]: raise CoverageError('referenced_symbol_missing')
    for service in services.values():
        for route in service['routes']:
            _path(root, route['path'], directory=route['kind'] == 'shared_package')
            if 'symbol' in route:
                if route['kind'] == 'shared_package': raise CoverageError('package_symbol_invalid')
                check_symbol(route['path'], route['symbol'])
    definitions = {(entry['path'], entry['symbol']) for entry in evidence.values()}
    if len(definitions) != len(evidence):
        raise CoverageError('duplicate_test_definition')
    for entry in evidence.values():
        if not entry['path'].startswith(('tests/', 'services/control-center-api/tests/', 'apps/control-center/tests/')):
            raise CoverageError('test_definition_path_invalid')
        if not entry['symbol'].split('.')[-1].startswith('test_'):
            raise CoverageError('test_definition_symbol_invalid')
        check_symbol(entry['path'], entry['symbol'])
    rows = []
    referenced = set()
    for subject in reference['subjects']:
        mapping = mappings[subject['subject_id']]
        if mapping['accepted'] is not False or mapping['status'] not in ('pending', 'partial'):
            raise CoverageError('acceptance_promotion_not_authorized')
        if any(value not in services for value in mapping['service_ids']): raise CoverageError('unknown_service_reference')
        if any(value not in gaps for value in mapping['gap_ids']): raise CoverageError('unknown_gap_reference')
        for role in ('positive_evidence_ids', 'negative_evidence_ids'):
            if any(value not in evidence for value in mapping[role]): raise CoverageError('unknown_test_reference')
            referenced.update(mapping[role])
        if mapping['status'] == 'partial' and (not mapping['positive_evidence_ids'] or not mapping['negative_evidence_ids']):
            raise CoverageError('partial_mapping_requires_definition_references')
        row = {'subject_id':subject['subject_id'], 'kind':subject['kind'], 'status':mapping['status'],
               'accepted':False, 'original_json_pointer':subject['original_json_pointer'],
               'service_ids':mapping['service_ids'], 'positive_evidence_ids':mapping['positive_evidence_ids'],
               'negative_evidence_ids':mapping['negative_evidence_ids'], 'gap_ids':mapping['gap_ids']}
        if 'original_path' in subject:
            if 'current_source_binding' not in mapping: raise CoverageError('current_source_binding_missing')
            binding = mapping['current_source_binding']
            path = _path(root, subject['original_path'])
            actual_sha = hashlib.sha256(path.read_bytes()).hexdigest()
            actual_mode = '100755' if path.stat().st_mode & stat.S_IXUSR else '100644'
            if (actual_sha, actual_mode) != (binding['sha256'], binding['git_mode']):
                raise CoverageError('current_source_binding_drift')
            same = (actual_sha, actual_mode) == (subject['original_sha256'], subject['original_git_mode'])
            if same and binding['historical_relation'] != 'unchanged': raise CoverageError('historical_relation_mismatch')
            if not same and (binding['historical_relation'] != 'intentional_change' or binding['binding_revision'] < 2
                             or len(binding['change_note']) < 20 or binding['semantic_qualification'] != 'pending'):
                raise CoverageError('intentional_source_change_requires_versioned_pending_binding')
            row.update(original_path=subject['original_path'], original_sha256=subject['original_sha256'],
                       original_git_mode=subject['original_git_mode'], current_sha256=actual_sha,
                       current_git_mode=actual_mode, historical_byte_and_mode_equal=same,
                       current_source_binding=binding)
        elif 'current_source_binding' in mapping: raise CoverageError('unexpected_current_source_binding')
        else: row['title'] = subject['title']
        rows.append(row)
    if referenced != evidence.keys():
        raise CoverageError('unreferenced_test_definition')
    status = Counter(row['status'] for row in rows)
    retained = [row for row in rows if 'current_sha256' in row]
    summaries = {kind:{'subjects':count, 'partial':sum(row['kind']==kind and row['status']=='partial' for row in rows),
                            'pending':sum(row['kind']==kind and row['status']=='pending' for row in rows),'accepted':0}
                 for kind,count in EXPECTED_COUNTS.items()}
    return {'schema_version':1, 'kind':'axiom_v2.1_functional_coverage_candidate', 'product':'AXIOM V2.1',
            'authority':coverage['authority'], 'status':'candidate_unaccepted', 'functional_acceptance':False,
            'reference':{'canonical_sha256':REFERENCE_DIGEST, **reference['provenance']},
            'coverage_canonical_sha256':digest(coverage), 'interpretation':coverage['interpretation'],
            'summary':{'subjects':len(rows), 'accepted':0, 'partial':status['partial'], 'pending':status['pending'],
                       'by_kind':summaries, 'current_source_bindings_checked':len(retained),
                       'historical_byte_and_mode_equal':sum(row['historical_byte_and_mode_equal'] for row in retained),
                       'intentional_source_changes_qualification_pending':sum(not row['historical_byte_and_mode_equal'] for row in retained),
                       'test_definitions_referenced':len(referenced), 'test_execution_claims':0},
            'services':coverage['services'], 'evidence':coverage['evidence'], 'gaps':coverage['gaps'], 'subjects':rows}


def render_markdown(report):
    summary=report['summary']
    lines=['# AXIOM V2.1 functional coverage — candidate', '',
           '**Candidate and unaccepted.** Mapping, retained files and test definitions are not functional acceptance, executed tests, Trust, source approval or official latest state.', '',
           'The archived inventory SHA identifies its source capture. The observed archive HEAD is context only; inventory Git-file membership is explicitly unverified. Public V1 file identities remain independently anchored to the frozen V1 reference.', '',
           'Historical hashes are reference facts, not a blanket change prohibition. Intentional current source bindings may be versioned while semantic qualification remains pending. Existing pilot and released-baseline protections still apply.', '',
           '| Inventory | Subjects | Partial mapping | Pending mapping | Accepted |', '| --- | ---: | ---: | ---: | ---: |']
    for kind,row in summary['by_kind'].items():
        lines.append(f"| {kind} | {row['subjects']} | {row['partial']} | {row['pending']} | 0 |")
    lines.extend(['',f"Current source bindings checked: **{summary['current_source_bindings_checked']}**. Historical byte/mode equality: **{summary['historical_byte_and_mode_equal']}**. Intentional changes with qualification pending: **{summary['intentional_source_changes_qualification_pending']}**.",
                  f"The mappings reference **{summary['test_definitions_referenced']} distinct test definitions**. Execution and results require separate evidence.", '',
                  'A subject does not require a separate new CLI/API/pipeline. Retained operator/CI routes may already satisfy an effect; a missing new API route alone is not a missing capability.', '',
                  '## Source lineage', '',f"- V1 reference: `{report['reference']['v1_reference']}`",
                  f"- Original inventory SHA-256: `{report['reference']['original_inventory_sha256']}`",
                  f"- Frozen public reference digest: `{REFERENCE_DIGEST}`", '', '## Service and route mappings', ''])
    for service in report['services']:
        routes=', '.join('`'+route['path']+(':'+route['symbol'] if 'symbol' in route else '')+'`' for route in service['routes'])
        lines.append(f"- **{service['service_id']}** — {service['name']}: {routes}")
    for kind in EXPECTED_COUNTS:
        lines.extend(['', '## '+kind.replace('_',' ').title(), '',
                      '| Subject | Original item | Service mapping | State | Test definitions (+/−) | Open questions |',
                      '| --- | --- | --- | --- | --- | --- |'])
        for row in report['subjects']:
            if row['kind']!=kind:continue
            original=row.get('original_path',row.get('title',''))
            lines.append(f"| `{row['subject_id']}` | `{original}` | {', '.join(row['service_ids'])} | {row['status']} | {len(row['positive_evidence_ids'])}/{len(row['negative_evidence_ids'])} | {', '.join(row['gap_ids'])} |")
    lines.extend(['', '## Test-definition references', ''])
    for evidence in report['evidence']:
        lines.append(f"- `{evidence['evidence_id']}`: `{evidence['path']}:{evidence['symbol']}` — execution not claimed.")
    lines.extend(['', '## Open mapping questions', ''])
    for gap in report['gaps']:
        lines.append(f"- **{gap['gap_id']}**: {gap['description']}")
    lines.extend(['', 'These are candidate reconciliation questions, not accepted nonconformance findings or permission to replace existing governed routes.', ''])
    return '\n'.join(lines)


def report_bytes(report):
    return (json.dumps(report,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8'), render_markdown(report).encode('utf-8')


def generate(root=ROOT, *, check=False):
    report=build_report(root); rendered=report_bytes(report)
    for name,raw in zip((JSON_REPORT,MD_REPORT),rendered):
        path=Path(root)/name
        if check:
            if not path.is_file() or path.is_symlink() or path.read_bytes()!=raw:
                raise CoverageError('generated_report_stale')
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            if path.is_symlink():raise CoverageError('report_symlink_forbidden')
            path.write_bytes(raw)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT,help='Repository root, including the versioned coverage inputs')
    parser.add_argument('--check',action='store_true',help='Validate inputs and require reproducible existing reports without writing')
    args=parser.parse_args(argv)
    try:
        report=generate(args.root,check=args.check)
        print(json.dumps({'status':'candidate_unaccepted','subjects':report['summary']['subjects'],
                          'accepted':0,'source_bindings_checked':report['summary']['current_source_bindings_checked']}))
        return 0
    except (CoverageError,OSError) as error:
        reason=str(error) if isinstance(error,CoverageError) else 'coverage_io_failed'
        print('functional_coverage_error: '+reason,file=sys.stderr)
        return 1


if __name__=='__main__':raise SystemExit(main())
