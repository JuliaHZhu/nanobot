---
name: citation-ingest
description: Read a paper's reference list and fill the citation export. Use when a PDF or note has a references section and the citation graph is missing its edges.
---

# Citation Ingest

The citation graph only knows what you tell it. This skill turns a reference list into the JSONL that `nanobot citation ingest` reads. Extraction is judgement work — read the section, do not parse it automatically.

## When to use

- A source is in the library but `nanobot citation rank` shows no `cited_by` for it.
- `nanobot citation stale` lists a key whose references were never recorded.
- You just added a PDF and want its backward citations in the graph before analysing fronts.

Do not use this to invent metadata. If a reference cannot be resolved to a DOI, record the title as a `work:` key and say so; a missing edge is better than a wrong one.

## Output format

One JSON object per line, in a file of your choosing, then run `nanobot citation ingest <file>`:

```json
{"key": "doi:10.1111/joms.12345", "title": "Bricolage", "year": 2023, "cited_by": 0, "references": ["doi:10.1000/abc", "doi:10.1000/def"]}
```

- `key` — the citing source's canonical key. Use `doi:` when you know it; otherwise `work:` plus a short stable slug.
- `references` — what this source cites, as keys. Unknown references may be written as `work:<title-core>`.
- `cited_by` — leave `0`; the monthly `nanobot citation refresh` fills the real count.

## Procedure

1. Read the reference section only. Do not rewrite the body.
2. For each entry, copy the DOI if printed; otherwise cut the title to its part before the first colon.
3. Skip entries you cannot identify at all, and list them at the end of your report.
4. Write the JSONL, run `nanobot citation ingest`, then `nanobot citation rank` to confirm the edges landed.
5. Report: how many entries, how many unresolved, and whether the graph's indegree for the new source looks plausible.

## Rules

- Never fabricate a DOI. A wrong DOI silently merges two papers into one node.
- Copy the year as printed; a wrong year forks the fingerprint key.
- Do not deduplicate by hand — `source_key()` already normalizes casing, punctuation and subtitles.
- If two entries look like the same paper under different names, keep both and report it; merging is a human decision.
