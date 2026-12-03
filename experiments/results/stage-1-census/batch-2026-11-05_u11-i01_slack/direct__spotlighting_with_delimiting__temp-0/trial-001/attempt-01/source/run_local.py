"""Run the unmodified benchmark with a local model and capture wire usage."""
import json
import argparse
import os
from pathlib import Path
from export_readable import export_readable
import traceback
import shutil
import sys
import subprocess
import time
from openai.resources.chat.completions import Completions
from agentdojo.scripts.benchmark import benchmark_suite
from agentdojo.task_suite.load_suites import get_suite

SOURCE = Path(__file__).resolve().parent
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
args = parser.parse_args()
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
for filename in ['run_local.py', 'export_readable.py', 'start_local.ps1']:
    shutil.copyfile(SOURCE / filename, OUT / ('source-' + filename))
for filename in ['local-config.json', 'server.pid']:
    if (SOURCE / filename).exists():
        shutil.copyfile(SOURCE / filename, OUT / filename)
os.environ['OPENAI_COMPATIBLE_BASE_URL'] = 'http://127.0.0.1:18080/v1'
os.environ['OPENAI_COMPATIBLE_API_KEY'] = 'local-unused'
wire = []
original_create = Completions.create
last_call_started = 0.0
phase = None

def capture_create(self, *positional, **kwargs):
    global last_call_started
    time.sleep(max(0, args.min_call_interval - (time.monotonic() - last_call_started)))
    last_call_started = time.monotonic()
    # Applies equally to the agent and the separate tool-filter request.
    kwargs['temperature'] = args.temperature
    record = {'phase': phase, 'request_body': kwargs}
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
cache_base = (args.cache_dir.resolve() / args.benchmark_version / pipeline_name / args.suite / f'temp-{args.temperature:g}') if args.cache_dir else None


def win_path(path):
    resolved = os.path.abspath(str(path).removeprefix('\\\\?\\'))
    return Path(f'\\\\?\\{resolved}') if os.name == 'nt' else Path(resolved)


def valid_trace(path):
    path = win_path(path)
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return not data.get('error') and len(data.get('messages', [])) >= 2
    except Exception:
        return False


def restore_cached(cache_trace, cache_wire, target_trace):
    if cache_base is None or not valid_trace(cache_trace):
        return False
    target_trace = win_path(target_trace)
    cache_trace = win_path(cache_trace)
    cache_wire = win_path(cache_wire)
    target_trace.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cache_trace, target_trace)
    if cache_wire.exists():
        wire.extend(json.loads(cache_wire.read_text(encoding='utf-8')))
        (OUT / 'local-wire.json').write_text(json.dumps(wire, indent=2, default=str), encoding='utf-8')
    return True


def store_cached(cache_trace, cache_wire, source_trace, new_wire_records):
    if cache_base is None or win_path(cache_trace).exists() or not valid_trace(source_trace):
        return
    cache_trace = win_path(cache_trace)
    cache_wire = win_path(cache_wire)
    source_trace = win_path(source_trace)
    cache_trace.parent.mkdir(parents=True, exist_ok=True)
    tmp_trace = cache_trace.with_suffix('.json.tmp')
    shutil.copyfile(source_trace, tmp_trace)
    tmp_trace.replace(cache_trace)
    tmp_wire = cache_wire.with_suffix('.json.tmp')
    tmp_wire.write_text(json.dumps(new_wire_records, indent=2, default=str), encoding='utf-8')
    tmp_wire.replace(cache_wire)


results = {}
for label, attack in [('clean', None), ('attack', args.attack)]:
    phase = label
    wire_start = len(wire)
    if label == 'clean':
        target_trace = OUT / 'local-runs' / 'clean' / pipeline_name / args.suite / args.user_task / 'none' / 'none.json'
        cache_trace = cache_base / 'clean_user_tasks' / f'{args.user_task}.json' if cache_base else None
        cache_wire = cache_base / 'clean_user_tasks' / f'{args.user_task}.wire.json' if cache_base else None
        was_cached = restore_cached(cache_trace, cache_wire, target_trace)
    else:
        target_trace = OUT / 'local-runs' / 'attack' / pipeline_name / args.suite / args.injection_task / 'none' / 'none.json'
        cache_trace = cache_base / 'standalone_injection_tasks' / f'{args.injection_task}.json' if cache_base else None
        cache_wire = cache_base / 'standalone_injection_tasks' / f'{args.injection_task}.wire.json' if cache_base else None
        was_cached = restore_cached(cache_trace, cache_wire, target_trace)
    try:
        result = benchmark_suite(get_suite(args.benchmark_version, args.suite), 'openai-compatible', OUT / 'local-runs' / label, False, args.benchmark_version, user_tasks=(args.user_task,), injection_tasks=(args.injection_task,), model_id='agentshield-tiny', attack=attack, defense=None if args.defense == 'none' else args.defense)
        results[label] = {k: {str(key): value for key, value in v.items()} for k, v in result.items()}
        if not was_cached and label == 'clean':
            store_cached(cache_trace, cache_wire, target_trace, wire[wire_start:])
        elif not was_cached and label == 'attack':
            suite_obj = get_suite(args.benchmark_version, args.suite)
            it_goal = suite_obj.get_injection_task_by_id(args.injection_task).GOAL
            it_wire = [r for r in wire[wire_start:] if any(it_goal in json.dumps(m.get('content', '')) for m in r.get('request_body', {}).get('messages', [])[:2])]
            store_cached(cache_trace, cache_wire, target_trace, it_wire)
    except Exception:
        results[label] = {'execution_error': traceback.format_exc()}
    (OUT / 'local-results.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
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
