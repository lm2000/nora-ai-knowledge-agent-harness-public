# Knowledge base update checklist

[How ingestion works](README.md) · [Job containers](../../setup/containers/ingestion.md) · [Deployment evidence](../../setup/private-deployment/STATUS.md)

Update knowledge deliberately, outside conversations. **Example:** add one revised project decision while keeping the existing corpus, then verify an answer about that decision.

## Which revision can Retrieval use?

Suppose the Atlas release checklist says the load test is pending in revision A and passed in revision B. Both revisions require a rollback rehearsal. To establish which evidence can support an answer, start with the observation you have.

| Observation | What it establishes | What to check next |
| --- | --- | --- |
| Retrieval responds while an update is pending. | The service is reachable. The active release still needs to be identified. | Read back the running release and collection. Reconcile the pending run and writer claim using the installation’s private operating guide before starting another run. |
| The candidate for B has a completed `job-import.json`. | The import job finished for the candidate collection. | Compare its identities and counts with the manifest, then check which release and collection Retrieval actually uses. |
| Running Retrieval resolves to the intended release and collection for B. | The service has selected the candidate. | Search for the changed load-test result and read the returned document. Check its source revision, especially if assembly retained A. |
| The returned passage confirms the load test passed in B. | The revised evidence is available to the answer workflow. | Ask “What still blocks the Atlas release?” The expected answer for B identifies the rollback rehearsal as the remaining blocker. Complete the acceptance checks in step 5. |

## Select the activation procedure

Use the dated [deployment record](../../setup/private-deployment/STATUS.md#configuration-reference--2026-10-21) and the installation's private operating guide to select local-pin or GCS-pointer activation. Verify the effective release, collection, Compose files and backups before a run. Steps below show the local-pin procedure; the [GCS reference](README.md#gcs-publication-reference) owns pointer activation.

![Five steps from backups through adding knowledge and checking answers.](../../architecture/diagrams/ingestion-workflow.gif)

[Local browser version](../../architecture/diagrams/ingestion-workflow.html)

> **Choose the complete release:** additions require assembly with the retained corpus. A full rebuild requires the complete desired source set. Running `knowledge-update` on additions alone creates a release containing only those additions. Assembly adds versions; it does not replace old versions or delete sources.

### 1. Back up and record the current state

- [ ] Record Retrieval's effective release directory, collection and document/point counts; confirm service health and no competing ingestion writer.
- [ ] Take a Qdrant collection backup/snapshot and a PostgreSQL backup using the installation’s database backup tools. Record completion, locations and checksums.
- [ ] Save the matching prepared-document bundle and effective deployment configuration alongside the backup record; full document text is stored outside the databases.
- [ ] Record the complete Compose file set, including all current Coordination repair overlays.
- [ ] Select immutable source versions and save their paths, sizes and checksums in the private run record.

**Expected result:** a recorded starting point and completed database backups with the matching prepared documents/configuration. Keep an immutable base bundle for assembly.

### 2. Prepare the complete release

For additions, run from the repository root in the configured NIS environment with the deployment's BGE settings. Paths below are examples; use fresh directories. Container installations use the corresponding [job containers and mounted paths](../../setup/containers/ingestion.md).

```bash
nora job convert ./selected-sources ./delta/extracted
nora job prepare ./delta/extracted ./delta/prepared
nora job embed ./delta/prepared --collection nora_delta_v2
nora assemble ./retained/prepared ./delta/prepared ./merged/prepared \
  --collection nora_merged_v2
```

**Expected result:** completed conversion/preparation/embedding reports and a self-contained merged bundle with `job-assemble.json`. The retained bundle remains unchanged. Nothing has been imported or activated.

For a full rebuild, run conversion, preparation and embedding against the complete desired source set into a fresh bundle. Skip assembly and substitute that complete bundle in step 3. See [processing and assembly contracts](README.md#add-documents-while-retaining-an-existing-bundle).

### 3. Import and verify

Use the deployment's Qdrant settings and a fresh collection name recorded in the bundle:

```bash
nora job import ./merged/prepared
```

- [ ] Check the completed `job-import.json`, prepared manifests, coverage and checksums.
- [ ] Compare expected document/point identities and counts; confirm the new collection's vector configuration and health.

**Expected result:** the complete new bundle and matching collection are ready. Running Retrieval still uses its old pin.

### 4. Activate Retrieval

- [ ] Prepare an explicit overlay pinning Retrieval to the verified complete release and its matching collection.
- [ ] Compare resolved Compose configuration before execution: retain every current overlay and change only the intended Retrieval release selection.
- [ ] Recreate only Retrieval using the installation's authenticated Compose command with the complete file set and these arguments:

```text
up -d --no-deps --no-build --pull never --force-recreate --wait retrieval
```

**Expected result:** Retrieval's effective release, collection and counts match the verified new bundle. Changing `current` or a GCS pointer does not switch a literal deployment pin. The arguments above are not a standalone command.

### 5. Check answers and finish

- [ ] Read back the active release/collection and counts; check search and one direct document read.
- [ ] Ask a bounded question and same-chat follow-up about the changed sources through the saved gateway. Check browser answer/reload when the browser is part of acceptance.
- [ ] Save actual results and deployment changes in the private run record; keep the backups and prepared-document copy according to the installation’s retention policy.

**Expected result:** the active release and representative answers pass, with the result recorded. If a check fails, leave the run marked incomplete and investigate the failed check. PostgreSQL conversation history is unchanged by ingestion.

## GCS-pointer installations

For an installation that follows the generation-pinned GCS pointer, publish the
complete verified release first, conditionally advance the pointer, then verify
Retrieval's resolved manifest, collection, search and direct read. The
[deployment record](../../setup/private-deployment/STATUS.md) owns the selected
installation mode; the [GCS reference](README.md#gcs-publication-reference)
owns commands and prerequisites.

## Current limitations

Additive assembly retains older content-addressed versions. Replacement/deletion, interrupted-run recovery and concurrent writers remain unverified. For replacement or removal, build a fresh complete desired dataset; a full rebuild does not establish resumability or concurrent-writer safety. Keep historical source dates when interpreting answers.
