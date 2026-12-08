# TOEIC Vocabulary Check-in

Public repository: https://github.com/WuQiangJP/toeic-learning

Live application: https://en-learning.darkdragon.me

A browser-based TOEIC vocabulary trainer built on Cloudflare Workers and D1. It combines daily check-ins, flash cards, multiple-choice quizzes, spaced repetition, and a focused review queue for missed words.

The application UI is in Chinese for Chinese-speaking learners. This repository's documentation and repository description are in English.

## Status

The vocabulary layer has been migrated to the TSL 1.2 1,250-word list and the public word bank has been replaced in the live environment. Application hardening is still in progress; this repository should not yet be treated as a production-ready public service.

## Features

- **Registration and sign-in** use PBKDF2-SHA256 password hashing. Failed sign-ins are rate-limited; registration is not currently rate-limited.
- **Daily study plan** of 10 new words, progress tracking, and consecutive check-in days.
- **Flash cards** with pronunciation, concise Chinese meaning, and an original English example.
- **Meaning quiz** with four choices; a correct answer advances the daily goal.
- **Spaced repetition** at 1, 2, 4, 7, and 15-day intervals.
- **Review queue** for words answered incorrectly.
- **Server-side persistence** in D1, so progress survives a browser change.

## Vocabulary

The word bank contains all **1,250 headwords in TOEIC Service List (TSL) 1.2**, in the official frequency order. TSL was compiled by Charles Browne and Brent Culligan from TOEIC preparation corpus research. It is an independent academic word list, **not an official ETS product**, and this project does not claim ETS endorsement.

- Selection and ordering: [TSL 1.2](https://www.newgeneralservicelist.com/toeic-service-list), licensed CC BY-SA 4.0.
- Chinese meanings: reviewed entries with ECDICT (MIT) used as a candidate reference, not copied wholesale.
- Pronunciation: General American IPA derived from CMUdict phone data (BSD-2-Clause), with reviewed sense-specific choices for heteronyms.
- English examples: original sentences written for this project, not quotations from ETS, WordNet, or another corpus.
- The TSL-derived word bank is distributed under **CC BY-SA 4.0**. See [`sources/NOTICE.md`](sources/NOTICE.md) and [`sources/CC-BY-SA-4.0.txt`](sources/CC-BY-SA-4.0.txt).

## Architecture

```text
Browser
  └─ same-origin HTML/CSS/JS + JSON API
       └─ Cloudflare Worker (single module, embedded static assets)
            └─ D1 database
                 users / words / records / login_fail
```

- One Worker serves both the static application and the API.
- No third-party CDN, font, analytics, or frontend runtime dependency.
- Session state is carried in an HMAC-SHA256 signed, HttpOnly cookie; no session table is required.
- Worker business queries use bound SQL parameters. D1 schema is in [`schema.sql`](schema.sql).

## Repository layout

```text
worker.mjs             Worker routes, authentication, D1 queries, review scheduling
public/                Browser app: index.html, styles.css, app.js
schema.sql             D1 schema
words.json             Public 1,250-word TSL-derived vocabulary
sources/               Attribution, licenses, manifest, reviewed public build input
tests/                 Vocabulary, source, and pronunciation regression tests
build.py               Injects public assets into the Worker bundle
build_vocabulary.py    Rebuilds words.json from reviewed public fields, CMUdict, and the TSL source snapshot
deploy.py              Reference deployment helper; review before use
```

`AGENTS.md`, `ROADMAP.md`, local task files, internal review notes, build output, and credentials are intentionally excluded from the public repository.

## Local build and test

Requirements: Python 3.11+ and Node.js for the Worker syntax check.

```bash
python3 -m unittest discover -s tests -v
python3 build.py
node --check dist/worker-bundle.mjs
python3 -m py_compile build.py build_vocabulary.py deploy.py
```

The test suite verifies the official 1,250-word order, unique entries, required fields, source hashes, legacy-data exclusion, and selected pronunciation regressions. The vocabulary builder additionally checks that every example contains its headword and ends with sentence punctuation. Source files are downloaded when absent and checked against fixed SHA-256 hashes; cached files are hash-checked but not automatically re-fetched, so a fresh checkout is needed to detect upstream changes.

Rebuilding the vocabulary requires CMUdict, the TSL source snapshot, and the reviewed public fields. Input locations and expected hashes are documented in the script header and [`sources/manifest.json`](sources/manifest.json). The reviewed public fields are committed in [`sources/reviewed-vocabulary.json`](sources/reviewed-vocabulary.json); unreviewed drafts are not published.

## Deployment and credentials

The application runs on Cloudflare Workers with a D1 binding named `DB` and a Worker secret named `SESSION_SECRET`.

The included `deploy.py` is a reference helper, not a hardened production deployment system. Review it before using it, and use a separate migration process for an existing database with user records.

**Never commit credentials.** API tokens, session secrets, demonstration passwords, real account data, and D1 exports must remain outside this repository. The public repository contains only code, schema, public vocabulary, licenses, and documentation.

## Data and privacy

- Learner accounts and study records live in D1, not in this repository.
- Database exports may contain personal data and must never be committed or attached to a public issue.
- Authentication state uses a signed HttpOnly cookie.
- Public vocabulary and build inputs contain no learner data.

## Licenses

- TSL-derived vocabulary: CC BY-SA 4.0. Attribution and modification details are in [`sources/NOTICE.md`](sources/NOTICE.md).
- ECDICT reference material: MIT. License copy in [`sources/ecdict-LICENSE`](sources/ecdict-LICENSE).
- CMUdict reference material: BSD-2-Clause. License copy in [`sources/cmudict-LICENSE`](sources/cmudict-LICENSE).
- Original English example sentences: created for this project.

No separate license has been declared for the application source code.