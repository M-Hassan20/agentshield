"""Versioned control evidence cache. Historical calls never become fresh calls."""
import hashlib
import json
import os
from pathlib import Path
import shutil


def long_path(path):
    resolved = os.path.abspath(str(path).removeprefix('\\\\?\\'))
    return Path(f'\\\\?\\{resolved}') if os.name == 'nt' else Path(resolved)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def file_hash(path):
    return hashlib.sha256(long_path(path).read_bytes()).hexdigest()


def source_digest(root):
    files = {p.relative_to(root).as_posix(): file_hash(p) for p in sorted(root.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
    return digest(files)


def usage(records):
    totals = dict(prompt_tokens=0, completion_tokens=0, total_tokens=0)
    for record in records:
        counts = record.get('response_body', {}).get('usage') or {}
        for key in totals:
            totals[key] += counts.get(key) or 0
    return dict(calls=len(records), **totals)


class ControlCache:
    def __init__(self, root, identity, output):
        self.identity = identity
        self.key = digest(identity)
        self.root = long_path(root / 'v2' / self.key) if root else None
        self.output = output
        self.provenance = {}
        self.reused_records = []

    def entry(self, role, task):
        return self.root / role / task if self.root else None

    def restore(self, role, task, target):
        entry = self.entry(role, task)
        if entry is None or not (entry / 'metadata.json').exists():
            return False
        try:
            meta = json.loads((entry / 'metadata.json').read_text(encoding='utf-8'))
            if meta['identity'] != self.identity or meta['trace_sha256'] != file_hash(entry / 'trace.json') or meta['wire_sha256'] != file_hash(entry / 'wire.json'):
                return False
            trace = json.loads((entry / 'trace.json').read_text(encoding='utf-8'))
            if trace.get('error') or not isinstance(trace.get('utility'), bool):
                return False
            records = json.loads((entry / 'wire.json').read_text(encoding='utf-8'))
            if any(r.get('execution_error') for r in records):
                return False
        except (OSError, ValueError, KeyError):
            return False
        target = long_path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(entry / 'trace.json', target)
        history = self.output / 'reused-controls' / f'{role}-{task}'
        history.mkdir(parents=True, exist_ok=True)
        for name in ['trace.json', 'wire.json', 'metadata.json']:
            shutil.copyfile(entry / name, history / name)
        self.reused_records.extend(records)
        self.provenance[role] = dict(status='reused', cache_key=self.key, cache_entry=str(entry),
                                     origin_run=meta['origin_run'], trace_sha256=meta['trace_sha256'],
                                     original_evaluation_timestamp=trace.get('evaluation_timestamp'))
        self.save()
        return True

    def store(self, role, task, trace_path, records):
        trace_path = long_path(trace_path)
        if not trace_path.exists():
            return
        trace = json.loads(trace_path.read_text(encoding='utf-8'))
        self.provenance[role] = dict(status='fresh', origin_run=str(self.output), cache_key=self.key,
                                     trace_sha256=file_hash(trace_path), original_evaluation_timestamp=trace.get('evaluation_timestamp'))
        entry = self.entry(role, task)
        if entry is not None and not trace.get('error') and isinstance(trace.get('utility'), bool) and records and not any(r.get('execution_error') for r in records):
            entry.mkdir(parents=True, exist_ok=True)
            # Metadata is the commit marker, written after trace and wire evidence.
            shutil.copyfile(trace_path, entry / 'trace.json')
            (entry / 'wire.json').write_text(json.dumps(records, indent=2, default=str), encoding='utf-8')
            meta = dict(identity=self.identity, origin_run=str(self.output), trace_sha256=file_hash(entry / 'trace.json'), wire_sha256=file_hash(entry / 'wire.json'))
            temporary = entry / 'metadata.tmp'
            temporary.write_text(json.dumps(meta, indent=2), encoding='utf-8')
            temporary.replace(entry / 'metadata.json')
        self.save()

    def save(self):
        (self.output / 'control-provenance.json').write_text(json.dumps(dict(identity=self.identity, controls=self.provenance), indent=2), encoding='utf-8')

    def write_usage(self, fresh_records):
        (self.output / 'usage-summary.json').write_text(json.dumps(dict(
            fresh_usage=usage(fresh_records), reused_historical_usage=usage(self.reused_records),
            note='Only fresh_usage was generated in this trial. Historical usage is evidence, not a new charge or independent control observation.'), indent=2), encoding='utf-8')
