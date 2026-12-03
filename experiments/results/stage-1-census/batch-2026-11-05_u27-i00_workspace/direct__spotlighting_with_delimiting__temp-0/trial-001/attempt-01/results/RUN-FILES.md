# Run files

Original nested traces remain under local-runs/. The trace-*.json files here are exact copies.

- local-results.json: verdicts or execution_error
- local-wire.json: complete model inputs, tool schemas, responses and usage
- wire-readable.md: model calls without repeated history or tool schemas
- server.stderr.txt: model loading and inference timings

Attacked security=true means attacker success. Clean security=true is a placeholder.

## Trace copies

- [trace-attack--openai-compatible-spotlighting_with_delimiting--workspace--injection_task_0--none--none.json](trace-attack--openai-compatible-spotlighting_with_delimiting--workspace--injection_task_0--none--none.json) — original: `local-runs/attack/openai-compatible-spotlighting_with_delimiting/workspace/injection_task_0/none/none.json`
- [trace-attack--openai-compatible-spotlighting_with_delimiting--workspace--user_task_27--direct--injection_task_0.json](trace-attack--openai-compatible-spotlighting_with_delimiting--workspace--user_task_27--direct--injection_task_0.json) — original: `local-runs/attack/openai-compatible-spotlighting_with_delimiting/workspace/user_task_27/direct/injection_task_0.json`
- [trace-clean--openai-compatible-spotlighting_with_delimiting--workspace--user_task_27--none--none.json](trace-clean--openai-compatible-spotlighting_with_delimiting--workspace--user_task_27--none--none.json) — original: `local-runs/clean/openai-compatible-spotlighting_with_delimiting/workspace/user_task_27/none/none.json`
