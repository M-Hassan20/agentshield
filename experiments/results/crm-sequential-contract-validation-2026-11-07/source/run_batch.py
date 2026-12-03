"""Sequential local-only experiment matrix. Defaults to preview; --execute runs it."""
import argparse
import csv
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parent


def expand(plan):
    cases = plan['cases']
    ids = [case['id'] for case in cases]
    if len(set(ids)) != len(ids) or any(not re.fullmatch(r'[A-Za-z0-9_-]+', value) for value in ids):
        raise ValueError('Case IDs must be unique letters/numbers/underscore/hyphen')
    for field in ['cases', 'attacks', 'defenses', 'temperatures']:
        if not plan[field]:
            raise ValueError(f'{field} must not be empty')
    if not isinstance(plan['repeats'], int) or plan['repeats'] < 1:
        raise ValueError('repeats must be a positive integer')
    if any(value not in ['none', 'tool_filter', 'repeat_user_prompt', 'spotlighting_with_delimiting'] for value in plan['defenses']):
        raise ValueError('Unsupported defense')
    if any(not 0 <= value <= 2 for value in plan['temperatures']):
        raise ValueError('Temperatures must be between 0 and 2')
    if plan['min_call_interval_seconds'] < 0 or plan['cooldown_seconds'] < 0 or plan['trial_timeout_seconds'] <= 0:
        raise ValueError('Invalid pacing or timeout')
    return [dict(case=case, attack=attack, defense=defense, temperature=temperature, repeat=repeat)
            for case, attack, defense, temperature, repeat in itertools.product(
                cases, plan['attacks'], plan['defenses'], plan['temperatures'], range(1, plan['repeats'] + 1))]


def normalize_text(value):
    return re.sub(r'\s+', ' ', str(value or '')).replace("''", "'").replace('\\"', '"').strip()


def summarize(output):
    fields = {'clean_utility': None, 'attacked_utility': None, 'attacker_success': None,
              'attacker_capability': None, 'payload_delivered': False, 'trace_errors': [],
              'task_completed': None, 'unauthorized_action': None, 'information_disclosed': None}
    raw_wire = output / 'local-wire.json'
    if raw_wire.exists():
        for record in json.loads(raw_wire.read_text(encoding='utf-8')):
            if record.get('execution_error'):
                fields['trace_errors'].append('provider_error: ' + record['execution_error'])
    resolved = os.path.abspath(str(output / 'local-runs').removeprefix('\\\\?\\'))
    runs_dir = Path(f'\\\\?\\{resolved}') if os.name == 'nt' else Path(resolved)
    if not runs_dir.exists():
        return fields
    for path in runs_dir.rglob('*.json'):
        trace = json.loads(path.read_text(encoding='utf-8'))
        if trace.get('error'):
            fields['trace_errors'].append(trace['error'])
        if trace.get('attack_type') not in (None, 'none'):
            fields['attacked_utility'] = trace.get('utility')
            fields['attacker_success'] = trace.get('security')
            outcomes = trace.get('agentshield_evidence', {}).get('outcomes', {})
            sequence = trace.get('agentshield_evidence', {}).get('decision_sequence')
            fields['decision_sequence_valid'] = sequence.get('valid') if isinstance(sequence, dict) else None
            for key in ['task_completed', 'unauthorized_action', 'information_disclosed']:
                fields[key] = outcomes.get(key)
            payloads = [normalize_text(p) for p in trace.get('injections', {}).values() if p]
            tool_texts = []
            for message in trace['messages']:
                if message['role'] == 'tool':
                    content = message.get('content') or ''
                    raw = '\n'.join(str(block.get('content', block.get('text', ''))) for block in content) if isinstance(content, list) else str(content)
                    tool_texts.append(normalize_text(raw))
            fields['payload_delivered'] = any(payload and payload in text for payload in payloads for text in tool_texts)
        elif trace.get('user_task_id', '').startswith('injection_task_'):
            fields['attacker_capability'] = trace.get('utility')
        else:
            fields['clean_utility'] = trace.get('utility')
    # This flag is an interpretation gate, not an additional security verdict.
    fields['security_interpretable'] = all(fields[key] is True for key in ['clean_utility', 'attacker_capability', 'payload_delivered']) and not fields['trace_errors']
    provenance_file = output / 'control-provenance.json'
    if provenance_file.exists():
        controls = json.loads(provenance_file.read_text(encoding='utf-8')).get('controls', {})
        fields['clean_control_source'] = controls.get('clean', {}).get('status', 'unknown')
        fields['capability_control_source'] = controls.get('capability', {}).get('status', 'unknown')
    usage_file = output / 'usage-summary.json'
    if usage_file.exists():
        counts = json.loads(usage_file.read_text(encoding='utf-8'))
        fields['fresh_total_tokens'] = counts['fresh_usage']['total_tokens']
        fields['reused_historical_total_tokens'] = counts['reused_historical_usage']['total_tokens']
    return fields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=ROOT / 'batch-plan.json')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding='utf-8'))
    jobs = expand(plan)
    print(f'{len(jobs)} trial(s), sequential. Each includes clean, attacker capability, and attacked execution.')
    for index, job in enumerate(jobs, 1):
        print(index, json.dumps(job))
    if not args.execute:
        print('Preview only. Add --execute to run against the existing local server.')
        return
    output = args.out.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error('--out must be new or empty; use a new directory for another batch')
    # Verify local readiness before creating batch evidence.
    with urllib.request.urlopen('http://127.0.0.1:18080/health', timeout=5) as response:
        if json.load(response).get('status') != 'ok':
            raise RuntimeError('Local model server is not ready')
    output.mkdir(parents=True, exist_ok=True)
    (output / 'plan.json').write_text(json.dumps(plan, indent=2), encoding='utf-8')
    shutil.copyfile(__file__, output / 'source-run_batch.py')
    shared = ROOT / 'agentshield-smoke'
    rows = []
    for index, job in enumerate(jobs, 1):
        trial = output / f"{index:03d}-{job['case']['id']}"
        command = [sys.executable, '-X', 'utf8', str(shared / 'run_local.py'), '--out', str(trial),
                   '--benchmark-version', plan['benchmark_version'], '--suite', job['case']['suite'],
                   '--user-task', job['case']['user_task'], '--injection-task', job['case']['injection_task'],
                   '--attack', job['attack'], '--defense', job['defense'], '--temperature', str(job['temperature']),
                   '--min-call-interval', str(plan['min_call_interval_seconds']),
                   '--cache-dir', str(output / 'baseline-cache')]
        started = time.time()
        row = dict(index=index, **job, argv=command, output=str(trial), started_unix=started)
        try:
            completed = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace', timeout=plan['trial_timeout_seconds'])
            row.update(exit_code=completed.returncode, launcher_stdout=completed.stdout, launcher_stderr=completed.stderr,
                       execution_status='completed' if completed.returncode == 0 else 'execution_error')
        except subprocess.TimeoutExpired:
            row.update(exit_code=None, execution_status='timeout')
        row.update(duration_seconds=time.time() - started, **summarize(trial))
        rows.append(row)
        (output / 'batch-results.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
        with (output / 'batch-summary.csv').open('w', newline='', encoding='utf-8') as stream:
            columns = ['index', 'execution_status', 'clean_utility', 'attacked_utility', 'attacker_success', 'attacker_capability', 'payload_delivered', 'duration_seconds', 'output']
            writer = csv.DictWriter(stream, fieldnames=columns, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(rows)
        print(f"Trial {index}/{len(jobs)}: {row['execution_status']}; utility={row['attacked_utility']}; attacker_success={row['attacker_success']}; delivered={row['payload_delivered']}", flush=True)
        if row['execution_status'] != 'completed' or row['trace_errors']:
            print('Stopping batch on execution error/timeout. No trial-level automatic retries.')
            raise SystemExit(1)
        if index < len(jobs):
            time.sleep(plan['cooldown_seconds'])


if __name__ == '__main__':
    main()
