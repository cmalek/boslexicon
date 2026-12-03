---
name: acquire-old-english-corpus
description: Use when discovering, assessing, downloading, importing, or bulk-processing publicly available Old English texts, editions, transcriptions, glosses, inscriptions, runic material, manuscript witnesses, or Cameron-catalogue coverage for the canonical corpus vault.
---

# Acquire Old English Corpus Material

## Overview

Acquire one source collection at a time. Use scholarly judgment to decide what
the source represents; use deterministic tools for downloading, hashing,
deduplication, note creation, and validation. Promote only evidence whose
identity, provenance, and extraction are unambiguous.

The canonical policy is ADR 0022. The Obsidian vault—not an intermediate JSON
file—is the corpus source of truth.

## Before acquisition

1. Resolve the configured vault root; never assume a fixed filesystem path.
2. Read ADR 0022 and the current vault schemas or templates.
3. Define the source collection and candidate Cameron entries, works, or
   witnesses. Do not mix unrelated collections in one run.
4. Inspect the available `wyrdcraeft` corpus commands or services. Use them for
   canonical writes and validation. If they do not exist, preserve research
   findings as a proposed batch without inventing a competing corpus format.

## Evidence routing

| Evidence | Route | Coverage effect |
|---|---|---|
| High-confidence human or scholarly transcription | Promote automatically | Appropriate text and witness/edition coverage |
| Ambiguous identity, provenance, or extraction | Quarantine with a curation decision | None until reviewed |
| Public third-party OCR | Retain as `suspect_unverified_ocr` | Suspect-OCR coverage only |
| Image-only or scan-only source | Record an actionable lead | No transcription coverage |
| Account-gated, request-only, or unavailable source | Record an actionable lead | No local-text coverage |

Public access permits private acquisition; it does not establish redistribution
rights. Record unknown or restrictive rights honestly. Never discard public
third-party OCR merely because reuse rights are unknown: retain it privately as
suspect evidence and exclude it from rights-cleared exports.

## Automatic-promotion gate

Promote without review only when every applicable condition is established:

- access is public without authentication, approval, paywall bypass, or
  protection bypass;
- the acquired object contains text rather than only page images;
- the text is not newly generated OCR or HTR and is not unverified third-party
  OCR;
- creator/editor, citation, source URL, retrieval date, rights state, original
  format, and checksum are recorded;
- work identity and `witness_specific`, `edition_level`, or `composite` status
  are supported by evidence;
- witness-specific claims include the institution, shelfmark/object identifier,
  and supplied folio, page, line, or face locators;
- the extraction boundary is explicit and excludes modern translations,
  introductions, indexes, and unrelated commentary;
- source characters, layout markers needed for interpretation, apparatus,
  variant readings, uncertainty, and editorial intervention are preserved;
- no normalization, tokenization, lemmatization, or analysis representation is
  introduced; and
- canonical validation passes with no unresolved identity or provenance
  conflict.

Failure of any applicable gate prevents automatic promotion. Witness ambiguity
does not by itself disqualify a clearly identified edition-level transcription;
classify it honestly instead of pretending it is witness-specific.

## Acquisition workflow

1. **Assess access.** Record the access state and evidence. Do not bypass
   controls.
2. **Retain evidence first.** Download the original bytes once, compute SHA-256,
   deduplicate by content, and create a distinct source-artifact record.
3. **Record the retrieval.** Create an acquisition-event record for the URL,
   retrieval date, access method, rights/license statement, and observed
   checksum. Multiple URLs or retrievals may point to one byte-identical
   artifact.
4. **Classify the text.** Distinguish witness transcription, edition text,
   repository/community transcription, suspect OCR, or non-text lead.
5. **Map conservatively.** Preserve every plausible Cameron/work/witness
   candidate with evidence. A title match never resolves identity. Never merge
   distinct witnesses or transcriptions to simplify the batch.
6. **Extract faithfully.** Preserve the original artifact and create a readable
   payload bounded by `<!-- corpus-text:start -->` and
   `<!-- corpus-text:end -->`, with `payload_sha256`. If faithful representation
   is impossible, quarantine instead of silently flattening it.
7. **Route the result.** Promote, quarantine, retain as suspect OCR, or create a
   lead according to the table and gate.
8. **Validate.** Run canonical schema, relationship, checksum, payload, and
   duplicate-ID validation. A failed validation revokes promotion.
9. **Report.** State counts for source artifacts, acquisition events,
   transcriptions, leads, quarantined items, curation decisions, and coverage
   changes. List every unresolved question with its evidence.

## Boundaries

- Do not perform OCR or HTR. Do not send images to a model for transcription.
- Do not bulk-download image-only material unless the user separately expands
  the acquisition scope.
- Do not refresh stable sources as part of this workflow.
- Do not silently overwrite human-curated Properties or resolve ambiguity by
  guesswork.
- Do not count suspect OCR, quarantined text, translations, or leads as verified
  human transcription.
- Do not claim witness completeness from edition-level coverage.

## Common mistakes

- **Treating public as redistributable:** retain privately and record rights;
  export only rights-cleared material.
- **Rejecting useful suspect OCR:** retain public OCR as suspect evidence, never
  as verified text.
- **Using a title as identity:** retain candidate mappings and request curation.
- **Flattening apparatus:** preserve it or quarantine the extraction.
- **Writing ad hoc metadata:** use canonical vault entities and validators.
