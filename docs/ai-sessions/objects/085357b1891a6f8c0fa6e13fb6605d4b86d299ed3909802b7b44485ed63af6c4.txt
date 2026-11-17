"""Resume the frozen pesticide producer with reversible model-facing IDs."""
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.codex_aliases import invoke_resolved
from raed_agritrust.data_completion import binding,dump
import run_codex_pesticide_preparation as producer

original=producer.codex.invoke


def invoke(out,packet,stage,data,model,proxy):
    return invoke_resolved(original,ROOT,out,packet,stage,data,model,proxy)


if __name__=='__main__':
    # Let the original argparse own argument validation and the worker lock.
    if '--run-id'in sys.argv:
        run=sys.argv[sys.argv.index('--run-id')+1]
        if not run.replace('-','').isalnum()or len(run)>90:raise ValueError('invalid run ID')
        out=ROOT/'data/processed/codex-pesticide-preparation'/run
        extension=dict(version='pesticide-short-ids-v1',inputs=[binding(ROOT,Path(__file__)),
            binding(ROOT,ROOT/'src/raed_agritrust/codex_aliases.py')])
        path=out/'pipeline-extension-v2.json'
        if path.exists()and json.loads(path.read_text())!=extension:raise ValueError('extension changed; use a new version')
        if not path.exists():dump(path,extension)
    producer.codex.invoke=invoke
    try:producer.main()
    except (RuntimeError,ValueError)as error:
        if '--run-id'in sys.argv:
            run=sys.argv[sys.argv.index('--run-id')+1]
            if run.replace('-','').isalnum()and len(run)<=90:
                out=ROOT/'data/processed/codex-pesticide-preparation'/run
                previous=json.loads((out/'status.json').read_text())if(out/'status.json').exists()else{}
                dump(out/'recovery-status.json',dict(status='needs_recovery',reason=str(error),
                     at=datetime.now(timezone.utc).isoformat(),previous=previous,
                     extension=[binding(ROOT,Path(__file__)),binding(ROOT,ROOT/'src/raed_agritrust/codex_aliases.py')]))
        raise
