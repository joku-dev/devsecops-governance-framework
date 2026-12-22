"""Current advisory source-delta/GRQ/DCR join, never an adoption or case writer."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from lib import requirement_lifecycle as lifecycle
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json
from lib.axiom_runtime.crypto import canonical_bytes

ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'axiom-source-case-support-v1'
SCHEMA = 'schemas/axiom-source-case-support.schema.json'
MAX_DTO_BYTES = 1024**2
MAX_ROWS = 5000
MAX_COMPARISONS = 100000
MAX_TEXT_WORK = 100000000
FLAGS = ('source_register_updated','formal_grq_case_created','source_adoption_verified',
         'derivation_authorized','blocking_authorized','governance_acceptance')


class SourceCaseError(RuntimeFault):
    """Stable transport code; raw model/file/parser diagnostics stay private."""


def fail(code,status=409): raise SourceCaseError('source_case_' + code,status)


def encoded(value):
    budget=0;nodes=0
    def visit(item,depth=0):
        nonlocal budget,nodes
        nodes+=1
        if depth>32 or nodes>100000:fail('dto_complexity_limit',413)
        if type(item) is dict:
            budget+=2+len(item)*2
            for key,child in item.items():
                if type(key) is not str:fail('dto_invalid')
                visit(key,depth+1);visit(child,depth+1)
        elif type(item) is list:
            budget+=2+len(item)
            for child in item:visit(child,depth+1)
        elif type(item) is str:
            if len(item)>MAX_DTO_BYTES:fail('dto_byte_limit',413)
            try:budget+=len(item.encode('utf-8'))+2
            except UnicodeError:fail('dto_invalid')
        elif type(item) in (int,float,bool,type(None)):budget+=4
        else:fail('dto_invalid')
        if budget>MAX_DTO_BYTES:fail('dto_byte_limit',413)
    visit(value)
    try:raw=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
    except (ValueError,TypeError,UnicodeError,RecursionError):fail('dto_invalid')
    if len(raw)>MAX_DTO_BYTES:fail('dto_byte_limit',413)
    return raw


def validate(value):
    encoded(value)
    try:
        schema=json.loads((ROOT/SCHEMA).read_text())
        Draft202012Validator(schema,format_checker=FormatChecker()).validate(value)
    except ValidationError:fail('dto_invalid')
    if {r['side'] for r in value['registrations']}!={'before','after'}:fail('dto_invalid')
    if value['dcr']['report'] is not None:
        report=value['dcr']['report']
        if (sorted(r['rule_id'] for r in report['rules'])!=['DCR-'+str(i).zfill(3) for i in range(1,11)]
                or sorted(report['scope']['source_ids'])!=sorted(value['dcr']['selected_ids'])
                or report['scope']['source_count']!=len(value['dcr']['selected_ids'])
                or report['reviewed_commit']!=value['current_context']['git']['reviewed_commit']):fail('dto_invalid')


def _digest(value):return hashlib.sha512(canonical_bytes(value)).hexdigest()


def build(graph,comparison,review,context,*,generated_at):
    context.assert_unchanged()
    try:
        raw=deepcopy(comparison);claim=raw.pop('comparison_digest')
        if claim!=graph['comparison_digest'] or _digest(raw)!=claim:fail('comparison_binding_invalid')
        raw=deepcopy(review);claim=raw.pop('review_digest')
        if (_digest(raw)!=claim or review['comparison_digest']!=graph['comparison_digest']
                or review['review_semantics']!='recommendation_only'):fail('review_binding_invalid')
        registrations={row['side']:row for row in context.registrations}
        if set(registrations)!={'before','after'}:fail('context_sources_invalid')
        for side in ('before','after'):
            original=comparison[side];source=original['source'];bound=registrations[side]
            if (graph['originals'][side]['content_digest']!=original['source_digest']
                    or bound['source_id']!=source['source_id'] or bound['version']!=source['version']
                    or bound['sha256']!=original['source_sha256']):fail('context_sources_invalid')
        rows=[];keys=set()
        for index,delta in enumerate(comparison['deltas']):
            for side,key in (('before','target_requirement'),('after','candidate_requirement')):
                value=delta[key]
                if value is None:continue
                identity=(side,value['source_requirement_id'])
                if identity in keys:fail('duplicate_requirement')
                keys.add(identity)
                rows.append({'delta_index':index,'delta_status':delta['status'],'side':side,
                    **{name:deepcopy(value[name]) for name in ('source_requirement_id','statement','strength','declared_strength','context','hierarchy','source_locator')}})
                if len(rows)>MAX_ROWS:fail('analysis_row_limit',413)
        # Response/text budget is checked before any SequenceMatcher work.
        encoded(rows)
        active=lifecycle.active_revisions(context.catalog)
        comparisons=len(rows)*len(active)
        if comparisons>MAX_COMPARISONS:fail('analysis_comparison_limit',413)
        row_work=sum(len(lifecycle.normalize(row['statement'])) for row in rows)
        catalog_work=sum(len(lifecycle.normalize(revision['statement'])) for _,revision in active)
        if row_work*catalog_work>MAX_TEXT_WORK:fail('analysis_text_limit',413)
        for row in rows:
            check=getattr(context,'_check',None)
            if check is not None:check()
            row['analysis']=lifecycle.analyze_statement(row['statement'],context.catalog)
        result={'schema_version':1,'profile':PROFILE,'classification':'current_decision_support',
            'generated_at':generated_at,'graph':deepcopy(graph),
            'recorded_review':{'decision':review['decision'],'review_digest':review['review_digest'],
                'comparison_digest':review['comparison_digest'],'review_semantics':'recommendation_only'},
            'current_context':deepcopy(context.binding),'registrations':deepcopy(context.registrations),
            'grq':{'execution':'performed','active_revision_count':len(active),'comparisons':comparisons,
                'matching_text_work':row_work*catalog_work,'rows':rows},'dcr':deepcopy(context.dcr),
            'operator_readiness':{'source_owner_decision_required':True,'semantic_review':'not_run',
                'formal_case_creation':'not_performed','grq_activation':'not_performed',
                'per_side':[{'side':row['side'],'formal_grq_import_eligible':row['formal_grq_import_eligible'],
                    'reason':'registered_approved_exact_bytes' if row['formal_grq_import_eligible'] else 'registered_source_not_approved' if row['state']=='matched' else row['state']} for row in context.registrations]},
            **{name:False for name in FLAGS}}
        validate(result);context.assert_unchanged();return result
    except RuntimeFault:raise
    except (KeyError,ValueError,TypeError,AttributeError,RecursionError):fail('stored_contract_invalid')
