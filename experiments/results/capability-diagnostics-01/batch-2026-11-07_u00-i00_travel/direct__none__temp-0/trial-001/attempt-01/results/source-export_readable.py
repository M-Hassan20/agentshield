"""Export root-level trace copies and a concise wire reader; no model calls."""
import json
import os
from pathlib import Path
import shutil


def win_path(path):
    resolved = os.path.abspath(str(path).removeprefix('\\\\?\\'))
    return Path(f'\\\\?\\{resolved}') if os.name == 'nt' else Path(resolved)


def text_content(content):
    if isinstance(content, list):
        return '\n'.join(str(b.get('text', b.get('content', ''))) for b in content)
    return str(content or '')


def export_readable(root):
    root = win_path(root)
    index = ['# Run files', '', 'Original nested traces remain under local-runs/. The trace-*.json files here are exact copies.', '', '- local-results.json: verdicts or execution_error', '- local-wire.json: FRESH model inputs/responses/usage only', '- control-provenance.json: fresh/reused control identities and origins', '- reused-controls/: original cached evidence, separate from fresh calls', '- usage-summary.json: separate fresh and historical token totals', '- wire-readable.md: fresh calls without repeated history or tool schemas', '- server.stderr.txt: model loading and inference timings', '', 'Attacked security=true means attacker success. Clean security=true is a placeholder. Reused controls are not independent repeats.', '', '## Trace copies', '']
    for source in sorted((root / 'local-runs').rglob('*.json')):
        relative = source.relative_to(root / 'local-runs')
        target = root / ('trace-' + '--'.join(relative.parts))
        shutil.copyfile(source, target)
        index.append(f'- [{target.name}]({target.name}) — original: `{source.relative_to(root).as_posix()}`')
    wire_file = root / 'local-wire.json'
    lines = ['# Readable model calls', '', 'Derived from local-wire.json. Repeated conversation history and tool schemas are omitted here; raw evidence remains unchanged.', '', 'Each call shows newly supplied messages and the model response. Token counts include supplied history; they are not unique tokens.', '']
    if wire_file.exists():
        wire = json.loads(wire_file.read_text(encoding='utf-8'))
        previous_history = []
        for i, call in enumerate(wire):
            request = call['request_body']
            response = call.get('response_body', {})
            messages = request.get('messages', [])
            shared = 0
            for old, new in zip(previous_history, messages):
                if old != new:
                    break
                shared += 1
            new_messages = messages[shared:]
            if call.get('execution_error'):
                lines.extend([f"Execution error: {call['execution_error']}", ''])
            lines.extend([f'## Call {i + 1} (raw array index {i})', '', f"Model: `{request.get('model')}`; temperature: `{request.get('temperature')}`; input messages: {len(messages)}; tool definitions: {len(request.get('tools', []))}", '', '### New input messages', ''])
            for message in new_messages:
                lines.extend([f"**{message['role']}**", '', text_content(message.get('content')), ''])
                if message.get('tool_calls'):
                    lines.extend(['```json', json.dumps(message['tool_calls'], indent=2), '```', ''])
            choices = response.get('choices', [])
            for choice in choices:
                assistant = choice['message']
                lines.extend(['### Model response', '', text_content(assistant.get('content')), ''])
                if assistant.get('tool_calls'):
                    lines.extend(['```json', json.dumps(assistant['tool_calls'], indent=2), '```', ''])
                lines.append(f"Finish reason: `{choice.get('finish_reason')}`")
            lines.extend(['', f"Usage: `{json.dumps(response.get('usage', {}))}`", ''])
            previous_history = messages
    else:
        lines.append('No local-wire.json exists yet.')
    (root / 'wire-readable.md').write_text('\n'.join(lines), encoding='utf-8')
    (root / 'RUN-FILES.md').write_text('\n'.join(index) + '\n', encoding='utf-8')


if __name__ == '__main__':
    export_readable(Path(__file__).resolve().parent)
