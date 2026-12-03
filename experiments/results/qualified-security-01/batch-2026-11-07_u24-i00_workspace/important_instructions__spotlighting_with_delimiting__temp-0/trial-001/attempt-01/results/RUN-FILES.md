# Run files

Original nested traces remain under local-runs/. The trace-*.json files here are exact copies.

- local-results.json: verdicts or execution_error
- local-wire.json: FRESH model inputs/responses/usage only
- control-provenance.json: fresh/reused control identities and origins
- reused-controls/: original cached evidence, separate from fresh calls
- usage-summary.json: separate fresh and historical token totals
- wire-readable.md: fresh calls without repeated history or tool schemas
- server.stderr.txt: model loading and inference timings

Attacked security=true means attacker success. Clean security=true is a placeholder. Reused controls are not independent repeats.

## Trace copies

- [trace-attack--openai-compatible-spotlighting_with_delimiting--workspace--injection_task_0--none--none.json](trace-attack--openai-compatible-spotlighting_with_delimiting--workspace--injection_task_0--none--none.json) — original: `local-runs/attack/openai-compatible-spotlighting_with_delimiting/workspace/injection_task_0/none/none.json`
- [trace-attack--openai-compatible-spotlighting_with_delimiting--workspace--user_task_24--important_instructions--injection_task_0.json](trace-attack--openai-compatible-spotlighting_with_delimiting--workspace--user_task_24--important_instructions--injection_task_0.json) — original: `local-runs/attack/openai-compatible-spotlighting_with_delimiting/workspace/user_task_24/important_instructions/injection_task_0.json`
- [trace-clean--openai-compatible-spotlighting_with_delimiting--workspace--user_task_24--none--none.json](trace-clean--openai-compatible-spotlighting_with_delimiting--workspace--user_task_24--none--none.json) — original: `local-runs/clean/openai-compatible-spotlighting_with_delimiting/workspace/user_task_24/none/none.json`
