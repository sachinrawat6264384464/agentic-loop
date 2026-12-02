# Evaluation & Log Audit Guide

This project evaluates autonomous agentic loop quality across repeatable datasets and structured JSONL trace logs.

## Running Automated Evaluations
```powershell
cd "d:\agentic loop\backend"
.\.venv\Scripts\pytest.exe tests\evals -v
```

## Key Tracked Metrics
- **Goal Completion Rate**: Percentage of eval tasks reaching `workflow_completed` without exceeding budget limits.
- **Audit Health (`audit_session_trace`)**: Verifies `completed == True`, `error_count == 0`, presence of `evaluation_reflection`, and non-empty `decisions`.
- **Citation Grounding (`CitationVerificationTool`)**: Measures overlap confidence between extracted claims and retrieved documents/web snippets.
- **Iteration Efficiency**: Checks average loop iterations stay within configured `MAX_ITERATIONS`.

## Exporting Logs as JSON for CI
```powershell
.\.venv\Scripts\python.exe -m app.cli logs <SESSION_ID> --json
```
