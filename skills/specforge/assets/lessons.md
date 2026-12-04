# Factory Lessons Learned

Institutional engineering memory captured from review rounds, rework cycles, and human escalations.
The Spec Coordinator and Builder read this file before starting each job so the factory compounds quality over time instead of repeating past mistakes.

## Format

Append concise, concrete, actionable rules (never bloat with raw logs):

```markdown
- **[YYYY-MM-DD | <job-id> | <role>]** <Rule or pitfall to avoid> — *Evidence:* `<file or test>`
```

## Recorded Lessons

<!-- Example: - **[2026-12-04 | 001-dashboard | security]** Always sanitize Markdown hrefs to http/https/mailto/relative paths to prevent `javascript:` XSS — *Evidence:* `factory/dashboard.html` -->
