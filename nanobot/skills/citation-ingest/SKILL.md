---
name: citation-ingest
description: Extract a PDF's reference list into citation JSONL. Use when citation rank shows no edges or a new PDF needs its refs.
---

# Citation ingest — from a PDF's reference list to graph edges

The citation graph only knows what you feed it. `nanobot citation rank/fronts/structure`
are arithmetic over stored edges, so an un-ingested PDF leaves them empty. This skill
walks one PDF from text to edges. Extraction is judgement work: read the reference
section, do not let a regex guess.

## When to use

- A PDF is in the library but `nanobot citation rank` shows it with `cited_by 0` and no out-edges.
- A freshly ingested source still has no out-edges: `citation rank` shows it with `hub 0`.
- You are about to run `citation fronts` / `citation structure` and the graph is empty.

Not for: fetching metadata from the network (`citation refresh` does that), or resolving
a citation you have not seen printed.

## Output contract

One JSON object per line, written to a scratch file, then ingested:

```json
{"key": "doi:10.1111/joms.12345", "title": "Bricolage and the firm", "year": 2023, "cited_by": 0, "references": ["doi:10.1000/abc", "work:3f9c2a7b1d40"]}
```

- `key` — the citing paper's key. `doi:<bare lowercase DOI>` when printed; otherwise the
  fingerprint key from `source_key()` (see step 3). Never type a `work:` key by hand.
- `title`, `year` — as printed. `year` is part of the fingerprint, so a wrong year forks the key.
- `cited_by` — always `0`; `citation refresh` fills real counts.
- `references` — one key per cited work, same key rules. `ingest` does **not** normalize
  keys, so canonicalize before writing the line.

## Procedure

1. **PDF to text.** `pypdf` is already a dependency; do not install anything. Run the
   snippet with the interpreter that runs nanobot (`python3` on POSIX).

   ```bash
   python3 - paper.pdf paper.txt <<'PY'
   import sys
   from pypdf import PdfReader
   reader = PdfReader(sys.argv[1])
   out = []
   for i, page in enumerate(reader.pages, 1):
       try:
           text = page.extract_text(extraction_mode="layout")  # keeps column order
       except TypeError:
           text = page.extract_text()
       out.append(f"\n=== PAGE {i} ===\n{text}")
   open(sys.argv[2], "w", encoding="utf-8").write("".join(out))
   PY
   ```

2. **Locate the reference section.** Search the tail pages for a heading:
   `References`, `REFERENCES`, `Bibliography`, `Literature cited`, `参考文献`, `文献`.
   Start after the heading and stop at the next section heading or the end. Expect:
   running heads and page numbers interleaved, entries split across a page break,
   two-column reading order, hyphenated words wrapped mid-line.

3. **Extract entry by entry.** For each printed entry:
   - DOI first: match `10\.\d{4,9}/\S+`, strip a trailing `.` or `,`, lowercase it, add `doi:`.
   - No DOI: take the title core (text before the first `:`/`—`/` - `), the printed year,
     and the first author's surname, then compute the key — never hand-write it:

     ```bash
     python3 - "Title core here" 2023 "Smith" <<'PY'
     import sys
     from nanobot.evidence.source_key import source_key
     print(source_key(title=sys.argv[1], year=sys.argv[2], first_author=sys.argv[3]).value)
     PY
     ```

   - If the first author is not printed, the key can still be computed, but say so in the
     report: the same work seen later with an author will hash differently.
   - Layout templates, when the paper's style is recognizable:
     - IEEE: `[12] A. Author, B. Author, "Title," Journal Abbrev., vol. 3, no. 2, pp. 1–9, 2020.`
     - Elsevier/APA-like: `Author, A., Author, B. (2020). Title. Journal, 3(2), 1–9.`
     - Chinese journal: `作者. 题名. 刊名, 年, 卷(期): 页码.` (DOI often absent — expect `work:` keys.)

4. **Write and ingest.** Keep the JSONL in a scratch path, then:

   ```bash
   nanobot citation ingest refs.jsonl          # add --workspace <ws> if not the default
   ```

5. **Confirm the edges landed.** `nanobot citation rank --limit 50` must show the citing
   key with `hub > 0`, and each cited key with `cited by` at least 1. If the graph looks
   unchanged, the ingest went to a different workspace (`--workspace`).

6. **Report**: total entries read, lines written, entries resolved to a key, entries you
   could not identify (list their printed titles), plus any entry whose author/year was
   missing.

## Rules

- Never fabricate or "correct" a DOI. A wrong DOI silently merges two papers into one node.
- Never fill in an author or year from memory; copy what is printed, or leave it out and say so.
- Do not deduplicate by hand — `source_key()` normalizes case, width, accents, punctuation
  and subtitles; two spellings of one title collapse on their own.
- Do not treat abstracts, keywords, in-text citations or the body as reference entries.
- Do not drop unparsable entries. They go in the report so a human can fix them; a missing
  edge is better than a wrong one, but a silent one is worst.

## Self-check

- [ ] Hand-count of entries equals JSONL line count (spot-check one page boundary).
- [ ] Every `key` and every `references[]` entry starts with `doi:` or `work:`; no blanks.
- [ ] `ingest` printed `Ingested N source(s)` with N equal to the line count, and no `Skipped` line.
- [ ] `citation rank --limit 50` shows the new source with `hub > 0`, and each cited key with `cited by >= 1`.
- [ ] Three random entries re-read against the PDF page match title/year/DOI exactly.
- [ ] Unresolved list is in the report, or explicitly reported as empty.
