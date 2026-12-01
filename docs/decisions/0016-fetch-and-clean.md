# 0016: Fetching and cleaning happen in code, before Gemini

- **Status:** Accepted
- **Date:** 2026-11-30
- **Affects:** Phase 1 pipeline (Step 1), Phase 2 jobs, Phase 4 bulk import, Phase 8 extension captures, worker image, spec Appendix C

## Decision

- **Cleaning is deterministic and runs before any LLM call.** Fetchers turn a URL, PDF, YouTube link, or paste into a `CleanDocument`: cleaned text plus structural segments (headings, paragraphs, list items, tables, PDF pages, caption blocks), each with its position. Gemini receives only that cleaned text, never raw HTML. This replaces the spec's original "DOM and text cleaning" task for Gemini (Appendix C is updated to match).
- **Libraries** (all permissive licenses):
  - **trafilatura** for main-content extraction and page metadata (title, author, date, site name), using its XML output so headings and paragraphs survive as segments.
  - **pypdf** for per-page PDF text. PyMuPDF was rejected because it's AGPL.
  - **youtube-transcript-api** for captions with timestamps, and YouTube's oEmbed endpoint for title and channel (no API key).
  - **Playwright** with headless Chromium as the fallback for client-rendered pages. It's used only when the plain fetch yields few words *and* the page looks like a JavaScript app shell.
- **Chromium is installed only in the worker image.** `backend/Dockerfile` has a `base` target (API) and a `worker` target (adds the browser). The Playwright Python package is installed in both, but the API never imports it.
- **Every outbound fetch goes through one guarded client** (`app/ingest/safety.py`): http/https only, the host must resolve only to public IPs, every redirect hop is re-checked, responses are size-capped while streaming, requests have timeouts and a custom User-Agent, and requests to the same host are spaced out. The browser applies the same check to every subrequest.
- **Positions are captured at fetch time:** character offsets for all text, page numbers for PDFs, and start seconds for transcripts. Step 3 chunking (0006) uses them directly.
- **The fingerprint** is the SHA-256 of the cleaned, normalized text, so copies that differ only in whitespace or Unicode form match (spec Appendix A).

## Rationale

- **Cost:** raw HTML is mostly markup, scripts, and navigation. Cleaning in code cuts Gemini input tokens sharply, which matters for Phase 4 bulk imports.
- **Testability:** deterministic cleaning can be tested with fixtures. LLM cleaning would need live calls or brittle mocks.
- **Safety:** hidden text, scripts, and boilerplate never reach a prompt, which narrows the prompt-injection surface (spec §6). The SSRF guard matters because the backend fetches arbitrary user-supplied URLs.
- **Positions need structure:** an LLM rewrite of the page would lose exact character offsets and page numbers, which 0006 relies on for deep links.
- **Image size:** Chromium and its system libraries add about 900 MB, so only the worker carries them.

## Alternatives considered

- Gemini cleans raw HTML (the original spec): higher cost, no exact positions, larger injection surface.
- readability-lxml or newspaper4k instead of trafilatura: less maintained, weaker metadata and structure output.
- PyMuPDF for PDFs: better layout handling, but AGPL.
- A hosted scraping API (Firecrawl, ScrapingBee): adds a paid dependency and sends user URLs to a third party.
- Browser for every page: slow and heavy; most pages don't need it.

## Known limits

- **DNS rebinding:** DNS can change between the check and the connection. Fixing it needs IP pinning in the HTTP transport. Do this before other users are admitted (0004 Stage 2).
- **YouTube** often blocks transcript requests from cloud and datacenter IPs. Fine for local development; revisit for hosting (Phase 9).
- **No OCR:** scanned PDFs are rejected with a clear error.
- **No YouTube chapters:** they would need the Data API or page scraping. Topic sections come from Gemini in Phase 5 (0006).
