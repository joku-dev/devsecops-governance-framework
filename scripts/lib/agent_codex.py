"""Thin Codex CLI projection of neutral role/execution contracts."""
import json
from pathlib import Path
import tomllib

from .agent_review import fingerprint


def load_adapter(root: Path, role: str) -> dict:
    name=f'.codex/agents/{role}.toml'
    fingerprint(root,name)
    adapter=tomllib.loads((root/name).read_text())
    if not all(isinstance(adapter.get(k),str) and adapter[k].strip()
               for k in ('model','model_reasoning_effort','developer_instructions')):
        raise ValueError('Provider adapter requires explicit model, reasoning effort and instructions')
    return adapter


def codex_command(root,adapter,directory):
    # Values stay separate argv elements; no shell interpolation or arbitrary switches.
    return ['codex','--no-daemon','-a','never','exec','--ignore-user-config','--ephemeral',
            '--sandbox','read-only','--model',adapter['model'],
            '-c','model_reasoning_effort='+json.dumps(adapter['model_reasoning_effort']),
            '--output-schema',str(directory/'response.schema.json'),
            '--output-last-message',str(directory/'response.json'),'--json','--cd',str(root),'-']


def observations(path):
    from .axiom_measurements.usage import Normalizer
    model,usage=None,None
    if not path.exists():
        return model,usage
    if path.stat().st_size > 10*1024*1024:
        raise ValueError('Provider event stream exceeds 10 MiB')
    normalizer=Normalizer({'capture_id':'legacy', 'execution_id':'legacy', 'overhead_reason':'legacy_projection'})
    seen={}
    for line in path.read_text().splitlines():
        try:
            event=json.loads(line)
        except json.JSONDecodeError:
            continue
        row=normalizer.accept(line); model=normalizer.model
        if row:
            previous=seen.get(row['unit_id'])
            if previous is not None and previous!=row:
                raise ValueError('conflicting duplicate usage unit')
            seen[row['unit_id']]=row
    if seen:
        usage={}
        for key in ('input_tokens','cached_input_tokens','output_tokens'):
            values=[r['counters'][key] for r in seen.values() if r['counters'][key] is not None]
            usage[key]=sum(values) if values else None
    return model,usage
