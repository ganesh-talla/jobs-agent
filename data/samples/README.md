# Sample data (Phase 0)

## Base resumes

| File | Total experience | Split (years per block, oldest to newest) |
| --- | --- | --- |
| `base_resume_5y.md` | 5 years | 2 + 1 + 2 |
| `base_resume_8y.md` | 8 years | 2 + 2 + 1 + 3 |
| `base_resume_10y.md` | 10 years | 2 + 2 + 2 + 1 + 3 |

## Active resume for API scoring and tailoring

Point the backend at one file (paths relative to repo root or absolute):

```bash
export BASE_RESUME_PATH="data/samples/base_resume_8y.md"
```

Default in application settings: `data/samples/base_resume_8y.md` if unset.

## ATS-friendly markdown conventions

These samples are authored for **single-column** export to PDF or DOCX later:

- One `#` line: full name only.
- Contact: plain lines (email, phone, LinkedIn URL, GitHub). No markdown tables for contact or job metadata.
- Sections in order: `## Summary`, `## Skills`, `## Experience`, `## Projects`, `## Education`, `## Honors and Awards`.
- Each role: `### Job Title — Company` then one line `Location | Start – End` (month and year).
- Bullets: ASCII hyphen only (`- `). One idea per bullet. Quantify where possible.
- No emoji or decorative Unicode in the canonical samples.

## Job description fixtures

Synthetic JDs for repeatable tests live in [`jds/`](jds/README.md).
