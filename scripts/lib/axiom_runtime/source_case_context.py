"""Trusted current governance context; real V1 DCR at the actual model root.

This is an observation before/after bounded work, not an atomic filesystem or
privileged-keyholder guarantee. Native source labels never select a local path.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import ast
import hashlib
import importlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import selectors
import signal
import shutil
import stat
import subprocess
import sys
import time
import zipfile

import yaml
from .contracts import RuntimeFault, canonical_json
from lib.source_case_support import SourceCaseError

APP_ROOT = Path(__file__).resolve().parents[3]
REGISTER = 'model/documents/source-document-register.yaml'
CATALOG = 'model/requirements/governance-requirement-catalog.yaml'
DCR_SCHEMAS = ('schemas/document-consistency-review-manifest.schema.json', 'schemas/document-consistency-review-model.schema.json')
REGISTER_LIMIT = 1024**2
CATALOG_LIMIT = 8 * 1024**2
SOURCE_LIMIT = 16 * 1024**2
SCAN_LIMIT = 64 * 1024**2
DCR_LIMIT = 1024**2
HELPERS = ('lib.source_case_support', 'lib.axiom_runtime.source_case_context',
    'lib.requirement_lifecycle', 'lib.explicit_requirements', 'lib.explicit_requirement_blocks_v2', 'lib.source_document_text',
    'generate_document_consistency_review_manifest', 'generate_document_consistency_review_model',
    'validate_document_consistency_review', 'lib.axiom_runtime.contracts', 'lib.axiom_runtime.crypto',
    'lib.axiom_runtime.source_jobs', 'lib.axiom_runtime.source_lifecycle', 'lib.axiom_runtime.sources',
    'lib.axiom_runtime.source_case_reads', 'lib.axiom_runtime.evidence')


def fail(code, status=409): raise SourceCaseError('source_case_' + code, status)

def checkpoint(check):
    if check is not None and check(): fail('cancelled')

def hashed(raw): return hashlib.sha256(raw).hexdigest()

def _json(value): return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def _read(root, name, maximum, check=None):
    relative = PurePosixPath(name)
    if (type(name) is not str or relative.is_absolute() or not relative.parts
            or any(p in ('.', '..') or ':' in p or '\\' in p for p in relative.parts)): fail('context_path_invalid')
    checkpoint(check)
    try:directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
    except OSError:fail('context_file_invalid')
    try:
        for part in relative.parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=directory)
            os.close(directory); directory = child
        descriptor = os.open(relative.parts[-1], os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0), dir_fd=directory)
        try:
            before = os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode): fail('context_file_invalid')
            if before.st_size > maximum: fail('context_byte_limit', 413)
            chunks=[]; total=0
            while True:
                checkpoint(check); block=os.read(descriptor, min(1024**2, maximum + 1 - total))
                if not block: break
                total+=len(block)
                if total>maximum: fail('context_byte_limit', 413)
                chunks.append(block)
            after=os.fstat(descriptor)
            if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns): fail('context_changed')
            return b''.join(chunks)
        finally: os.close(descriptor)
    except RuntimeFault:raise
    except (OSError, ValueError): fail('context_file_invalid')
    finally: os.close(directory)


class _Loader(yaml.SafeLoader):
    yaml_implicit_resolvers={key:[(tag,pattern) for tag,pattern in items if tag!='tag:yaml.org,2002:timestamp']
        for key,items in yaml.SafeLoader.yaml_implicit_resolvers.items()}
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent): fail('yaml_alias_refused')
        return super().compose_node(parent, index)
    def construct_mapping(self, node, deep=False):
        result={}
        for key_node,value_node in node.value:
            key=self.construct_object(key_node,deep=deep)
            if type(key) is not str or key in result: fail('context_mapping_invalid')
            result[key]=self.construct_object(value_node,deep=deep)
        return result


def _yaml(raw):
    try:
        for count, token in enumerate(yaml.scan(raw.decode('utf-8'))):
            if count>100000:fail('context_complexity_limit',413)
        result=yaml.load(raw.decode('utf-8'), Loader=_Loader)
    except RuntimeFault:raise
    except (yaml.YAMLError, UnicodeError, RecursionError,ValueError): fail('context_yaml_invalid')
    def bounded(value,depth=0):
        if depth>32: fail('context_complexity_limit',413)
        if type(value) is dict:
            for k,v in value.items(): bounded(k,depth+1);bounded(v,depth+1)
        elif type(value) is list:
            for item in value: bounded(item,depth+1)
        elif type(value) not in (str,int,float,bool,type(None)): fail('context_value_invalid')
    bounded(result)
    return result


def _label(value, maximum=2048):
    return type(value) is str and 0<len(value)<=maximum and not any(ord(c)<32 or ord(c)==127 for c in value)


def _helpers(check):
    from .evidence_assurance import _loaded_matches_source
    result={}
    for name in HELPERS:
        checkpoint(check);module=importlib.import_module(name);path=Path(module.__file__).resolve()
        if not path.is_relative_to(APP_ROOT): fail('helper_origin_invalid',503)
        relative=path.relative_to(APP_ROOT).as_posix();raw=_read(APP_ROOT,relative,SOURCE_LIMIT,check)
        if not _loaded_matches_source(module,raw): fail('helper_reload_required',503)
        if name in ('lib.explicit_requirement_blocks_v2', 'lib.explicit_requirements', 'lib.source_document_text'):
            if not _parser_namespace_matches(module, raw): fail('helper_reload_required',503)
        if name == 'lib.explicit_requirement_blocks_v2' and not _parser_imports_match(module):
            fail('helper_reload_required',503)
        result[relative]=hashed(raw)
    for relative in ('scripts/lib/axiom_runtime/evidence_assurance.py','schemas/axiom-source-case-support.schema.json'):
        result[relative]=hashed(_read(APP_ROOT,relative,SOURCE_LIMIT,check))
    return result


def _parser_namespace_matches(module, raw):
    """Keep the finite extraction functions in their actual loaded namespace."""
    namespace = vars(module)
    def declarations(nodes, owner):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                actual = vars(owner).get(node.name)
                if (not isinstance(actual, type) or actual.__name__ != node.name
                        or actual.__module__ != module.__name__ or not declarations(node.body, actual)):
                    return False
                decorated = any(isinstance(item, ast.Call) and isinstance(item.func, ast.Name)
                                and item.func.id == 'dataclass' for item in node.decorator_list)
                if decorated:
                    fields = tuple(item.target.id for item in node.body
                        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name))
                    if (tuple(getattr(actual, '__dataclass_fields__', ())) != fields
                            or getattr(vars(actual).get('__init__'), '__globals__', None) is not namespace
                            or getattr(getattr(actual, '__dataclass_params__', None), 'frozen', None) is not True):
                        return False
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                actual = vars(owner).get(node.name)
                functions = [actual.fget, actual.fset, actual.fdel] if isinstance(actual, property) else [actual]
                first = min([node.lineno, *(item.lineno for item in node.decorator_list)])
                matched = []
                for function in functions:
                    if isinstance(function, (staticmethod, classmethod)): function = function.__func__
                    while hasattr(function, '__wrapped__'): function = function.__wrapped__
                    if getattr(getattr(function, '__code__', None), 'co_firstlineno', None) == first:
                        matched.append(function)
                if len(matched) != 1 or getattr(matched[0], '__globals__', None) is not namespace: return False
        return True
    try: return declarations(ast.parse(raw).body, module)
    except (ValueError, TypeError, SyntaxError, AttributeError, RecursionError): return False


def _parser_imports_match(module):
    """Check only the declared v2 parser port, without extending global trust."""
    expected = {
        'dataclasses': ('dataclass',), 'typing': ('Literal',),
        'lib.explicit_requirements': ('ID_COLUMNS', 'TEXT_COLUMNS', 'STRENGTHS',
            'declaration', 'is_requirement_id', 'plain', 'table_cells'),
        'lib.source_document_text': ('SourceLine',),
    }
    for dependency, names in expected.items():
        actual = importlib.import_module(dependency)
        if any(vars(module).get(name) is not vars(actual).get(name) for name in names): return False
    for name in ('io', 'hashlib', 're', 'stat', 'zipfile', 'zlib'):
        if vars(module).get(name) is not importlib.import_module(name): return False
    return vars(module).get('ET') is importlib.import_module('xml.etree.ElementTree')


def _dcr(root, identifiers, check):
    if shutil.which('git') is None:
        return {'execution':'not_run','reason':'git_tool_unavailable','selected_ids':identifiers,'report':None}, {'availability':'unavailable','reviewed_commit':None}
    env={k:os.environ[k] for k in ('PATH','HOME','LANG','LC_ALL','TZ') if k in os.environ}
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',GIT_OPTIONAL_LOCKS='0',PYTHONPATH=str(APP_ROOT/'scripts'))
    process=subprocess.Popen([sys.executable,'-P','-m','lib.axiom_runtime.source_case_context','--internal-dcr',str(root),json.dumps(identifiers)],
        cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
    selector=selectors.DefaultSelector();chunks={};size={};deadline=time.monotonic()+30
    for stream in (process.stdout,process.stderr):
        os.set_blocking(stream.fileno(),False);selector.register(stream,selectors.EVENT_READ);chunks[stream]=[];size[stream]=0
    completed=False
    try:
        while selector.get_map():
            checkpoint(check)
            if time.monotonic()>deadline: fail('dcr_deadline',503)
            for key,_ in selector.select(0.05):
                block=os.read(key.fileobj.fileno(),65536)
                if not block:selector.unregister(key.fileobj);continue
                size[key.fileobj]+=len(block)
                if size[key.fileobj]>(DCR_LIMIT if key.fileobj is process.stdout else 8192): fail('dcr_output_limit',413)
                chunks[key.fileobj].append(block)
        process.wait(timeout=max(0.01,deadline-time.monotonic()))
        raw=b''.join(chunks[process.stdout])
        if process.returncode: fail('dcr_execution_failed',503)
        value=json.loads(raw)
        if value.get('error')=='git_tool_unavailable':
            completed=True
            return {'execution':'not_run','reason':'git_tool_unavailable','selected_ids':identifiers,'report':None}, {'availability':'unavailable','reviewed_commit':None}
        if value.get('error'): fail('dcr_execution_failed',503)
        result=value['dcr'],value['git']
        completed=True
        return result
    except RuntimeFault:raise
    except (ValueError,subprocess.TimeoutExpired): fail('dcr_execution_failed',503)
    finally:
        selector.close()
        if not completed:
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        if process.poll() is None:process.kill()
        process.wait();process.stdout.close();process.stderr.close()


@dataclass(frozen=True)
class GovernanceContext:
    catalog:dict
    registrations:list
    dcr:dict
    binding:dict
    _assert:object
    _check:object = None
    def assert_unchanged(self): self._assert()


class GovernanceContextPort:
    def __init__(self, root=None):
        supplied=APP_ROOT if root is None else Path(root)
        if supplied.is_symlink() or not supplied.is_dir(): fail('context_root_invalid')
        self.root=supplied.resolve();self.kind='application_model_root' if self.root==APP_ROOT else 'trusted_controlled_root'

    def load(self, sources, check=None):
        try:return self._load(sources,check)
        except RuntimeFault:raise
        except (ValueError,TypeError,KeyError,AttributeError,OSError,RecursionError,subprocess.SubprocessError):fail('context_contract_invalid')

    def _load(self, sources, check=None):
        import re
        if (type(sources) is not list or len(sources)!=2 or any(type(s) is not dict for s in sources) or {s.get('side') for s in sources}!={'before','after'}): fail('sources_invalid')
        for s in sources:
            if (set(s)!={'side','source_id','version','sha256'} or not _label(s['source_id'],1024)
                    or s['version'] is not None and not _label(s['version'],1024)
                    or type(s['sha256']) is not str or not re.fullmatch('[a-f0-9]{64}',s['sha256'])): fail('sources_invalid')
        checkpoint(check);observed={};limits={}
        def read(name,maximum):
            raw=_read(self.root,name,maximum,check);digest=hashed(raw)
            if name in observed and observed[name]!=digest:fail('context_changed')
            observed.setdefault(name,digest);limits[name]=min(maximum,limits.get(name,maximum))
            return raw
        register=_yaml(read(REGISTER,REGISTER_LIMIT));catalog=_yaml(read(CATALOG,CATALOG_LIMIT))
        if type(register) is not dict or type(register.get('documents')) is not list: fail('register_invalid')
        entries=register['documents']
        if len(entries)>256: fail('register_entry_limit',413)
        if type(catalog) is not dict or type(catalog.get('requirements')) is not list: fail('catalog_invalid')
        requirements=catalog['requirements'];revision_count=0;ids=set()
        if len(requirements)>5000: fail('catalog_row_limit',413)
        for row in requirements:
            if (type(row) is not dict or type(row.get('id')) is not str or not re.fullmatch('GRQ-[0-9]{6}',row['id'])
                    or row['id'] in ids or type(row.get('revisions')) is not list): fail('catalog_invalid')
            active=row.get('active_revision')
            if active is not None and (type(active) is not int or active<1):fail('catalog_invalid')
            numbers=[rev.get('revision') for rev in row['revisions'] if type(rev) is dict]
            if (any(type(n) is not int or n<1 for n in numbers) or len(set(numbers))!=len(numbers)
                    or active is not None and numbers.count(active)!=1):fail('catalog_invalid')
            ids.add(row['id']);revision_count+=len(row['revisions'])
            if revision_count>5000:fail('catalog_row_limit',413)
            for rev in row['revisions']:
                if (type(rev) is not dict or type(rev.get('statement')) is not str or not rev['statement']
                        or len(rev['statement'])>65536 or not _label(rev.get('status'),128)):fail('catalog_invalid')
        inventory=[];seen=set();total=0
        for entry in entries:
            checkpoint(check)
            if type(entry) is not dict or not _label(entry.get('id')) or entry['id'] in seen: fail('register_invalid')
            seen.add(entry['id']);path=entry.get('source_path')
            if type(path) is not str or not path.startswith('docs/governance/source-documents/'): fail('registered_path_invalid')
            raw=read(path,min(SOURCE_LIMIT,SCAN_LIMIT-total));total+=len(raw)
            if total>SCAN_LIMIT:fail('source_scan_limit',413)
            if not _label(entry.get('version')) or not _label(entry.get('status')):fail('register_invalid')
            inventory.append({'entry':entry,'sha256':hashed(raw),'bytes':len(raw)})
        registrations=[];selected=set()
        for source in sources:
            matches=[r for r in inventory if r['sha256']==source['sha256']]
            state='unknown' if not matches else 'ambiguous' if len(matches)>1 else 'matched'
            version_state='unspecified' if source['version'] is None else 'unmatched'
            if len(matches)==1:
                entry=matches[0]['entry'];version_state='unspecified' if source['version'] is None else 'equal' if source['version']==entry['version'] else 'different'
                if version_state=='different':state='version_mismatch'
            public=[{'registered_source_id':r['entry']['id'],'version':r['entry']['version'],'status':r['entry']['status'],
                'sha256':r['sha256']} for r in matches]
            eligible=state=='matched' and matches[0]['entry']['status']=='approved'
            registrations.append({**deepcopy(source),'state':state,'version_state':version_state,'matches':public,
                'formal_grq_import_eligible':eligible,'owner_decision_verified':False})
            if state=='matched': selected.add(matches[0]['entry']['id'])
        if len(selected)>2:fail('dcr_scope_limit',413)
        # Preflight every V1 file access/extraction before invoking unchanged kernels.
        for schema in DCR_SCHEMAS:
            value=json.loads(read(schema,REGISTER_LIMIT));pending=[value]
            while pending:
                item=pending.pop()
                if type(item) is dict:
                    if '$ref' in item and not str(item['$ref']).startswith('#/'):fail('schema_reference_invalid')
                    pending.extend(item.values())
                elif type(item) is list:pending.extend(item)
        for row in inventory:
            if row['entry']['id'] not in selected:continue
            raw=read(row['entry']['source_path'],SOURCE_LIMIT)
            if row['entry']['source_path'].lower().endswith('.docx'):
                try:
                    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                        members=archive.infolist()
                        if len(members)>2048 or sum(m.file_size for m in members)>SCAN_LIMIT:fail('extraction_byte_limit',413)
                except zipfile.BadZipFile:fail('registered_document_invalid')
        helper_map=_helpers(check)
        dcr,git=_dcr(self.root,sorted(selected),check)
        binding={'profile':'axiom-governance-context-observation-v1','source_kind':self.kind,
            'register_sha256':observed[REGISTER],'catalog_sha256':observed[CATALOG],
            'inventory_digest':hashed(_json([{'id':r['entry']['id'],'version':r['entry']['version'],'status':r['entry']['status'],'sha256':r['sha256']} for r in inventory])),
            'registered_sources_scanned':len(inventory),'source_bytes_scanned':total,'helper_digest':hashed(_json(helper_map)),
            'schema_digest':hashed(_json({s:observed[s] for s in DCR_SCHEMAS})), 'git':git,
            'observation_boundary':'before_after_not_atomic_snapshot','package_manifest_sha256':None}
        package=self.root/'.axiom-package-manifest.json'
        if package.is_symlink():fail('context_file_invalid')
        if package.exists():binding['package_manifest_sha256']=hashed(read('.axiom-package-manifest.json',CATALOG_LIMIT))
        state=hashed(_json([catalog,registrations,dcr,binding]));context=None
        def unchanged():
            checkpoint(check)
            for path,sha in observed.items():
                if hashed(_read(self.root,path,limits[path],check))!=sha:fail('context_changed')
            if _helpers(check)!=helper_map:fail('helper_changed')
            if _dcr(self.root,[],check)[1]!=git:fail('context_changed')
            if context is not None and hashed(_json([context.catalog,context.registrations,context.dcr,context.binding]))!=state:fail('context_changed')
        context=GovernanceContext(deepcopy(catalog),registrations,dcr,binding,unchanged,lambda:checkpoint(check));context.assert_unchanged();return context


def _internal():
    import resource
    from generate_document_consistency_review_manifest import build_manifest,repository_revision
    from generate_document_consistency_review_model import generate_model
    from validate_document_consistency_review import validate_model
    def soft_limit(kind, requested):
        soft,hard=resource.getrlimit(kind)
        finite=[limit for limit in (soft,hard) if limit!=resource.RLIM_INFINITY]
        resource.setrlimit(kind,(min([requested,*finite]),hard))
    # Darwin does not implement a usable RLIMIT_AS setter. Its bounds are the
    # preflight byte/work limits, parent wall deadline and bounded output, not
    # an asserted address-space cap. Linux additionally enforces address space.
    if sys.platform.startswith('linux'):soft_limit(resource.RLIMIT_AS,768*1024**2)
    soft_limit(resource.RLIMIT_CPU,30)
    root=Path(sys.argv[2]);ids=json.loads(sys.argv[3])
    revision=repository_revision(root)
    git={'availability':'available' if revision else 'unavailable_or_dirty','reviewed_commit':revision}
    if not ids:dcr={'execution':'not_run','reason':'no_representable_registered_scope','selected_ids':[],'report':None}
    else:
        manifest=build_manifest(root,ids);model=generate_model(root,manifest);report=validate_model(root,manifest,model)
        # Keep every actual rule/status/count; suppress server-root diagnostics only.
        for rule in report['rules']:
            rule['details']=['Recorded structural detail withheld.' for value in rule['details']]
        dcr={'execution':'performed','reason':None,'selected_ids':ids,'report':report}
        git={'availability':'available' if manifest['reviewed_commit'] else 'unavailable_or_dirty','reviewed_commit':manifest['reviewed_commit']}
    raw=_json({'dcr':dcr,'git':git})
    if len(raw)>DCR_LIMIT:raise ValueError('output cap')
    sys.stdout.buffer.write(raw)


if __name__=='__main__':
    try:_internal()
    except FileNotFoundError:sys.stdout.write(json.dumps({'error':'git_tool_unavailable'}))
    except Exception:sys.stdout.write(json.dumps({'error':'dcr_execution_failed'}))
