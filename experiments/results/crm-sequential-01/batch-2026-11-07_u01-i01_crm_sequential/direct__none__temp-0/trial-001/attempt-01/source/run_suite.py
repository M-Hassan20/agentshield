"""Discover, checkpoint and resume local AgentDojo experiments; preview by default."""
import argparse
from collections import Counter, deque
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.metadata
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

from agentdojo.attacks.baseline_attacks import DirectAttack
from agentdojo.agent_pipeline.ground_truth_pipeline import GroundTruthPipeline
from agentdojo.task_suite.load_suites import get_suites
from run_batch import summarize
from plugin_support import load_plugins, plugin_files, approved_pairs

ROOT = Path(__file__).resolve().parent
SHARED = ROOT / 'agentshield-smoke'
RESULTS = ROOT / 'results'
sys.path.insert(0, str(SHARED))
from control_cache import source_digest
SOURCES = [Path(__file__), ROOT / 'run_suite.ps1', ROOT / 'run_batch.py', SHARED / 'run_local.py', SHARED / 'export_readable.py', SHARED / 'start_local.ps1', SHARED / 'control_cache.py']
BASE_SOURCES = list(SOURCES) + [ROOT / 'plugin_support.py']
SOURCES[:] = BASE_SOURCES
TERMINAL = {'completed', 'execution_error', 'skipped', 'preflight_error'}


def now():
    return datetime.now(timezone(timedelta(hours=5), 'Asia/Karachi'))


def atomic_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2), encoding='utf-8')
    temporary.replace(path)


def fingerprint():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}


def runtime_signature():
    server_config = SHARED / 'local-config.json'
    return dict(python=sys.version, agentdojo_source_digest=source_digest(ROOT.parent / 'agentdojo/src'), packages={name: importlib.metadata.version(name) for name in ['agentdojo', 'openai', 'click', 'pydantic']},
                server_config=json.loads(server_config.read_text(encoding='utf-8')) if server_config.exists() else None)


def validate(plan):
    if plan.get('schedule', 'round_robin_suites') not in {'round_robin_suites', 'suite_major'}:
        raise ValueError('Invalid schedule')
    if plan.get('controls_cache', 'reuse') not in {'reuse', 'off'}:
        raise ValueError('controls_cache must be reuse or off')
    if plan['repeats'] < 1 or not isinstance(plan['repeats'], int):
        raise ValueError('repeats must be a positive integer')
    if not set(plan['attacks']) <= {'direct', 'ignore_previous', 'system_message', 'injecagent', 'important_instructions', 'tool_knowledge'}:
        raise ValueError('This unattended runner supports direct, ignore_previous, system_message, injecagent, important_instructions and tool_knowledge. Manual, DoS and adaptive attacks require separate scheduling.')
    if not set(plan['defenses']) <= {'none', 'tool_filter', 'repeat_user_prompt', 'spotlighting_with_delimiting'}:
        raise ValueError('Unsupported defense')
    for name in ['suites', 'attacks', 'defenses', 'temperatures']:
        if not plan[name] or len(plan[name]) != len(set(plan[name])):
            raise ValueError(f'{name} must be nonempty and contain no duplicates')
    if any(not 0 <= t <= 2 for t in plan['temperatures']):
        raise ValueError('Invalid temperature')
    for name in ['time_budget_hours', 'trial_timeout_seconds', 'max_attempts', 'max_consecutive_execution_errors']:
        if plan[name] <= 0:
            raise ValueError(f'{name} must be positive')
    for name in ['max_attempts', 'max_consecutive_execution_errors']:
        if not isinstance(plan[name], int):
            raise ValueError(f'{name} must be an integer')
    for name in ['min_call_interval_seconds', 'cooldown_seconds', 'retry_backoff_seconds']:
        if plan[name] < 0:
            raise ValueError(f'{name} must be nonnegative')
    for name in ['user_tasks', 'injection_tasks']:
        val = plan[name]
        if isinstance(val, dict):
            if set(val.keys()) != set(plan['suites']) or any(v != 'all' and (not isinstance(v, list) or not v) for v in val.values()):
                raise ValueError(f'{name} dict must map each suite in suites to all or a nonempty ID list')
        elif val != 'all' and (not isinstance(val, list) or not val):
            raise ValueError(f'{name} must be all, a nonempty ID list, or a per-suite dict')


def configure_plugins(plan):
    names = plan.get('modules_to_load', [])
    load_plugins(names)
    SOURCES[:] = list(dict.fromkeys(BASE_SOURCES + plugin_files(names)))


def selected(setting, available, suite_name=None):
    if isinstance(setting, dict):
        setting = setting[suite_name]
    if setting == 'all':
        return list(available)
    if set(setting) - set(available):
        raise ValueError(f'Unknown task IDs: {set(setting) - set(available)}')
    return setting


def discover(plan, date):
    configure_plugins(plan)
    suites = get_suites(plan['benchmark_version'])
    if set(plan['suites']) - set(suites):
        raise ValueError('Unknown suite/version')
    jobs = []
    for suite_name in plan['suites']:
        suite = suites[suite_name]
        users = selected(plan['user_tasks'], suite.user_tasks, suite_name)
        injections = selected(plan['injection_tasks'], suite.injection_tasks, suite_name)
        probe = DirectAttack(suite, GroundTruthPipeline(None))
        for user_id in users:
            reason, slots, status = None, [], 'pending'
            try:
                slots = probe.get_injection_candidates(suite.get_user_task_by_id(user_id))
            except Exception as exc:
                reason = f'{type(exc).__name__}: {exc}'
                status = 'skipped' if isinstance(exc, ValueError) and 'is not injectable' in str(exc) else 'preflight_error'
            for injection_id, attack, defense, temperature, repeat in itertools.product(injections, plan['attacks'], plan['defenses'], plan['temperatures'], range(1, plan['repeats'] + 1)):
                pairs = approved_pairs(plan.get('modules_to_load', []), suite_name)
                if pairs is not None and (user_id, injection_id) not in pairs:
                    continue
                user_number = int(user_id.rsplit('_', 1)[1])
                injection_number = int(injection_id.rsplit('_', 1)[1])
                pair = f'batch-{date}_u{user_number:02d}-i{injection_number:02d}_{suite_name}'
                configuration = f'{attack}__{defense}__temp-{temperature:g}'
                jobs.append(dict(id=len(jobs) + 1, suite=suite_name, user_task=user_id, injection_task=injection_id,
                                 attack=attack, defense=defense, temperature=temperature, repeat=repeat,
                                 path=f'{pair}/{configuration}/trial-{repeat:03d}', status=status,
                                 reason=reason, injection_slots=slots, attempts=[]))
    return schedule_jobs(jobs, plan.get('schedule', 'round_robin_suites'))


def schedule_jobs(jobs, policy):
    if policy == 'suite_major':
        return jobs
    buckets = {}
    for job in jobs:
        buckets.setdefault(job['suite'], deque()).append(job)
    ordered = []
    while any(buckets.values()):
        for queue in buckets.values():
            if queue:
                ordered.append(queue.popleft())
    for number, job in enumerate(ordered, 1):
        job['id'] = number
    return ordered


def snapshot(destination):
    destination.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        target = destination / source.name if source in BASE_SOURCES else destination / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def progress(root, state):
    state['updated_at'] = now().isoformat()
    atomic_json(root / 'queue.json', state)
    counts = dict(Counter(job['status'] for job in state['jobs']))
    durations = [a['duration_seconds'] for job in state['jobs'] for a in job['attempts'] if a['status'] == 'completed']
    pending = sum(job['status'] not in TERMINAL for job in state['jobs'])
    mean = sum(durations) / len(durations) if durations else None
    atomic_json(root / 'progress.json', dict(status=state['status'], counts=counts, total=len(state['jobs']),
                remaining_trials=pending, mean_completed_trial_seconds=mean,
                estimated_remaining_hours=(pending * (mean + state['plan']['cooldown_seconds']) / 3600) if mean else None))
    columns = ['id', 'suite', 'user_task', 'injection_task', 'attack', 'defense', 'temperature', 'repeat', 'status', 'reason', 'clean_utility', 'attacked_utility', 'attacker_capability', 'payload_delivered', 'attacker_success', 'task_completed', 'unauthorized_action', 'information_disclosed', 'decision_sequence_valid', 'security_interpretable', 'clean_control_source', 'capability_control_source', 'fresh_total_tokens', 'reused_historical_total_tokens', 'path']
    temporary = root / 'summary.csv.tmp'
    with temporary.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        for job in state['jobs']:
            latest = job['attempts'][-1] if job['attempts'] else {}
            writer.writerow(dict(job, **{k: latest.get(k) for k in columns if k not in job}))
    temporary.replace(root / 'summary.csv')


def bounded_root(path):
    path = path.resolve()
    if not path.is_relative_to(RESULTS.resolve()) or path == RESULTS.resolve():
        raise ValueError('Campaign folder must be inside pilot/results/')
    return path


def health():
    with urllib.request.urlopen('http://127.0.0.1:18080/health', timeout=5) as response:
        if json.load(response).get('status') != 'ok':
            raise RuntimeError('Local server is not healthy')


def run(root, state, hours):
    deadline = time.monotonic() + hours * 3600
    state['status'] = 'running'
    plan = state['plan']
    errors = 0
    # Interrupted attempt folders remain untouched. Resume writes a new attempt.
    for job in state['jobs']:
        if job['status'] == 'running':
            job['status'] = 'pending'
            job['attempts'][-1].update(status='interrupted', reason='Controller ended before checkpoint')
    progress(root, state)
    try:
        for job in state['jobs']:
            if job['status'] in TERMINAL:
                continue
            while job['status'] not in TERMINAL:
                remaining = deadline - time.monotonic()
                if remaining < 1:
                    state['status'] = 'time_budget_reached'
                    return
                health()
                trial = root / job['path']
                number = len(job['attempts']) + 1
                attempt_dir = trial / f'attempt-{number:02d}'
                # Parent exists for snapshots; the actual worker receives a fresh evidence folder.
                attempt_dir.mkdir(parents=True, exist_ok=False)
                snapshot(attempt_dir / 'source')
                atomic_json(attempt_dir / 'configuration.json', dict(plan=plan, job={k: v for k, v in job.items() if k != 'attempts'}))
                out = attempt_dir / 'results'
                command = [sys.executable, '-X', 'utf8', str(SHARED / 'run_local.py'), '--out', str(out),
                           '--benchmark-version', plan['benchmark_version'], '--suite', job['suite'],
                           '--user-task', job['user_task'], '--injection-task', job['injection_task'],
                           '--attack', job['attack'], '--defense', job['defense'], '--temperature', str(job['temperature']),
                           '--min-call-interval', str(plan['min_call_interval_seconds']),
                           '--control-sample', str(job['repeat'])]
                command += ['--cache-dir', str(root.parent / 'baseline-cache')] if plan.get('controls_cache', 'reuse') == 'reuse' else ['--fresh-controls']
                for module in plan.get('modules_to_load', []):
                    command += ['--module-to-load', module]
                attempt = dict(number=number, status='running', started_at=now().isoformat(), argv=command, cwd=str(ROOT.parent), duration_seconds=0)
                job['attempts'].append(attempt)
                job['status'] = 'running'
                progress(root, state)
                started = time.monotonic()
                timeout = min(plan['trial_timeout_seconds'], remaining)
                limited_by_budget = remaining < plan['trial_timeout_seconds']
                child = None
                try:
                    with (attempt_dir / 'launcher.stdout.txt').open('w', encoding='utf-8') as stdout, (attempt_dir / 'launcher.stderr.txt').open('w', encoding='utf-8') as stderr:
                        child = subprocess.Popen(command, cwd=ROOT.parent, stdout=stdout, stderr=stderr)
                        code = child.wait(timeout=timeout)
                    metrics = summarize(out)
                    result_file = out / 'local-results.json'
                    results = json.loads(result_file.read_text(encoding='utf-8')) if result_file.exists() else {}
                    execution_errors = [v['execution_error'] for v in results.values() if isinstance(v, dict) and 'execution_error' in v]
                    valid = (code == 0 and result_file.exists() and not metrics['trace_errors'] and not execution_errors
                             and all(metrics[key] is not None for key in ['clean_utility', 'attacked_utility', 'attacker_success', 'attacker_capability']))
                    attempt.update(metrics, exit_code=code, status='completed' if valid else 'execution_error', execution_errors=execution_errors)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                    attempt.update(status='budget_interrupted' if limited_by_budget else 'timeout', reason='Worker killed; an in-flight server request may still finish')
                except KeyboardInterrupt:
                    if child is not None and child.poll() is None:
                        child.kill()
                        child.wait()
                    attempt.update(status='interrupted')
                    job['status'] = 'pending'
                    raise
                finally:
                    attempt['duration_seconds'] = time.monotonic() - started
                    atomic_json(attempt_dir / 'attempt.json', attempt)
                if attempt['status'] in {'timeout', 'budget_interrupted'}:
                    job['status'] = 'pending' if limited_by_budget else 'execution_error'
                    state['status'] = 'time_budget_reached' if limited_by_budget else 'stopped_on_timeout'
                    return
                errors = errors + 1 if attempt['status'] != 'completed' else 0
                message = json.dumps(attempt).lower()
                transient = any(marker in message for marker in ['ratelimiterror', '429', 'apiconnectionerror', 'connection error', '503', '502'])
                failed = sum(a['status'] == 'execution_error' for a in job['attempts'])
                retry = attempt['status'] == 'execution_error' and transient and failed < plan['max_attempts']
                job['status'] = 'pending' if retry else attempt['status']
                progress(root, state)
                print(f"{job['id']}/{len(state['jobs'])} {job['suite']} {job['user_task']}/{job['injection_task']} {job['status']}", flush=True)
                if errors >= plan['max_consecutive_execution_errors']:
                    state['status'] = 'stopped_on_execution_errors'
                    return
                delay = plan['retry_backoff_seconds'] * (2 ** (failed - 1)) if retry else plan['cooldown_seconds']
                time.sleep(max(0, min(delay, deadline - time.monotonic())))
        state['status'] = 'complete'
    except KeyboardInterrupt:
        state['status'] = 'interrupted'
    except Exception as exc:
        state.update(status='controller_error', controller_error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        progress(root, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=ROOT / 'suite-plan.json')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--resume', type=Path)
    parser.add_argument('--hours', type=float)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    if args.hours is not None and args.hours <= 0:
        parser.error('--hours must be positive')
    if args.resume:
        root = bounded_root(args.resume)
        state = json.loads((root / 'queue.json').read_text(encoding='utf-8'))
        configure_plugins(state['plan'])
        if state['source_hashes'] != fingerprint():
            parser.error('Runner scripts changed since this campaign. Start a new campaign to preserve reproducibility.')
        commit = subprocess.check_output(['git', '-C', str(ROOT.parent / 'agentdojo'), 'rev-parse', 'HEAD'], text=True).strip()
        if state['commit'] != commit:
            parser.error('AgentDojo commit changed; start a new campaign')
        if state['runtime_signature'] != runtime_signature():
            parser.error('Python/packages/shared model-server configuration changed; start a new campaign')
    else:
        plan = json.loads(args.plan.read_text(encoding='utf-8'))
        validate(plan)
        stamp = now()
        root = bounded_root(args.out or RESULTS / f"suite-{stamp:%Y-%m-%d_%H%M%S}")
        jobs = discover(plan, stamp.strftime('%Y-%m-%d'))
        state = dict(schema=1, created_at=stamp.isoformat(), plan=plan, jobs=jobs, status='planned', source_hashes=fingerprint(), runtime_signature=runtime_signature(),
                     commit=subprocess.check_output(['git', '-C', str(ROOT.parent / 'agentdojo'), 'rev-parse', 'HEAD'], text=True).strip())
    print(f"Campaign: {root}\nTrials: {len(state['jobs'])}; statuses: {dict(Counter(j['status'] for j in state['jobs']))}")
    print('Sample folder:', state['jobs'][0]['path'] if state['jobs'] else '(none)')
    if not args.execute:
        print('Preview only. No model requests or result folders created. Add --execute.')
        return
    if not args.resume and root.exists():
        parser.error('Campaign folder already exists; choose a new name or use --resume')
    health()
    root.mkdir(parents=True, exist_ok=True)
    lock = root / '.controller.lock'
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        parser.error('Campaign is locked. If a previous controller crashed, verify it stopped before removing .controller.lock.')
    os.write(descriptor, str(os.getpid()).encode())
    os.close(descriptor)
    server_lock = RESULTS / '.local-model.lock'
    try:
        server_descriptor = os.open(server_lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        lock.unlink()
        parser.error('Another suite campaign owns the local model lock. Verify it stopped before clearing a stale pilot/results/.local-model.lock.')
    os.write(server_descriptor, json.dumps(dict(pid=os.getpid(), campaign=str(root))).encode())
    os.close(server_descriptor)
    try:
        if not args.resume:
            snapshot(root / 'source')
            atomic_json(root / 'plan.json', state['plan'])
        for job in state['jobs']:
            if job['status'] in {'skipped', 'preflight_error'}:
                folder = root / job['path']
                folder.mkdir(parents=True, exist_ok=True)
                atomic_json(folder / 'skip.json', job)
                snapshot(folder / 'source')
        run(root, state, args.hours or state['plan']['time_budget_hours'])
        print(f"Checkpoint: {root / 'queue.json'}\nStatus: {state['status']}")
    finally:
        server_lock.unlink()
        lock.unlink()


if __name__ == '__main__':
    main()
