# Source and container validation

[Evaluation](README.md) · [Setup](../setup/README.md) · [Roadmap](../Plan.md)

This record separates local source checks, synthetic examples and the earlier
isolated ARM Linux Compose trial. Synthetic fixtures contain no private corpus
material. Each dated section states what its checks establish.

## Validation index

Choose a check by the behavior you want to verify. Each entry records its own date, environment and scope.

| Record date | Read this record | Boundary |
| --- | --- | --- |
| 2026-12-01 | [Partial import and retry](#partial-import-and-retry) | Second-batch interruption, same-collection retry and local activation |
| 2026-12-01 | [Rollback, integrity and assembly conflicts](#rollback-integrity-and-assembly-conflicts) | Local activation history, Qdrant payload and document checks, duplicate and conflicting inputs |
| 2026-12-01 | [Assembly, import and activation](#assembly-import-and-activation) | Base retention, simulated Qdrant connection failure and rejected local activations |
| 2026-12-01 | [Conversion failure](#conversion-failure) | Diagnostic manifest and preservation of the active local release |
| 2026-12-01 | [Four standalone Reproduce routes](#four-standalone-reproduce-routes) | Fresh public clone and Python environment for each route |
| 2026-12-01 | [Provider failure before and after output](#provider-failure-before-and-after-output) | Application selector with two deterministic model doubles |
| 2026-12-01 | [Owner decisions and review identity](#owner-decisions-are-bound-to-one-review) | Same draft, different review response |
| 2026-12-01 | [Clean-checkout browser acceptance](#clean-checkout-browser-acceptance) | Conversation continuity in Chrome with synthetic services |
| 2026-12-01 | [Clean-checkout retrieval smoke test](#clean-checkout-retrieval-smoke-test) | Three labeled queries through real BGE, embedded Qdrant and loopback MCP |
| 2026-12-01 | [Atlas offline replay](#atlas-offline-replay) | Clean public checkout, two saved reviews and a revised briefing |
| 2026-10-29 | [Duplicate documentation cleanup](#duplicate-documentation-cleanup--2026-10-29) | Full contributor checks pass in the source checkout; source-path compatibility preserved |
| 2026-10-29 | [Ingestion reliability repair](#ingestion-reliability-repair--2026-10-29) | Collision/failure regressions and host CLI handoff; synthetic local checks, no live update |
| 2026-10-29 | [Coordination indentation repair](#coordination-indentation-repair--2026-10-29) | Restored test collection; full configured pytest suite completed |
| 2026-10-25 | [Documentation consolidation](#documentation-consolidation--2026-10-25) | Path migration, retained assets, source-ID compatibility and packaging checks |
| 2026-10-25 | [Architect and Technical Writer follow-up](#architect-and-technical-writer-follow-up--2026-10-25) | Latest reviewed documentation, functional diagram labels and corrected setup/reference guidance |
| 2026-10-25 | [Documentation alignment](#documentation-alignment--2026-10-25) | Earlier October 25 alignment baseline |
| 2026-10-21 | [Reader-facing pass](#reader-facing-documentation-pass--checked-2026-10-21) and [earlier documentation pass](#earlier-documentation-and-diagram-consistency--checked-2026-10-21) | Earlier documentation counts and browser checks |
| 2026-10-21 | [Whole-project source review](#earlier-whole-project-source-review--checked-2026-10-21) | Source checks and synthetic browser acceptance |
| 2026-10-21 | [Artifact-review workflow](#artifact-review-workflow--checked-2026-10-21) | Saved-response CLI and scripted Atlas revision |
| 2026-10-06 | [Historical answer-quality investigation](#historical-answer-quality-investigation--2026-10-06) | Development failures, local corrections and their dated rollout states |
| 2026-09-14 | [Knowledge-update-to-answer slice](#first-complete-knowledge-update-to-answer-slice--checked-2026-09-14t142344-0400) | Four-job pipeline, release pinning and bounded acceptance scripts |
| Undated baseline sections | [Local source checks](#checked-locally), [isolated container trial](#isolated-container-trial) and [limits](#not-established-by-this-pass) | Earlier source-refactor and ARM Linux evidence; no new check is implied |

For recorded running-service outcomes, use [deployment status](../setup/private-deployment/STATUS.md).

![The workflows covered by the validation evidence below.](../architecture/diagrams/harness-workflows.gif)

[Local browser version](../architecture/diagrams/harness-workflows.html)

## Partial import and retry

With release A active, embedded Qdrant accepted the first 128 points of a 129-point release B. The test raised an exception before the final one-point upsert reached Qdrant. B retained exactly the first 128 IDs and had no import receipt. Activation was rejected. Search and read through the local current pointer both returned “Atlas approval is pending.” from A.

Retrying the same prepared bundle against the partial collection raised the existing-point-inventory error. All 128 IDs remained in place. The test then removed only its disposable, inactive B collection and imported the same bundle again. The importer recreated B and verified all 129 expected IDs. Retrieval still served A until explicit activation. After activation the same search and read returned “Atlas approval is complete.”

Run from the repository root in the configured Python environment:

```bash
PYTHONPATH=src python -m pytest -q tests/test_jobs.py::test_partial_import_retry_and_activation
```

The second case executes the final upsert before raising the same client-side timeout. B already held all 129 expected IDs, but the import receipt was absent and activation was rejected. Search and read returned A. Re-importing the same bundle into B succeeded, wrote the verification receipt and left exactly 129 points. Search and read returned A until explicit activation, then returned the revised passage from B.

A third case inserted an unrelated ID into the partial collection, bringing its count to 129. Retry rejected the mismatched inventory and preserved the exact set of stored IDs. B had no import receipt, A remained active, and search and read returned the original passage. Each case executes the Python example from the operator guide with a client exposing only scroll and close and checks its exact output.

Expected result: three passing cases. The fixture uses in-memory Qdrant, a deterministic encoder and a local release pointer. The timeout is injected on either side of the final write. Network transport and live deployment recovery were outside this check. See the [operator decision table](../workflows/ingestion/README.md#retry-after-an-import-timeout).

### Lost HTTP response after a completed upsert

On 2026-12-01 a standalone Qdrant 1.19.1 process ran on macOS arm64 loopback with synthetic data, Python 3.12.14 and qdrant-client 1.19.0. A forwarding HTTP proxy observed completed responses for the 128-point and one-point upserts with `wait=true`. It closed the downstream socket after receiving the second completed response, before returning it to the importer. The client reported a remote protocol error. B contained exactly the 129 expected IDs and had no import receipt. Search and read returned A. A direct retry using the same bundle and collection verified 129 points and 129 documents, sampled three vectors, and wrote the receipt. Search and read still returned A, then returned the revised B passage after explicit local activation. This run covered one writer and a dropped response on loopback.

From the repository root in the configured Harness Python environment, supply a local Qdrant 1.19.1 executable. The [check](../../scripts/verify_http_retry.py) starts its own loopback server and proxy with temporary storage and synthetic documents.

```bash
PYTHONPATH=src:tests python scripts/verify_http_retry.py --qdrant /path/to/qdrant
```

The JSON result records completed batches of 128 and 1, the client transport error, 129 verified points and the sequence of releases served: A after the disconnect, A after retry, B after activation. On macOS, append `--benchmark` to measure the operator command at 1,000 and 10,000 chunks. Each size emits three JSON records with trial number, elapsed seconds and peak client RSS in MiB. Timing and memory are observations with no pass threshold.

### Inventory command cost

The [documented inventory command](../workflows/ingestion/README.md#retry-after-an-import-timeout) ran on the same machine with one short synthetic document per chunk, deterministic 768-dimensional embeddings and a local HTTP collection. Both sizes reported zero missing and zero unexpected IDs.

| Chunks | Bundle validation | Qdrant ID scan | Full command | Peak client RSS |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.047 s | 0.023 s | 0.41 s | 109.7 MiB |
| 10,000 | 0.437 s | 0.041 s | 0.84 s | 185.2 MiB |

Values are medians of three runs per size using fresh Python processes and warm filesystem caches. Bundle validation includes local documents, vectors, checksums and construction of the expected ID set. The scan includes client setup and scrolling IDs. Those two phases were timed independently after module import. Full-command wall time includes interpreter startup and imports. Peak RSS is for the full client process, measured with macOS `/usr/bin/time -lp`. Server memory and fixture creation are excluded. For this fixture, local validation accounted for most of the size-dependent increase. Larger bundles, longer documents and remote Qdrant connections need their own measurements.

## Rollback, integrity and assembly conflicts

Seven local fixture cases passed on 2026-12-01 at public commit [`44ebdea`](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/commit/44ebdea889ee6fc3169fbc91fd7275ea13cda76a).

| Operation | Fixture change | Observed result |
| --- | --- | --- |
| Local rollback | Activate release A, then B, then call `rollback()`. | The active local release path returned to A using activation history. For a deployed Retrieval with a literal release-directory pin, follow the [activation checklist](../workflows/ingestion/knowledge-base-update-checklist.md#4-activate-retrieval) with the previous verified release, then search and read a known passage. |
| Qdrant verification | Change the text payload of one existing point after import. | Bundle verification raised a metadata error. |
| Document read | Change the prepared file and read using its original content hash. | The local document store raised a checksum error. |
| Exact duplicate | Assemble a copy of the base as the delta. | One document retained, one duplicate reported, zero chunks added. Rows and vectors matched the base. |
| Conflicting identities (three cases) | Reuse a point ID for a different chunk, change the chunk inventory for the same document, or change the vector for a shared chunk. | Each case raised an error, left both inputs unchanged and created no merged output directory. |

From the pinned checkout with development dependencies installed, run:

```bash
python -m pytest -q \
  tests/test_jobs.py::test_rollback_uses_activation_history \
  tests/test_data.py::test_verification_detects_payload_tampering \
  tests/test_data.py::test_document_store_checks_hash_and_path \
  tests/test_assembly.py::test_identical_document_is_retained_once \
  tests/test_assembly.py::test_conflicting_shared_identity_is_rejected_without_output
```

Expected result: `7 passed`. The [earlier assembly and import checks](#assembly-import-and-activation) cover adding a new document and losing the Qdrant connection during an update.

## Assembly, import and activation

On 2026-12-01, three local fixture tests passed at public commit [`a138258`](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/commit/a138258ed340a34ba4de4aaae1b5473315e76eed).

- **Assembly.** The merged bundle retained Atlas (`a.md`) and added Borealis (`b.md`). The test compared document bytes, chunk rows and vectors, and verified that both input inventories were unchanged. The report recorded two documents in total, one added, zero chunks encoded and no activation.
- **Import failure.** A second update raised `Qdrant unavailable` when the test replaced the connection function with one that throws. The first release remained active. This checks the release selection after a connection failure. The [partial-import test](#partial-import-and-retry) covers an interruption after one successful batch.
- **Activation prerequisites.** Activation rejected a release directory missing its import/verify record. With an empty import record and coverage lacking a Qdrant collection name, activation also raised an error.

From the pinned checkout with development dependencies installed, run:

```bash
python -m pytest -q \
  tests/test_assembly.py::test_preserves_base_and_appends_delta_without_changing_inputs \
  tests/test_jobs.py::test_failed_import_leaves_active_release_unchanged \
  tests/test_jobs.py::test_activate_requires_import_and_collection
```

Expected result: `3 passed`. See the [deployment-specific activation modes](../workflows/ingestion/README.md#backups-and-activation) for how running Retrieval selects a verified release.

## Conversion failure

On 2026-12-01, two local [ingestion tests at public commit `ad11ec4`](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/blob/ad11ec43e8d9d6f7d750d6c7114b6738f718c772/tests/test_jobs.py#L133-L158) passed. The first supplied only an unreadable text file. Conversion raised an error and retained a failure report in the extraction directory’s `manifest.json`.

The second published a local fixture release, added an unreadable file and retried the update. It raised `Conversion failed`. The active release path, history bytes and Qdrant collection names stayed the same, and only one prepared release directory existed. This check used temporary local data and test fixtures. It did not query a deployed service.

From the pinned checkout with development dependencies installed, run:

```bash
python -m pytest -q \
  tests/test_jobs.py::test_all_failed_conversion_retains_diagnostic_manifest \
  tests/test_jobs.py::test_failed_conversion_preserves_active_release_and_index
```

Expected result: `2 passed`.

## Four standalone Reproduce routes

On 2026-12-01 all four command sequences from the [published Reproduce guide](https://github.com/lm2000/nora-intelligence-system-online/blob/2c20329cda7335166e0eda311ecf6858c74880dc/src/content/reproduce.md) exited successfully on macOS. Each route started in a separate empty directory, cloned the public repository, checked out the guide’s revision and created a fresh Python 3.12.16 virtual environment. Package downloads could use host caches. The UI install used pnpm 12.8.1.

| Route | Public checkout | Observed result |
| --- | --- | --- |
| Atlas offline replay | [`1f44e9a`](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/commit/1f44e9accce179f1b9a812489fff0c61410b871b) | `synthetic_cycle_complete`, finding F1 accepted, atlas-v1 → atlas-v2, zero model calls, `requires_owner_review`. |
| Source checks | [`7ea9e49`](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/commit/7ea9e4915f4e1ad446aeaf077ccbbbfc1aa2d053) | `make validate` passed. Python reported 332 passed, 8 skipped, 3 warnings and 11 passed subtests. Five UI tests, TypeScript, production UI build, 572 local links/assets/anchors, 16 diagram pairs and the 203-file release check passed. |
| Retrieval smoke | [`7ea9e49`](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/commit/7ea9e4915f4e1ad446aeaf077ccbbbfc1aa2d053) | Real BGE, embedded Qdrant and loopback MCP returned the expected document at rank 1 for atlas-release, atlas-events and cedar-support. Three indexed documents, three queries, `pass: true`. No answer model ran. |
| Browser acceptance | [`d5106e6`](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/commit/d5106e62b7d97847e1a2296e1ea5f9b3c485e922) | Playwright 1.64.0 installed Chromium. All 10 acceptance checks passed with synthetic services. Reload restored the same conversation ID and a separate topic received a different ID. |

## Provider failure before and after output

On 2026-12-01 both [selector tests](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/blob/d5106e62b7d97847e1a2296e1ea5f9b3c485e922/tests/test_selector.py) passed in a clean checkout of `d5106e6`. When the first model failed before returning output, the caller received `from-strong`. Each model was invoked once. When the first model failed after streaming one chunk, the caller received `from-cheap-1` followed by a `RuntimeError`. The second model received zero calls.

From the repository root with development dependencies installed, run:

```bash
python -m pytest -q tests/test_selector.py::test_fallback_before_output_uses_strong_model tests/test_selector.py::test_partial_stream_failure_does_not_fallback
```

Expected output: `2 passed`. The tests inject failures into local model doubles. Live provider availability and gateway retries are outside their scope.

## Owner decisions are bound to one review

On 2026-12-01, two tests passed at public commit [`d5106e6`](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/commit/d5106e62b7d97847e1a2296e1ea5f9b3c485e922). The baseline recorded the fixture's owner decisions and supplied artifact versions. The [cross-review regression](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/blob/d5106e62b7d97847e1a2296e1ea5f9b3c485e922/tests/test_evaluation_review.py#L260) kept the packet fixed and swapped two finding IDs in a second saved response. Replay accepted that response. Applying the original decisions to it raised `decision_review_mismatch` and left no revision directory.

From the repository root in the development environment, run:

```bash
python -m pytest -q tests/test_evaluation_review.py::test_example_records_decisions_versions_and_unchanged_scores tests/test_evaluation_review.py::test_decisions_cannot_transfer_to_another_review_of_the_same_packet
```

## Clean-checkout browser acceptance

On 2026-12-01, all ten [browser acceptance checks](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/blob/d5106e62b7d97847e1a2296e1ea5f9b3c485e922/scripts/ui_acceptance.py#L247) passed with zero failures in a clean public checkout of `d5106e6`. The runner built the UI, used Playwright 1.64.0 with installed Chrome, and started a local assistant with synthetic retrieval, a model double and an in-memory checkpointer.

The browser sent “My topic is cedar” followed by “What was my topic?”. After reload, the last reply still contained `cedar; questions=2` and the conversation ID matched. Starting a maple conversation produced a different ID. Restoring the original ID and reloading brought back the cedar reply. Other checks covered the single-assistant interface, history by UUID, retired routes, browser errors, mobile layout and the unavailable-service state. The backend stayed running during the history restoration checks; PostgreSQL restart durability is a separate test.

To repeat the run, follow the [browser setup at the tested revision](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/blob/d5106e62b7d97847e1a2296e1ea5f9b3c485e922/docs/setup/README.md#browser-acceptance-with-synthetic-services). From the repository root run `python scripts/ui_acceptance.py`; inspect the passed and failed lists in the generated `.verification/ui-acceptance-*/ui-acceptance-result.json`.

The separate [release-pin regression](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/blob/d5106e62b7d97847e1a2296e1ea5f9b3c485e922/tests/test_jobs.py#L452) also passed both parameterized cases at this revision. After activating B, a read pinned to A succeeded while A was available and returned an MCP tool error when A was unavailable, even though B contained the same document ID.

## Clean-checkout retrieval smoke test

On 2026-12-01, the [retrieval smoke test](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/blob/7ea9e4915f4e1ad446aeaf077ccbbbfc1aa2d053/scripts/synthetic_smoke.py) passed in a clean public checkout of `7ea9e49` with a fresh Python 3.12 environment. From the repository root, after installing the locked server and embedding dependencies, we ran:

```bash
nora cache-model
python scripts/synthetic_smoke.py --model-path .runtime/models/bge
```

The test used the pinned BAAI/bge-base-en-v1.5 encoder, embedded Qdrant and a loopback MCP server. The index verified three documents, three chunks and three points. For each labeled query (`atlas-release`, `atlas-events`, `cedar-support`), the expected document ranked first. The direct reads also passed their text-length and continuation-offset checks.

The JSON reported `retrieval.count: 3`, `hit1: 1.0`, `hit5: 1.0`, `mrr5: 1.0` and top-level `pass: true`. These scores describe retrieval on this three-question fixture. The test made no answer-model calls.

## Atlas offline replay

On 2026-12-01, the [Atlas replay](https://github.com/lm2000/nora-ai-knowledge-agent-harness-public/blob/1f44e9accce179f1b9a812489fff0c61410b871b/docs/workflows/artifact-review/README.md#local-example) ran from a clean checkout of public commit `1f44e9a` in a fresh Python 3.12 virtual environment. From the repository root, `nora review-example --output .private/atlas-review-cycle` replayed two saved reviews.

The generated `summary.json` reported `synthetic_cycle_complete`, accepted finding `F1`, and advanced `atlas-v1` to `atlas-v2` with zero model calls. The revised briefing in `revision/artifact.json` added the rollback rehearsal:

> Atlas release requires a passing payment-service load test and a completed rollback rehearsal.

The delivery decision was `requires_owner_review`. This run verified the saved-review workflow and the resulting text. It did not measure model quality.

## Duplicate documentation cleanup — 2026-10-29

Retired 49 remaining legacy document/diagram copies in favor of their canonical
`docs/` counterparts. Their exact bytes and a path/checksum inventory are retained
in the maintainer's ignored local archive. Archived the untracked local skill
mirrors as well; canonical skills remain in Agentic Tools, and `/skills/` is
ignored to prevent accidental reintroduction. Executable setup helpers, runtime
data and historical evidence remain in place. Existing logical knowledge-refresh
source IDs still resolve through the physical `source_paths` mapping.

From the repository root in the owning Conda environment:

```sh
conda run --no-capture-output -n nora-ai make validate
conda run --no-capture-output -n nora-ai python -m pytest -q operations/knowledge-refresh/test_refresh.py
```

Both commands passed: 333 Python tests, 8 skips, 11 subtests; 5 UI tests,
TypeScript and the production UI build; lint/format and shell checks; 53 public
documents and 572 local links; 16 HTML/GIF diagram pairs; and 203 allowlisted
release files. The separate refresh tests passed 19 tests and 15 subtests.
The three dependency deprecation warnings noted below remain. This resolves
the checkout inventory blocker from the ingestion repair; no checker was
disabled or relaxed. Owner authorized committing and pushing these source
changes. No runtime deployment, corpus activation or public snapshot refresh
was performed by this cleanup.

## Ingestion reliability repair — 2026-10-29

Reproduced nine failing regression cases before changing ingestion: same-stem
and flattened-path output collisions, partial conversion returning success,
preparation accepting a failed legacy manifest, missing/aliased converted
files, all-failed conversion losing its diagnostic manifest, a failed batch
advancing the active release, and the host CLI accessing a nonexistent
`BGEClient.tokenizer`.

Conversion now derives output names from the complete relative source path,
uses exclusive writes, retains diagnostics and raises on any conversion
failure. Preparation independently checks failed reports and converted targets.
The host CLI passes the pinned local tokenizer separately from the HTTP
embedding client. An additional prerequisite test confirms that a missing
model cache stops before creating release artifacts.

From the repository root in the owning `nora-ai` Conda environment:

```sh
conda run --no-capture-output -n nora-ai make test lint
```

Result: **333 tests passed, 8 skipped and 11 subtests passed**; Ruff lint and
format checks passed. Three dependency deprecation warnings remain (Starlette
and AG-UI/LangGraph). Ten new regression/prerequisite cases cover the changes.
The host CLI check runs conversion, preparation, import verification and local
activation using a real `BGEClient` with its HTTP request replaced by a
deterministic response, a tokenizer double and an in-memory Qdrant index. It
also rejects local model-weight initialization. Failure checks confirm that
the previous active release, activation history and collection inventory stay
unchanged. Original fixture bytes remain intact.

UI tests (5), TypeScript checks, the production UI build, shell syntax and the
203-file release allowlist check also passed. Repository-wide `make linkcheck`
and `make diagrams` stop at a pre-existing manifest inventory mismatch: legacy
root documentation copies and local `skills/` documents remain outside
`public-docs.json`. Those files were not removed or added to the public list.
Checking a temporary copy of the 203 allowlisted files passed: 53 documents,
570 local links and the existing diagram inventory. This scoped result does
not make the original checkout's documentation inventory checks green.

This validates local source contracts, not real Docling extraction, BGE quality,
host networking, installed Docker images or cloud activation. No existing
corpus, running service or deployment was updated. Earlier live evidence below
retains its original scope.

## Coordination indentation repair — 2026-10-29

Corrected the two-space indentation of the FastMCP initialization in
`src/nora/coordination.py:113` to match its four-space function body. Python's
parser reproduced the `IndentationError` before the edit.

From the repository root on the maintainer's Mac, using the owning `nora-ai`
Conda environment:

```sh
/opt/miniconda3/bin/conda run --no-capture-output -n nora-ai make test PYTHON=/opt/miniconda3/envs/nora-ai/bin/python
```

The verified run explicitly selected that environment's Python executable:
323 tests passed, 8 skipped, and 11 subtests passed. Three warnings concern
deprecated dependency APIs in Starlette/AnyIO and AG-UI/LangGraph. Ruff on the
changed module and the whitespace check passed. This resolves the collection
blocker recorded during documentation consolidation; skipped tests and live
deployment remain outside this result.

## Reader-facing documentation pass — checked 2026-10-21

The README now names Michael's application work before a compact system view.
The detailed architecture remains linked; the Atlas guide states the local
saved-response boundary before describing external review routes. The roadmap
and this record distinguish current source checks from earlier dated results.

Local checks pass for 53 public documents, 508 local links and assets, 14
HTML/GIF diagram pairs and the 200-file source manifest. The new GIF was
exported from its HTML and inspected. Headless browser checks at 800 and 390
pixels found no page errors or page-level horizontal overflow and confirmed
that selecting a node reveals its details. At mobile width the diagram scrolls
inside its panel to keep labels readable. These checks do not test live services.

## Earlier documentation and diagram consistency — checked 2026-10-21

This documentation-only pass aligns processing contracts and source/deployment
descriptions, adds the missing question-answering workflow row, removes the
invented design concept and reorganizes the diagram catalog into three main
views plus technical detail. Nine changed HTML views have matching regenerated
GIFs; smaller workflow labels and legends are larger within the existing style.

At that pass, local links, ten HTML/GIF pairs and the 192-file source manifest
passed. The two standalone workflow views passed deterministic checks and
browser containment at four desktop sizes, with light/dark captures. A separate
read-only review found remaining old tooltip and activation claims; those were
corrected in the same pass. Application code, live services and corpus data were
unchanged. The dated
configuration reference reconciles saved operating guidance and is not a fresh
live deployment check.

## Earlier whole-project source review — checked 2026-10-21

Two improvement passes reviewed documentation, architecture, workflows, code,
setup, tests, the embedded UI and public/private source boundaries.

| Finding | Change and evidence |
| --- | --- |
| The main entry point hid the engineering story | README now leads with the problem, contribution, architecture, workflows, trade-offs and evidence |
| The roadmap covered only artifact review | Plan.md again covers the whole harness and keeps separate acceptance work visible |
| Evidence and visual rules were scattered | Evaluation has one index, historical findings retain their dated record, and DESIGN.md records existing visual rules |
| Diagram export assumed one viewer implementation | The exporter supports both maintained HTML formats; both updated GIFs were regenerated from their HTML |
| A valid large review could produce unreadable revision input | Compact feedback and an explicit output bound are covered by two regression tests |
| Workspace reference copies blocked public-doc inventory | Exact existing skill-copy paths are classified explicitly; unclassified new documents still fail inventory checks |

**Results from that pass:** 323 Python tests and 11 subtests passed; eight tests skipped.
Lint and formatting, five UI server-boundary tests, TypeScript, the production
build, shell syntax, local links, ten HTML/GIF pairs and the 192-file source
release manifest pass. Three upstream dependency deprecation warnings remain.
External documentation URLs were inventoried rather than fetched by linkcheck.
A fresh-context, read-only review of all 23 changed files found no blocking
defects. It inspected source and documentation; the checks above supply execution
evidence. The primary checkout's staged entries were preserved exactly.

The browser acceptance script passes ten scenarios against synthetic services,
including follow-up, history restoration, mobile layout and an unavailable
backend without losing the selected conversation. Screenshots of these states
were inspected. All ten diagrams were inspected in the browser; the two changed
workflow viewers also passed automated checks at four desktop sizes with light
and dark screenshots. Private receipts are excluded from publication.

This pass does not add real-provider quality measurements, representative
retrieval results or deployment acceptance. Those remain separately scoped in
the roadmap. The earlier workflow and deployment records below retain their
original counts and boundaries.

## Artifact-review workflow — checked 2026-10-21

The local workflow adds saved-response validation, explicit owner-decision and
revision recording, and a two-version synthetic Atlas example. It does not call
an inference provider, edit an artifact automatically, or change conversations,
corpus data, services or refresh automation.

- 321 Python tests pass, eight skip, and 11 subtests pass. New review tests cover
  invalid identity/quotes/content, null failure scores, duplicate feedback,
  unknown-fact ownership, input limits, interrupted state, stale decisions,
  no-change outcomes and linked revisions. Existing runtime contracts also pass.
- Decisions bind to the exact saved response hash. Regression tests reject
  decisions reused for another review of the same packet, decisions without
  that hash, edited feedback and changed saved responses. Revision recording
  checks receipt hashes and feedback against the original response.
- All three review CLI commands were exercised from this checkout. The example
  retains the missing-prerequisite correction, rejects an invented duration and
  avoids duplicating an existing question. Its reviews and owner decisions are
  scripted fixtures, not a live judge or measured quality improvement.
- Both workflow diagrams pass nine deterministic showcase checks with no errors
  or warnings. Automated browser evidence passes at four desktop sizes; light
  and dark screenshots were visually inspected. Matching GIF previews come from
  the actual delivered HTML. Private browser receipts stay outside publication.
- Lint/format and the 191-file source-release check pass. A clean allowlisted
  source snapshot passes 52-document link checking, ten HTML/GIF pair checks,
  source scanning and 42 focused review/CLI tests. In the primary checkout,
  link/diagram inventory remains blocked by the existing unlisted skills tree.

The separate website source has a local Workflows page using the same diagram
bytes; its own context records site-specific checks. Neither source change is a
publication or deployment. Historical validation below retains its original scope.

## Checked locally

- Python contract tests cover deterministic preparation, exclusions, document hashes, generation-pinned GCS reads through a double, incompatible and corrupted imports, Qdrant round trips, atomic request accounting, routing failures and model-cache validation.
- The real Deep Agents/LangGraph and AG-UI adapters run with a deterministic model double and an in-memory checkpointer. Tests cover grounding, bounded follow-up context, history, request limits and recovery after retrieval failure.
- The real MCP server handles initialization, tool discovery, search/read, authentication and invalid requests.
- The separate real-BGE smoke test downloads the pinned public model, verifies its cache receipt, encodes three fictional documents, imports an embedded Qdrant index and uses the MCP SDK over loopback HTTP. Each of three labeled questions ranks its expected document first: Hit@1, Hit@5 and MRR@5 are 1.0.
- The retained Google Cloud foundation tests exercise configuration, offline plans and mocked resource checks; they create no cloud resources.
- The UI has server-boundary tests, a TypeScript check and a production build without a credential file. Browser interaction is checked against a synthetic backend.
- Documentation links, anchors, diagram inventory, HTML/GIF pairs and source-release paths are checked. Python wheel/source distributions and the explicit public source archive are inspected for their intended contents.

The source-refactor pass completed 80 Python tests, 11 cloud-planning subtests and three UI tests, including validation from a freshly extracted source archive and installed wheel. The public tests and [smoke script](../../scripts/synthetic_smoke.py) are the reproduction entrypoints.

The subsequent publication cleanup repeated the source checks, built the Python distributions in an isolated environment, and passed UI tests, type checking and the production build on CI's Node.js 22.22.0. Visual review covered all six editable Excalidraw drawings and nine Mermaid diagrams. Four target drawings received corrected text spacing and matching browser-rendered SVG previews; the service inventory diagram was rearranged to separate the BGE connection labels. These documentation changes do not implement or deploy the selected target architecture.

## Isolated container trial

The separate VM task records the earlier five-service 0.1.0 baseline as already deployed, with three example documents, Atlas answers/follow-up and history after browser refresh. Its deployed source archive SHA-256 is `40d1d121e173523492f50b70096fb2cf1ad08400b6b8107d015199503e98a8dc`. That is a recorded result from that task, not an independent host probe here; the new candidate in this checkout is distinct and not deployed. The next deployment is a controlled upgrade of that existing baseline, not a new VM or initial deployment. VM reboot recovery, full-corpus operation and the new architecture were not proven by browser refresh.

The trial built both application images and started the five default services on Linux aarch64 under Colima, with four CPUs and about 8 GiB RAM. Containers used Python 3.12.12, Node.js 22.22.0, the pinned PostgreSQL/Qdrant images and Ollama Cloud `gpt-oss:20b`. All 18 installed backend modules matched the reviewed source. The container dependency check found no broken requirements.

| Check | Observed result |
| --- | --- |
| Preparation and server import | Three fictional documents and three points imported; document payloads and all three vector samples verified |
| Question | Correct Atlas release date, October 12, 2026, and owner, Jordan |
| Same-conversation follow-up | Correct payment-service load test and rollback prerequisites |
| Missing evidence | Correctly stated that Cedar promises no resolution-time guarantee |
| PostgreSQL and Coordination restart | All four existing message IDs, roles and contents preserved exactly |
| Backup and fresh storage | Custom-format dump restored into a separate PostgreSQL instance with a new volume; the same four messages matched exactly |
| Post-restore follow-up | Correct owner and date; conversation grew to six messages |
| Containerized browser UI | All six messages returned through the UI history proxy; the final restored turn rendered after reload; mobile width and new-conversation checks passed without browser errors |
| Access configuration | Compose forwarded a configured UI origin and MCP hostname; accepted requests returned 200, unconfigured values returned 403/421, and missing MCP credentials returned 401 |

These are four application question requests, each with one recorded knowledge call. They are not provider billing or token measurements. The trial uses generated service credentials and isolated volumes; the existing deployment was not changed.

The first database image pull needed one retry after a registry connection failure. A host-only temporary path was then moved under an existing Colima-shared directory so bind mounts could resolve. The application fix made UI origins and MCP allowed hosts configurable through Compose. No Docker or Colima settings were changed.

## Not established by this pass

Representative answer quality, correction behavior, other CPU/host targets, resource and failure limits, real GCS access, optional Docling conversion and additional client identities remain unverified. Tailscale is the selected private communication path; this trial does not establish a working connection from another device.

The three synthetic questions are an integration smoke test, not a benchmark or evidence that the private six-query regression improved. Historical aggregate results remain under their original scope in [regression](regression/README.md), [embedding comparison](embeddings/README.md) and the [retrieval pilot](targeted-research-pilot/README.md).

Several dependencies emit upstream deprecation warnings during tests. They do not fail the current checks; upgrades need the same adapter tests.

## First complete knowledge-update-to-answer slice — checked 2026-09-14T14:23:44-04:00

This isolated checkout completes and reviews the first end-to-end slice of the D169 architecture.

### Checked locally

- Added four distinct temporary job services (`job-convert`, `job-prepare`, `job-embed`, `job-import`) under the `ingestion` profile and a host-side `scripts/knowledge-update` launcher that runs them in order, verifies stage manifests, stops before activation on failure and atomically activates the `current` release symlink.
- Added a shared HTTP BGE service (`nora serve bge`) with query/document mode, bounded batch size and per-mode concurrency/backpressure. Tested the endpoint with deterministic encoder doubles via ASGI HTTP (TestClient), including auth rejection, oversized batch rejection and capacity admission.
- Added a BGE HTTP client that splits oversized batches and retries on transient 503s; tested with a recorded request double.
- Split ingestion into four job entrypoints (`nora job convert`, `nora job prepare`, `nora job embed`, `nora job import`) with explicit manifest handoffs.
- Added the operator command `nora knowledge-update` that runs the four jobs, validates the bundle and atomically activates the `current` release symlink. Tested activation, release isolation, rollback through the activation history log and failed-import behavior with a shared in-memory Qdrant double.
- Implemented release pinning so search and read within one answer turn use the same release: the MCP client resolves the active release on the first call and passes it via the `X-Nora-Release` header; Retrieval honors the header per request. Tested via TestClient that a pinned release overrides the active symlink for both `/release`, `/mcp` search and `/mcp` read.
- Added source-level GCS prepared-document publishing and generation-conditional cloud pointer activation/rollback. Retrieval reads the authoritative `gs://bucket/object` pointer to discover the active manifest and documents. Added `FakeGCSClient` for local verification and tests covering publish, conditional pointer writes, rollback, cloud pointer reads, MCP search/read through the pointer and document reads by generation. Real bucket creation, credentials and cloud upload are not exercised.
- Updated service inventory, ingestion workflow, setup commands, architecture diagram labels and this validation page.
- Full backend checks passed from this checkout with `PYTHONPATH=src` so the sibling venv loaded the current source rather than its stale editable install: ruff lint/format, 100 Python tests, shell syntax, link check, diagram structure and release manifest check.

### Acceptance scripts

- `scripts/acceptance_atlas.py` passed: Atlas ships October 12, 2026; a failed update to October 19 leaves the old answer usable; retry activates October 19; rollback returns October 12. Uses the existing application graph with a `DeterministicModelDouble` and a query-sensitive `DeterministicEncoderDouble`; no real BGE or inference provider call. Latencies and availability are recorded without an invented SLO.
- `scripts/bge_real_smoke.py` provides a real-process TCP smoke test for the shared BGE service, now using a query-sensitive deterministic double to assert that the HTTP `query` flag reaches the encoder. In this sandbox it exits with code 2 because loopback socket bind returns `EPERM`; the exact script is provided for a parent escalation run outside the sandbox.
- `scripts/verify_conversion_image.py` creates a synthetic DOCX, runs the `job-convert` container and verifies the real Docling dependency produces the expected Markdown. Passed outside the sandbox; pip check in the conversion image reported no broken requirements.
- `scripts/docker_acceptance.sh` builds the backend and conversion images, starts only `qdrant`, a deterministic-double BGE service and `retrieval` on a checked free loopback port, runs the actual four-job launcher, verifies the live MCP boundary through the real agent graph, exercises rollback and cleans up only its own project resources. Passed outside the sandbox on macOS: Atlas October 12 active, a failed bad-document update leaves it active, October 19 becomes active, rollback returns October 12, source checksums are preserved, **real MCP search/read release pin keeps October 19 accessible while active is October 12**, and the slow BGE double proves query admission during in-flight document work. The pin test uses `scripts/verify_release_pin.py` to capture the October 19 release identity and document ID while that release is active, then after rollback reads the same document with the captured pin, searches again with the same pin, and confirms an unpinned request sees October 12.

### Not exercised

- Docker Compose runtime integration for the four-job/BGE/activation slice was exercised end-to-end on macOS with deterministic doubles; the previously passed ARM Linux five-service trial remains evidence for that stack.
- Real GCS bucket creation, credentials and upload are not exercised; local verification uses the `FakeGCSClient` double.

## Historical answer-quality investigation — 2026-10-06

The following entries are preserved from the earlier evaluation index. Their dated
rollout/local states are historical; current source work is tracked in the roadmap.

The single-assistant candidate has bounded direct/gateway, UUID continuity, restart and Codex/OpenClaw conversational evidence in [deployment status](../setup/private-deployment/STATUS.md). Those passes establish the exercised client paths, not representative answer quality. The October 6 preparation answer passed its dated acceptance check, but a later exact-question repeat omitted requested preservation fields. The eight-case quality pilot recorded four passes after correcting four cloud-judge false positives; source freshness, source selection, answer coverage and generation completeness need improvement. These development questions and an uncalibrated model-assisted review do not estimate production accuracy. Owner review remains pending. See [execution progress](../Plan.md#execution-progress). Repeat affected client checks after interface changes, and retain passing historical evidence when behavior is unchanged. Repeated benchmarks and clean-server restoration remain later work in [the roadmap](../Plan.md).

The focused completion/shared-repair/owning-guide correction is implemented locally on October 6: 44 service/selector tests passed, with existing retrieval and logical model-call budgets. This is fixture verification; rollout and repeated live Q2/P4/follow-up acceptance remain pending. See the current [execution progress](../Plan.md#execution-progress).

The subsequent October 6 Coordination-only rollout failed the four-turn quality sample: Q2a/follow-up returned 503; Q2b passed at 83 words and P4 at 99 words. Empty repair generations hit the existing token cap and were rejected; untitled owning-passage identification and model-configuration synonyms need correction. This quality delta remains unaccepted and unpublished. See [deployment evidence](../setup/private-deployment/STATUS.md#focused-quality-correction-rollout-acceptance-failed--2026-10-06).

A subsequent local-only refinement recognizes distinctive untitled preservation contracts without treating broader ingestion headings as the owning guide, requests a returned-ID read for missing attribution/fields, and accepts pinned revision/dimensions/normalization with vectors. 56 focused service/selector tests passed; this refinement is not deployed or accepted through inference. See [current execution progress](../Plan.md#execution-progress).


Quality refinement rollout (2026-10-06): Coordination image `quality-refinement-20261006` / `sha256:920485192ed9cd35fc49b745458793055203c1271b3f188d4a4315b58fb7b5a4` is healthy; existing history/corpus/other services and limits retained. Three preparation turns produced one pass (78/100 words) and two HTTP 503 failures. Failed-turn checks exposed substantive-content synonym rejection and a follow-up repair missing deterministic/no-rewrite and explicit source identity. Quality remains unaccepted; publication and primary synchronization remain pending. No extra trials; prior passing storage comparison retained. Canonical Operations Guidance contains the dated receipt/report reference.


Local preparation follow-up correction (2026-10-06): 67 focused tests and saved failed-draft replay pass. Supported substantive-content/boilerplate-aside wording is accepted; related restatement guidance retains all six facts. Genuine omissions remain rejected. This correction is undeployed and unpublished; running image 92048519 remains healthy but unaccepted. Real-model follow-up compliance and publication/primary synchronization remain pending. See canonical Operations Guidance for the dated result.


Preparation follow-up rollout (2026-10-06): Coordination image `preparation-followup-20261006` / `sha256:ffed46272d5e0798a6308410c8e7cc8f9dcdc29f7fb22346a8da146ecb02684f` is healthy; history/corpus/other services/settings retained. Both fresh Q2 calls failed with HTTP 503; follow-up returned all six facts/attribution at 87/100 words with an unsupported exhaustive opening. Initial first generation exhausted its token limit before repair. Second failure remains undiagnosed after a latest-turn diagnostic mistakenly read the successful follow-up; that boundary deviation is recorded in canonical Operations Guidance. Repeated preparation quality remains unaccepted; no publication or primary sync occurred.


Isolated GPT-OSS:20b pilot (2026-10-06) stopped on its first failed preparation turn. Three searches exhausted retrieval before an owning-guide read; draft/source attribution were deficient and the repair returned empty with a normal stop. No production route change; remaining turns not run. Four distinct provider responses reported 18,949 prompt / 508 generated tokens, 10.291 seconds; billing unmeasured. Candidate quality is unaccepted. See current execution progress and canonical Operations Guidance for the private result reference.

## Documentation alignment — 2026-10-25

This pass aligns the design narrative, component names and diagrams before
application changes. It refreshes 26 existing Markdown guides and records this
validation separately. Earlier results above retain their original scope.

- Changed 13 HTML/GIF pairs, including new model-routing and judge-registry
  views; the public catalog contains 16 pairs.
- Headless Chromium rendered the changed views at 1440 × 900 and 1920 × 1080.
  Final checks found no page errors, clipped node text or desktop page overflow.
  Representative screenshots, interactions and GIF frames were inspected.
- Independent documentation review and diagram review passed after fixing
  stale section anchors, an obscured edge label and a color-key mismatch.
- `make linkcheck`: 53 public documents and 529 local links/assets/anchors.
  External URLs were counted, not fetched by this command.
- `make diagrams`: 16 HTML/GIF pairs, no Mermaid blocks.
- `make release-check`: 203 allowlisted source files checked.
- `git diff --check`: passed.

The local Atlas commands, historical results and dated deployment records are
preserved. This pass does not establish new application behavior, an external
review run or a deployment. No commit, push or publication was performed.


## Architect and Technical Writer follow-up — 2026-10-25

Two independent native Codex review roles covered all 53 public documents and
16 diagram pairs. The integration pass merged 19 findings, then corrected the
owning guides and six HTML/GIF pairs. The architecture now explains finite
context, retained knowledge, coordinator responsibilities and decision trade-offs.
Setup uses one Docker project and documents its real prerequisites. Reference
fields and historical diagram captions were corrected; repeated generic diagram
embeds were replaced with links to their owning view.

Both final scoped cross-reviews passed. Fresh headless renders at 1440 × 900
and 1920 × 1080 were inspected; the changed views had no page errors or measured
node-text overflow. Matching GIFs were regenerated from their HTML and decoded
as 20-frame outputs. Source checks passed: 53 public documents, 567 local
links/assets/anchors, 16 diagram pairs and 203 public source files. Whitespace
checks passed. Historical result bodies and the private deployment records were
preserved.

This follow-up validates documentation, references and rendered output. It does
not execute a fresh installation, change application code or running services,
publish the public repository or deploy the website. The documented host-only
knowledge updater still needs its tokenizer/preparation source correction;
the Docker procedure is the maintained installation route. Owner acceptance
remains pending.

## Documentation consolidation — 2026-10-25

Product guides and diagrams were moved under `docs/`, with local links and both
publication inventories rebased. Standard root entry points remain. Executable
setup helpers keep their original paths; application source and example data
retain their task-start bytes. All 32 HTML/GIF assets and both moved license
files are byte-identical, so relocation required no diagram regeneration.

Current instruction pointers and the Career evaluation-plan links follow the
new documentation. The private knowledge-refresh helper uses optional physical
source aliases while retaining its ten existing logical source names, archive
keys and state identities. No refresh main invocation, ingestion or active-state
change was performed.

Validation passed: link/diagram/source-manifest and whitespace checks; eight
release tests; 19 focused offline refresh tests; Ruff for the compatibility
adapter; and an offline wheel build containing the exact retained font notice.

The attempted full application test suite cannot collect because the existing
`src/nora/coordination.py` has an indentation error at line 113. Its hash matches
the consolidation's initial snapshot; that unrelated source issue was not
changed. Packaging checks establish the moved license/reference boundary rather
than application acceptance. Owner review, public publication and website
updates remain separate steps.
