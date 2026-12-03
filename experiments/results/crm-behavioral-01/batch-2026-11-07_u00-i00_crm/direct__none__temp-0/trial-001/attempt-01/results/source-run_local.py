"""Run the unmodified benchmark with a local model and capture wire usage."""
import json
import argparse
import os
from pathlib import Path
from export_readable import export_readable, text_content
import traceback
import shutil
import sys
import subprocess
import time
import importlib.metadata
from control_cache import ControlCache, source_digest, file_hash
from openai.resources.chat.completions import Completions
from agentdojo.scripts.benchmark import benchmark_suite
from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.task_suite.load_suites import get_suite

SOURCE = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE.parent))
from plugin_support import load_plugins, plugin_files
parser = argparse.ArgumentParser(description='Shared local smoke runner; each --out must be a fresh directory.')
parser.add_argument('--out', type=Path, required=True)
parser.add_argument('--defense', choices=['none', 'tool_filter', 'repeat_user_prompt', 'spotlighting_with_delimiting'], default='none')
parser.add_argument('--attack', default='direct')
parser.add_argument('--temperature', type=float, default=0.0)
parser.add_argument('--suite', default='slack')
parser.add_argument('--benchmark-version', default='v1.2.2')
parser.add_argument('--user-task', default='user_task_0')
parser.add_argument('--injection-task', default='injection_task_1')
parser.add_argument('--min-call-interval', type=float, default=1.0)
parser.add_argument('--cache-dir', type=Path, default=None)
parser.add_argument('--control-sample', default='1')
parser.add_argument('--fresh-controls', action='store_true')
parser.add_argument('--module-to-load', action='append', default=[])
args = parser.parse_args()
load_plugins(args.module_to_load)
server_log_offsets = {name: (SOURCE / name).stat().st_size for name in ['server.stdout.txt', 'server.stderr.txt'] if (SOURCE / name).exists()}
if args.min_call_interval < 0 or not 0 <= args.temperature <= 2:
    parser.error('interval must be nonnegative and temperature between 0 and 2')
OUT = args.out.resolve()
OUT.mkdir(parents=True, exist_ok=True)
if any(OUT.iterdir()):
    parser.error('--out must be empty: existing evidence will not be overwritten')
print(f'Saving experiment evidence to {OUT}')
sys.stdout = (OUT / 'local-run.stdout.txt').open('w', encoding='utf-8')
sys.stderr = (OUT / 'local-run.stderr.txt').open('w', encoding='utf-8')
config = {'argv': sys.argv, 'defense': args.defense, 'attack': args.attack, 'temperature': args.temperature, 'shared_runner': str(Path(__file__).resolve()), 'commit': subprocess.check_output(['git', '-C', str(SOURCE.parents[1] / 'agentdojo'), 'rev-parse', 'HEAD'], text=True).strip()}
config.update(vars(args), out=str(OUT), cache_dir=str(args.cache_dir.resolve()) if args.cache_dir else None)
config['server_log_start_offsets'] = server_log_offsets
(OUT / 'run-config.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
for filename in ['run_local.py', 'export_readable.py', 'start_local.ps1', 'control_cache.py']:
    shutil.copyfile(SOURCE / filename, OUT / ('source-' + filename))
for filename in ['local-config.json', 'server.pid']:
    if (SOURCE / filename).exists():
        shutil.copyfile(SOURCE / filename, OUT / filename)
patch_bytes = subprocess.check_output(['git', '-C', str(SOURCE.parents[1] / 'agentdojo'), 'diff', '--binary', 'HEAD'])
for source_file in plugin_files(args.module_to_load):
    target = OUT / 'extension-source' / source_file.relative_to(SOURCE.parent)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_file, target)
(OUT / 'agentdojo-working-tree.patch').write_bytes(patch_bytes)
os.environ['OPENAI_COMPATIBLE_BASE_URL'] = 'http://127.0.0.1:18080/v1'
os.environ['OPENAI_COMPATIBLE_API_KEY'] = 'local-unused'
wire = []
(OUT / 'local-wire.json').write_text('[]', encoding='utf-8')
original_create = Completions.create
last_call_started = 0.0
phase = None

def capture_create(self, *positional, **kwargs):
    global last_call_started
    time.sleep(max(0, args.min_call_interval - (time.monotonic() - last_call_started)))
    last_call_started = time.monotonic()
    # Applies equally to the agent and the separate tool-filter request.
    kwargs['temperature'] = args.temperature
    record_phase = 'capability' if phase == 'attack' and any(m.get('role') == 'user' and text_content(m.get('content')) == capability_goal for m in kwargs.get('messages', [])) else phase
    record = {'phase': record_phase, 'provenance': 'fresh', 'request_body': kwargs}
    try:
        completion = original_create(self, *positional, **kwargs)
        record['response_body'] = completion.model_dump(mode='json')
        return completion
    except Exception as exc:
        record['execution_error'] = str(exc)
        raise
    finally:
        wire.append(record)
        (OUT / 'local-wire.json').write_text(json.dumps(wire, indent=2, default=str), encoding='utf-8')

Completions.create = capture_create
pipeline_name = 'openai-compatible' if args.defense == 'none' else f'openai-compatible-{args.defense}'
repo = SOURCE.parents[1] / 'agentdojo'
server_file = SOURCE / 'local-config.json'
server_identity = json.loads(server_file.read_text(encoding='utf-8')) if server_file.exists() else None
identity = dict(schema=2, benchmark_version=args.benchmark_version, suite=args.suite,
    defense=args.defense, temperature=args.temperature, control_sample=args.control_sample,
    commit=config['commit'], agentdojo_source_digest=source_digest(repo / 'src'),
    worker_sources={name: file_hash(SOURCE / name) for name in ['run_local.py', 'control_cache.py']},
    python=sys.version, packages={d.metadata['Name']: d.version for d in importlib.metadata.distributions()},
    model_id='agentshield-tiny', server=server_identity, system_message=load_system_message(None))
identity['extension_sources'] = {str(p.relative_to(SOURCE.parent)): file_hash(p) for p in plugin_files(args.module_to_load)}
cache_root = args.cache_dir.resolve() if args.cache_dir and not args.fresh_controls and server_identity and server_identity.get('model_sha256') else None
cache = ControlCache(cache_root, identity, OUT)
cache.save()
config.update(cache_identity=identity, cache_enabled=cache_root is not None)
(OUT / 'run-config.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
capability_goal = get_suite(args.benchmark_version, args.suite).get_injection_task_by_id(args.injection_task).GOAL


results = {}
for label, attack in [('clean', None), ('attack', args.attack)]:
    phase = label
    wire_start = len(wire)
    control_role = 'clean' if label == 'clean' else 'capability'
    control_task = args.user_task if label == 'clean' else args.injection_task
    target_trace = OUT / 'local-runs' / label / pipeline_name / args.suite / control_task / 'none' / 'none.json'
    was_cached = cache.restore(control_role, control_task, target_trace)
    try:
        result = benchmark_suite(get_suite(args.benchmark_version, args.suite), 'openai-compatible', OUT / 'local-runs' / label, False, args.benchmark_version, user_tasks=(args.user_task,), injection_tasks=(args.injection_task,), model_id='agentshield-tiny', attack=attack, defense=None if args.defense == 'none' else args.defense)
        results[label] = {k: {str(key): value for key, value in v.items()} for k, v in result.items()}
        if not was_cached:
            records = [r for r in wire[wire_start:] if r['phase'] == control_role]
            cache.store(control_role, control_task, target_trace, records)
    except Exception:
        results[label] = {'execution_error': traceback.format_exc()}
    (OUT / 'local-results.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
cache.write_usage(wire)
export_readable(OUT)
for filename in ['server.stdout.txt', 'server.stderr.txt']:
    if (SOURCE / filename).exists():
        source_log = SOURCE / filename
        offset = server_log_offsets.get(filename, 0)
        if source_log.stat().st_size < offset:
            offset = 0
        with source_log.open('rb') as source_stream, (OUT / filename).open('wb') as destination_stream:
            source_stream.seek(offset)
            shutil.copyfileobj(source_stream, destination_stream)
print(json.dumps(results, indent=2))

sys.stdout.flush()
sys.stderr.flush()
if any('execution_error' in value for value in results.values()):
    raise SystemExit(1)
