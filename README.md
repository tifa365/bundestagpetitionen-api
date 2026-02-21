# Bundestag ePetitionen API

Unofficial [OpenAPI 3.1](https://spec.openapis.org/oas/v3.1.0) specification and Python client for the German Bundestag's public e-petitions platform at [epetitionen.bundestag.de](https://epetitionen.bundestag.de).

There is no official API. The platform (built on **Condat CMS**) serves HTML pages and AJAX HTML fragments. This project reverse-engineers the URL scheme, parameters, and response behavior, and provides:

1. **`openapi.yaml`** — complete OpenAPI spec (37 paths, 38 operations)
2. **`bundestag-petitions`** — Python client library + CLI that parses HTML into structured JSON

## Python client

### Install

```bash
uv pip install -e .
# or
pip install -e .
```

### Library usage

```python
from bundestag_petitions import PetitionClient

with PetitionClient() as client:
    # List petitions open for co-signing
    result = client.list_petitions(status=2, page=0, batchsize=12)
    for p in result.items:
        print(f"{p.petition_id}: {p.title} ({p.signature_count} signatures)")

    # Search
    result = client.search_petitions("Frauen", status=2)

    # Petition detail (date must match creation date)
    detail = client.get_petition(year=2020, month=9, day=3, petition_id=115574)
    print(detail.petition_text)

    # Or from a listing URL directly
    detail = client.get_petition_from_url(result.items[0].detail_url)

    # Forum threads
    forum = client.get_forum_comments(year=2020, month=9, day=3, petition_id=115574)
    for thread in forum.items:
        print(f"{thread.author}: {thread.title} ({thread.reply_count} replies)")

    # Signature count (lightweight)
    count = client.get_signature_count(year=2020, month=9, day=3, petition_id=115574)
```

### CLI

All commands output JSON to stdout.

```bash
# List petitions (cards or table view)
bundestag-petitions list --status 2 --batchsize 12 --pretty
bundestag-petitions list --status 4 --view table --pretty

# Search
bundestag-petitions search "Frauen" --pretty

# Petition detail
bundestag-petitions detail --year 2020 --month 9 --day 3 --id 115574 --pretty

# Forum comments
bundestag-petitions forum --year 2020 --month 9 --day 3 --id 115574 --pretty

# Just the signature count
bundestag-petitions signatures --year 2020 --month 9 --day 3 --id 115574
```

**Output options:**

| Flag | Effect |
|---|---|
| `--pretty` | Indented JSON |
| `--jsonl` | One JSON object per line (for streaming/pipes) |
| `--raw-html` | Dump the raw HTML response instead of JSON |
| `--out PATH` | Write to file instead of stdout |
| `--debug` | Print request URLs and cookie state to stderr |
| `--delay N` | Wait N seconds before the request (politeness) |
| `--cookie-jar PATH` | Persist cookies between runs |

**Exit codes:** 0 = ok, 2 = invalid args, 3 = not found, 4 = parse error, 5 = network error

### Data models

The client returns frozen dataclasses:

- **`PetitionSummary`** — id, title, category, signature_count, forum_post_count, days_remaining, signing period timestamps
- **`PetitionDetail`** — full text, reasoning, petitioner, status, creation_date, signing_deadline, signature_count, quorum_reached
- **`ForumThread`** — thread_id, author, date, time, title, thread_url, last_reply_author, reply_count
- **`PaginatedResult[T]`** — items, page, batchsize, total_pages, has_next, source_url

### Enums

```python
from bundestag_petitions import PetitionStatus, SortKey

PetitionStatus.SIGNING   # 2 — open for co-signing
PetitionStatus.REVIEW    # 3 — under review
PetitionStatus.COMPLETED # 4 — completed

SortKey.SIGNATURES       # "mz_d"
SortKey.DEADLINE         # "mzfrist_d" (status 2 only)
SortKey.VOTUM            # "votum_d" (status 4 only)

SortKey.VOTUM.available_for(PetitionStatus.COMPLETED)  # True
SortKey.VOTUM.available_for(PetitionStatus.SIGNING)    # False
```

## OpenAPI spec

### Quick start (curl)

```bash
# Fetch petitions open for co-signing
curl 'https://epetitionen.bundestag.de/epet/petuebersicht/mz.nc.content.teaser-petitionen-cards.$$$.ssi.true.status.2.page.0.batchsize.4.html'

# Search
curl 'https://epetitionen.bundestag.de/epet/petuebersicht/suche.content.teaser-petitionen-cards.$$$.text.Frauen.status.2.page.0.batchsize.4.html'

# Petition detail
curl 'https://epetitionen.bundestag.de/petitionen/_2020/_09/_03/Petition_115574.nc.html'

# PDF download
curl -O 'https://epetitionen.bundestag.de/epet/petition/pdfdownload?petition=115574'
```

> No cookies, session, or special headers required for read-only endpoints.

### Key concepts

**The `$$$` separator** — literal string in URL paths, part of Condat CMS. `%24%24%24` also works. `$$`, `$`, or nothing returns an error.

**Dot-separated parameters** — `key.value` pairs joined by dots: `.ssi.true.status.2.page.0.batchsize.12.html`. Key order doesn't matter. Duplicate keys: last wins. Unknown keys cause error.

**Petition statuses:**

| Status | Meaning | URL segment |
|---|---|---|
| `2` | Mitzeichnungsfrist (co-signing) | `mz.nc.content` |
| `3` | In der Prufung (review) | `mz.nc.pruefung.content` |
| `4` | Abgeschlossen (completed) | `mz.nc.abgeschlossen.content` |

**Batchsize whitelist:** 4, 8, 10, 12 only.

**Text search:** must be percent-encoded UTF-8. Dots split the parameter (no escape). Slashes cause 404.

### Validation

```bash
uvx schemathesis run openapi.yaml \
  --url https://epetitionen.bundestag.de \
  --rate-limit '20/m' \
  -m positive
```

## Files

| File | Description |
|---|---|
| `openapi.yaml` | OpenAPI 3.1.0 specification |
| `src/bundestag_petitions/` | Python client library |
| `pyproject.toml` | Package metadata (deps: httpx, beautifulsoup4, lxml) |
| `fuzz.sh`, `fuzz2.sh` | Shell fuzzing scripts used during spec development |

## Scope

Read-only public browsing only. Not included: authentication, co-signing, forum posting, account management.

## License

The spec documents a public government website. The petition data is published by the [Deutscher Bundestag - Petitionsausschuss](https://epetitionen.bundestag.de).
