"""Tests for the manual ingestion job pipeline, release activation and rollback."""

import json
import re
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from doubles import DeterministicEncoderDouble as DeterministicEncoder
from qdrant_client import QdrantClient

from nora.config import Settings
from nora.documents import LocalDocumentStore
from nora.jobs import (
    activate,
    activate_cloud,
    active_release,
    knowledge_update,
    rollback_cloud,
    run_convert,
    run_embed,
    run_import_verify,
    run_prepare,
)
from nora.retrieval import RetrievalService, create_app


@pytest.fixture
def encoder():
    return DeterministicEncoder()


@pytest.fixture
def qdrant():
    client = QdrantClient(":memory:")
    yield client


@pytest.fixture(autouse=True)
def patch_qdrant_connect(qdrant, monkeypatch):
    """One shared in-memory Qdrant per test; ingestion jobs must not close it."""

    class _NoCloseWrapper:
        def __init__(self, client):
            self._client = client

        def __getattr__(self, name):
            if name == "close":
                raise AttributeError(name)
            return getattr(self._client, name)

        def close(self):
            pass

    monkeypatch.setattr(
        "nora.jobs.connect",
        lambda settings, **kwargs: _NoCloseWrapper(qdrant),
    )


def make_source(tmp_path, name, content: str) -> Path:
    source = tmp_path / name
    source.mkdir(parents=True)
    (source / "doc.md").write_text(content, encoding="utf-8")
    return source


@pytest.mark.parametrize(
    "names", [("report.md", "report.txt"), ("team/report.md", "team__report.md")]
)
def test_conversion_preserves_sources_with_colliding_output_names(tmp_path, encoder, names):
    source = tmp_path / "source"
    contents = ["# Atlas\nRelease requires a load test.\n", "# Cedar\nSupport is 24x7.\n"]
    for name, content in zip(names, contents):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    extracted = tmp_path / "extracted"
    manifest = run_convert(source, extracted)
    paths = [record["converted"] for record in manifest["reports"]]
    assert len(set(paths)) == 2
    assert {(extracted / path).read_text() for path in paths} == set(contents)
    # Identities must not depend on the absolute staging directory or run order.
    repeat = run_convert(source, tmp_path / "repeat")
    assert repeat["reports"] == manifest["reports"]
    prepared = tmp_path / "prepared"
    assert run_prepare(extracted, prepared, encoder.tokenizer)["documents"] == 2
    assert {path.read_text() for path in (prepared / "docs").glob("*.txt")} == set(contents)
    assert [(source / name).read_text() for name in names] == contents


def test_conversion_cli_fails_and_records_partial_failure(tmp_path, capsys):
    from nora.cli import main

    source = make_source(tmp_path, "source", "# Atlas\nA readable source.\n")
    (source / "broken.txt").write_bytes(b"\xff\xfe")
    extracted = tmp_path / "extracted"
    assert main(["job", "convert", str(source), str(extracted)]) == 2
    assert "Conversion failed" in capsys.readouterr().err
    report = json.loads((extracted / "manifest.json").read_text())
    assert any(row.get("failed") and row["source"] == "broken.txt" for row in report["reports"])
    assert any(row.get("converted") and row["source"] == "doc.md" for row in report["reports"])


def test_prepare_rejects_legacy_partial_conversion_manifest(tmp_path, encoder):
    source = make_source(tmp_path, "source", "# Atlas\nA readable source.\n")
    extracted = tmp_path / "extracted"
    manifest = run_convert(source, extracted)
    manifest["reports"].append({"source": "broken.pdf", "failed": True, "error": "bad PDF"})
    (extracted / "manifest.json").write_text(json.dumps(manifest))
    release = tmp_path / "release"
    with pytest.raises(ValueError, match="failed"):
        run_prepare(extracted, release, encoder.tokenizer)
    assert not release.exists()


@pytest.mark.parametrize("damage", ["missing_file", "duplicate_target"])
def test_prepare_rejects_incomplete_or_aliased_conversion_outputs(tmp_path, encoder, damage):
    source = make_source(tmp_path, "source", "# Atlas\nA readable source.\n")
    (source / "second.md").write_text("# Cedar\nAnother readable source.\n")
    extracted = tmp_path / "extracted"
    manifest = run_convert(source, extracted)
    if damage == "missing_file":
        (extracted / manifest["reports"][0]["converted"]).unlink()
    else:
        manifest["reports"][1]["converted"] = manifest["reports"][0]["converted"]
    (extracted / "manifest.json").write_text(json.dumps(manifest))
    release = tmp_path / "release"
    with pytest.raises(ValueError, match="[Cc]onverted"):
        run_prepare(extracted, release, encoder.tokenizer)
    assert not release.exists()


def test_all_failed_conversion_retains_diagnostic_manifest(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "broken.txt").write_bytes(b"\xff\xfe")
    extracted = tmp_path / "extracted"
    with pytest.raises(ValueError):
        run_convert(source, extracted)
    manifest = json.loads((extracted / "manifest.json").read_text())
    assert manifest["reports"][0]["failed"]


def test_failed_conversion_preserves_active_release_and_index(tmp_path, encoder, qdrant):
    source = make_source(tmp_path, "source", "# Atlas\nA readable source.\n")
    releases = tmp_path / "releases"
    first = knowledge_update(source, releases, Settings(), encoder)
    history = (releases / ".history").read_bytes()
    collections = {item.name for item in qdrant.get_collections().collections}
    (source / "broken.txt").write_bytes(b"\xff\xfe")
    with pytest.raises(ValueError, match="Conversion failed"):
        knowledge_update(source, releases, Settings(), encoder)
    assert active_release(releases) == Path(first["release"])
    assert (releases / ".history").read_bytes() == history
    assert {item.name for item in qdrant.get_collections().collections} == collections
    assert len(list(releases.glob("*/prepared"))) == 1


def test_knowledge_update_cli_uses_local_tokenizer_and_http_embeddings(
    tmp_path, monkeypatch, encoder, qdrant, capsys
):
    from nora.bge_client import BGEClient
    from nora.cli import main
    from nora.embedding import BGEEncoder

    settings = Settings()
    monkeypatch.setattr(Settings, "from_env", lambda: settings)
    monkeypatch.setenv("NORA_BGE_TOKEN", "test-token")
    monkeypatch.delenv("NORA_BGE_TOKEN_FILE", raising=False)
    monkeypatch.setattr(BGEEncoder, "tokenizer", property(lambda self: encoder.tokenizer))

    def no_local_inference(self):
        pytest.fail("Host ingestion must not initialize local model weights")

    def remote_encode(self, texts, query):
        assert self.url == settings.bge_url.rstrip("/")
        assert query is False
        return encoder.encode(texts)

    monkeypatch.setattr(BGEEncoder, "initialize", no_local_inference)
    monkeypatch.setattr(BGEClient, "_request", remote_encode)
    source = make_source(tmp_path, "source", "# Atlas\nRelease requires a load test.\n")
    releases = tmp_path / "releases"
    assert main(["knowledge-update", str(source), str(releases), "--collection", "cli-test"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["activated"]
    assert active_release(releases) == Path(result["release"])
    release = Path(result["release"])
    assert json.loads((release / "job-import.json").read_text())["verified"]["verified"]
    assert qdrant.count("cli-test").count > 0
    assert [p.read_text() for p in (release / "docs").glob("*.txt")] == [
        "# Atlas\nRelease requires a load test.\n"
    ]


def test_knowledge_update_cli_requires_cache_before_creating_release(tmp_path, monkeypatch, qdrant):
    from nora.cli import main

    settings = Settings(model_path=str(tmp_path / "missing-model-cache"))
    monkeypatch.setattr(Settings, "from_env", lambda: settings)
    monkeypatch.setenv("NORA_BGE_TOKEN", "test-token")
    monkeypatch.delenv("NORA_BGE_TOKEN_FILE", raising=False)
    source = make_source(tmp_path, "source", "# Atlas\nA readable source.\n")
    releases = tmp_path / "releases"
    assert main(["knowledge-update", str(source), str(releases)]) == 2
    assert not releases.exists()
    assert not qdrant.get_collections().collections


def test_stage_handoffs_require_completed_previous_stages(tmp_path, encoder):
    release = tmp_path / "release"
    with pytest.raises(ValueError, match="Prepare stage did not complete"):
        run_embed(release, encoder)
    with pytest.raises(ValueError, match="Embed stage did not complete"):
        run_import_verify(release, Settings())


def test_knowledge_update_creates_release_activates_and_searches(tmp_path, encoder, qdrant):
    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    releases = tmp_path / "releases"
    result = knowledge_update(source, releases, Settings(), encoder)
    assert result["activated"]
    assert (Path(result["release"]) / "job-import.json").exists()
    assert active_release(releases) == Path(result["release"]).resolve()

    # Retrieval reads the active release for both documents and the index.
    active = active_release(releases)
    # Re-import is idempotent for the same point set in the same collection.
    from nora.jobs import run_import_verify as _import

    _import(active, Settings())
    service = RetrievalService(
        qdrant,
        encoder,
        LocalDocumentStore(active / "docs"),
        collection=result["collection"],
        data_dir=active,
    )
    hits = service.search("Atlas ship date", 5)["results"]
    assert any("October 12" in hit["text"] for hit in hits)


def test_failed_import_leaves_active_release_unchanged(tmp_path, encoder, qdrant, monkeypatch):
    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    releases = tmp_path / "releases"
    knowledge_update(source, releases, Settings(), encoder)
    first_release = active_release(releases)

    # Break Qdrant connectivity for the second run.
    def broken_connect(settings, **kwargs):
        raise RuntimeError("Qdrant unavailable")

    monkeypatch.setattr("nora.jobs.connect", broken_connect)
    source2 = make_source(tmp_path, "source2", "# Cedar\nCedar support is 24x7.\n")
    with pytest.raises(RuntimeError, match="Qdrant unavailable"):
        knowledge_update(source2, releases, Settings(), encoder)
    assert active_release(releases) == first_release


def test_activation_rollback_switches_releases(tmp_path, encoder, qdrant):
    settings = Settings()
    releases = tmp_path / "releases"
    releases.mkdir()

    source_a = make_source(tmp_path, "source_a", "# Atlas\nAtlas ships on October 12, 2026.\n")
    source_b = make_source(tmp_path, "source_b", "# Cedar\nCedar support is 24x7.\n")

    res_a = knowledge_update(source_a, releases, settings, encoder)
    res_b = knowledge_update(source_b, releases, settings, encoder)

    active_a = active_release(releases)
    assert active_a == Path(res_b["release"]).resolve()

    # Rollback to the previous release atomically.
    activate(releases, Path(res_a["release"]))
    assert active_release(releases) == Path(res_a["release"]).resolve()

    # Import the rolled-back release and search it.
    from nora.jobs import run_import_verify as _import

    _import(active_release(releases), settings)
    service = RetrievalService(
        qdrant,
        encoder,
        LocalDocumentStore(active_release(releases) / "docs"),
        collection=res_a["collection"],
        data_dir=active_release(releases),
    )
    hits = service.search("Atlas ship date", 5)["results"]
    assert any("October 12" in hit["text"] for hit in hits)


class _RetrievalKnowledge:
    """Adapter that exposes a RetrievalService as the Knowledge client contract."""

    def __init__(self, service):
        self.service = service

    @asynccontextmanager
    async def pinned(self):
        yield self

    async def call(self, name: str, arguments: dict) -> dict:
        if name == "search":
            return self.service.search(arguments["query"], arguments.get("limit", 5))
        if name == "read":
            return self.service.read(
                arguments["doc_id"], arguments.get("offset", 0), arguments.get("limit", 8000)
            )
        raise ValueError(f"Unknown operation {name}")

    async def health(self) -> dict:
        return {**self.service.health(), "ready": True}


def test_knowledge_assistant_answers_from_new_release(tmp_path, encoder, qdrant):
    """The existing Deep Agent uses the newly ingested release through the retrieval boundary."""
    from langgraph.checkpoint.memory import InMemorySaver

    from nora.agent import create_graph
    from nora.config import Settings

    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    releases = tmp_path / "releases"
    result = knowledge_update(source, releases, Settings(), encoder)
    active = active_release(releases)

    service = RetrievalService(
        qdrant,
        encoder,
        LocalDocumentStore(active / "docs"),
        collection=result["collection"],
        data_dir=active,
    )
    from tests.test_services import Model

    model = Model()
    graph = create_graph(model, _RetrievalKnowledge(service), InMemorySaver(), Settings())
    output = __import__("asyncio").run(
        graph.ainvoke(
            {
                "messages": [
                    __import__("langchain_core.messages", fromlist=["HumanMessage"]).HumanMessage(
                        content="When does Atlas ship?"
                    )
                ]
            },
            {"configurable": {"thread_id": "test-thread"}},
        )
    )
    answer = output["messages"][-1].content
    assert answer
    assert any(
        "search_knowledge" in str(getattr(m, "tool_calls", []))
        for messages in model.observed
        for m in messages
    )


def test_rollback_uses_activation_history(tmp_path, encoder, qdrant):
    settings = Settings()
    releases = tmp_path / "releases"
    releases.mkdir()
    source_a = make_source(tmp_path, "source_a", "# Atlas\nAtlas ships on October 12, 2026.\n")
    source_b = make_source(tmp_path, "source_b", "# Cedar\nCedar support is 24x7.\n")
    res_a = knowledge_update(source_a, releases, settings, encoder)
    res_b = knowledge_update(source_b, releases, settings, encoder)
    assert active_release(releases) == Path(res_b["release"]).resolve()

    from nora.jobs import rollback

    rollback(releases)
    assert active_release(releases) == Path(res_a["release"]).resolve()


def test_activate_requires_import_and_collection(tmp_path, encoder, qdrant):
    from nora.jobs import activate

    releases = tmp_path / "releases"
    releases.mkdir()
    bad_release = tmp_path / "bad"
    bad_release.mkdir()
    with pytest.raises(ValueError, match="Release has not passed import/verify"):
        activate(releases, bad_release)
    (bad_release / "job-import.json").write_text("{}")
    (bad_release / "coverage.json").write_text('{"phase": "embedded"}')
    with pytest.raises(ValueError, match="Qdrant collection"):
        activate(releases, bad_release)


def test_gcs_publish_and_activation_pointer(tmp_path, encoder, qdrant):
    from fake_gcs import FakeGCSClient

    from nora.documents import GCSDocumentStore, publish_release
    from nora.jobs import activate

    settings = Settings()
    releases = tmp_path / "releases"
    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    result = knowledge_update(source, releases, settings, encoder)
    release_dir = Path(result["release"])

    client = FakeGCSClient()
    manifest = publish_release(release_dir, "nora-prepared-test", "dev", client)
    assert manifest["bucket"] == "nora-prepared-test"
    assert manifest["collection"] == result["collection"]
    assert "manifest_object" in manifest

    active_pointer = tmp_path / "active-gcs-manifest.json"
    activate(releases, release_dir, gcs_manifest_path=active_pointer, gcs_client=client)
    assert active_pointer.exists()

    store = GCSDocumentStore(active_pointer, client=client)
    doc_id = next(iter(manifest["documents"]))
    text = store.read(doc_id)
    assert "October 12" in text


def test_release_pin_header_overrides_current_symlink(tmp_path, encoder, qdrant):
    from fastapi.testclient import TestClient

    settings = Settings(
        releases_root=tmp_path / "releases", data_dir=tmp_path / "releases" / "current"
    )
    source_a = make_source(tmp_path, "source_a", "# Atlas\nAtlas ships on October 12, 2026.\n")
    source_b = make_source(tmp_path, "source_b", "# Atlas\nAtlas ships on October 19, 2026.\n")
    res_a = knowledge_update(source_a, settings.releases_root, settings, encoder)
    knowledge_update(source_b, settings.releases_root, settings, encoder)

    # Build a retrieval service over the active (B) release.
    active = active_release(settings.releases_root)
    service = RetrievalService(
        qdrant,
        encoder,
        LocalDocumentStore(active / "docs"),
        collection=settings.collection,
        data_dir=active,
        settings=settings,
    )
    app = create_app(settings, service, token="test")
    with TestClient(app, base_url="http://localhost:8001") as client:
        headers = {
            "Authorization": "Bearer test",
            "X-Nora-Release": str(res_a["release"]),
        }
        response = client.get("/release", headers=headers)
        assert response.status_code == 200
        assert response.json()["release"] == str(res_a["release"])


@pytest.mark.parametrize("pin_available", [True, False])
def test_search_and_read_across_release_change(tmp_path, encoder, qdrant, pin_available):
    from fastapi.testclient import TestClient

    releases = tmp_path / "releases"
    settings = Settings(releases_root=releases, data_dir=releases / "current")
    source_a = make_source(tmp_path, "source_a", "# Atlas\nAtlas ships on October 12, 2026.\n")
    # Keep the same document ID readable in B so a silent fallback would succeed.
    source_b = make_source(tmp_path, "source_b", "# Atlas\nAtlas ships on October 12, 2026.\n")
    (source_b / "cedar.md").write_text("# Cedar\nCedar support is 24x7.\n")
    res_a = knowledge_update(source_a, releases, settings, encoder)

    service = RetrievalService(
        qdrant,
        encoder,
        None,
        collection=settings.collection,
        data_dir=settings.data_dir,
        settings=settings,
    )
    app = create_app(settings, service, token="test")
    with TestClient(app, base_url="http://localhost:8001") as client:
        headers = {
            "Authorization": "Bearer test",
            "Accept": "application/json, text/event-stream",
            "X-Nora-Release": str(res_a["release"]),
        }

        def rpc(method, params):
            response = client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                headers=headers,
            )
            assert response.status_code == 200, response.text
            return response.json()["result"]

        initialized = rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        )
        headers["MCP-Protocol-Version"] = initialized["protocolVersion"]
        found = rpc("tools/call", {"name": "search", "arguments": {"query": "Atlas ship date"}})
        results = found.get("structuredContent", json.loads(found["content"][0]["text"]))["results"]
        assert any("October 12" in hit["text"] for hit in results)
        doc_id = results[0]["doc_id"]
        res_b = knowledge_update(source_b, releases, settings, encoder)
        if not pin_available:
            (Path(res_a["release"]) / "job-import.json").unlink()
        read_args = {"name": "read", "arguments": {"doc_id": doc_id, "limit": 200}}
        read = rpc("tools/call", read_args)
        if pin_available:
            assert client.get("/release", headers=headers).json()["release"] == res_a["release"]
            assert "October 12" in json.loads(read["content"][0]["text"])["text"]
        else:
            assert read["isError"] is True
            assert "structuredContent" not in read

        del headers["X-Nora-Release"]
        assert client.get("/release", headers=headers).json()["release"] == res_b["release"]
        active_read = rpc("tools/call", read_args)
        assert "October 12" in json.loads(active_read["content"][0]["text"])["text"]


def test_concurrent_activations_leave_one_valid_current(tmp_path, encoder, qdrant):
    """Concurrent activations are serialized by the atomic rename; history records both."""
    import threading

    settings = Settings()
    releases = tmp_path / "releases"
    releases.mkdir()
    source_a = make_source(tmp_path, "source_a", "# Atlas\nAtlas ships on October 12, 2026.\n")
    source_b = make_source(tmp_path, "source_b", "# Atlas\nAtlas ships on October 19, 2026.\n")
    res_a = knowledge_update(source_a, releases, settings, encoder)
    res_b = knowledge_update(source_b, releases, settings, encoder)
    release_a = Path(res_a["release"])
    release_b = Path(res_b["release"])

    results = []

    def activate_release(release_dir):
        try:
            results.append(activate(releases, release_dir))
        except Exception as error:
            results.append(error)

    threads = [
        threading.Thread(target=activate_release, args=(release_a,)),
        threading.Thread(target=activate_release, args=(release_b,)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    currents = [r.resolve() for r in results if isinstance(r, Path)]
    assert len(currents) == 2
    # Both threads reported success; the filesystem symlink is the last atomic rename.
    current = active_release(releases)
    assert current in {release_a, release_b}
    history = (releases / ".history").read_text(encoding="utf-8").splitlines()
    assert any(release_a.name in line for line in history)
    assert any(release_b.name in line for line in history)


def test_invalid_release_pin_is_rejected(tmp_path, encoder, qdrant):
    """Only an omitted pin can select the active release."""
    from fastapi.testclient import TestClient

    releases = tmp_path / "releases"
    settings = Settings(releases_root=releases, data_dir=releases / "current")
    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    knowledge_update(source, releases, settings, encoder)

    service = RetrievalService(
        qdrant,
        encoder,
        None,
        collection=settings.collection,
        data_dir=settings.data_dir,
        settings=settings,
    )
    app = create_app(settings, service, token="test")
    with TestClient(app, base_url="http://localhost:8001") as client:
        empty = releases / "empty_release"
        empty.mkdir()
        for pin in ("/tmp/outside", str(empty), "", b"\xff"):
            response = client.get(
                "/release",
                headers={"Authorization": "Bearer test", "X-Nora-Release": pin},
            )
            assert response.status_code == 503
            assert response.json() == {"error": "Requested release is unavailable"}

        response = client.get("/release", headers={"Authorization": "Bearer test"})
        assert response.status_code == 200
        assert response.json()["release"] == str(active_release(releases))


def test_cloud_pointer_activation_and_retrieval(tmp_path, encoder, qdrant):
    """Activation writes a GCS pointer; Retrieval reads it to serve documents."""
    from fake_gcs import FakeGCSClient
    from fastapi.testclient import TestClient

    from nora.retrieval import create_app

    settings = Settings(
        releases_root=tmp_path / "releases",
        data_dir=tmp_path / "releases" / "current",
    )
    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    result = knowledge_update(source, settings.releases_root, settings, encoder)
    release_dir = Path(result["release"])

    client = FakeGCSClient()
    pointer = activate_cloud(
        settings.releases_root,
        release_dir,
        "nora-test-bucket",
        "releases",
        "releases/current.json",
        client,
        collection=result["collection"],
    )

    pointer_settings = Settings(
        releases_root=settings.releases_root,
        data_dir=settings.data_dir,
        gcs_pointer="gs://nora-test-bucket/releases/current.json",
    )
    service = RetrievalService(
        qdrant,
        encoder,
        None,
        collection=settings.collection,
        data_dir=settings.data_dir,
        settings=pointer_settings,
        gcs_client=client,
    )
    app = create_app(pointer_settings, service, token="test")
    with TestClient(app, base_url="http://localhost:8001") as client_test:
        release_info = client_test.get("/release", headers={"Authorization": "Bearer test"}).json()
        assert release_info["release"] == pointer["active_manifest"]["object"] + "#" + str(
            pointer["active_manifest"]["generation"]
        )

        headers = {
            "Authorization": "Bearer test",
            "Accept": "application/json, text/event-stream",
        }

        def rpc(method, params):
            response = client_test.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                headers=headers,
            )
            assert response.status_code == 200, response.text
            return response.json()["result"]

        initialized = rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        )
        headers["MCP-Protocol-Version"] = initialized["protocolVersion"]
        found = rpc("tools/call", {"name": "search", "arguments": {"query": "Atlas ship date"}})
        results = found.get("structuredContent", json.loads(found["content"][0]["text"]))["results"]
        assert any("October 12" in hit["text"] for hit in results)
        doc_id = results[0]["doc_id"]
        read = rpc("tools/call", {"name": "read", "arguments": {"doc_id": doc_id, "limit": 200}})
        text = read.get("structuredContent", json.loads(read["content"][0]["text"]))["text"]
        assert "October 12" in text


def test_cloud_release_pin_survives_activation_and_fails_when_unavailable(
    tmp_path, encoder, qdrant
):
    """An unavailable GCS manifest pin must never fall through to the active release."""
    from fake_gcs import FakeGCSClient
    from fastapi.testclient import TestClient

    releases = tmp_path / "releases"
    local_settings = Settings(releases_root=releases, data_dir=releases / "current")
    source_a = make_source(tmp_path, "source_a", "# Atlas\nAtlas ships on October 12, 2026.\n")
    source_b = make_source(tmp_path, "source_b", "# Atlas\nAtlas ships on October 12, 2026.\n")
    (source_b / "cedar.md").write_text("# Cedar\nCedar support is 24x7.\n")
    res_a = knowledge_update(source_a, releases, local_settings, encoder)
    cloud = FakeGCSClient()
    pointer_a = activate_cloud(
        releases,
        Path(res_a["release"]),
        "nora-test-bucket",
        "releases",
        "releases/current.json",
        cloud,
        collection=res_a["collection"],
    )
    entry_a = pointer_a["active_manifest"]
    pin_a = f"{entry_a['object']}#{entry_a['generation']}"
    settings = Settings(
        releases_root=releases,
        data_dir=releases / "current",
        gcs_pointer="gs://nora-test-bucket/releases/current.json",
    )
    service = RetrievalService(
        qdrant,
        encoder,
        None,
        collection=settings.collection,
        data_dir=settings.data_dir,
        settings=settings,
        gcs_client=cloud,
    )
    with TestClient(
        create_app(settings, service, token="test"), base_url="http://localhost:8001"
    ) as client:
        headers = {
            "Authorization": "Bearer test",
            "Accept": "application/json, text/event-stream",
            "X-Nora-Release": pin_a,
        }

        def rpc(method, params):
            response = client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                headers=headers,
            )
            assert response.status_code == 200, response.text
            return response.json()["result"]

        initialized = rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        )
        headers["MCP-Protocol-Version"] = initialized["protocolVersion"]
        found = rpc("tools/call", {"name": "search", "arguments": {"query": "Atlas ship date"}})
        doc_id = json.loads(found["content"][0]["text"])["results"][0]["doc_id"]
        res_b = knowledge_update(source_b, releases, local_settings, encoder)
        pointer_b = activate_cloud(
            releases,
            Path(res_b["release"]),
            "nora-test-bucket",
            "releases",
            "releases/current.json",
            cloud,
            collection=res_b["collection"],
        )
        read_args = {"name": "read", "arguments": {"doc_id": doc_id, "limit": 200}}
        assert client.get("/release", headers=headers).json()["release"] == pin_a
        assert (
            "October 12" in json.loads(rpc("tools/call", read_args)["content"][0]["text"])["text"]
        )

        # Remove only A's generation; B retains the same document and could hide a fallback.
        del cloud._buckets["nora-test-bucket"][entry_a["object"]][entry_a["generation"]]
        assert client.get("/release", headers=headers).status_code == 503
        assert rpc("tools/call", read_args)["isError"] is True
        headers["X-Nora-Release"] = "outside-prefix/manifest.json#1"
        assert client.get("/release", headers=headers).status_code == 503
        assert rpc("tools/call", read_args)["isError"] is True
        del headers["X-Nora-Release"]
        entry_b = pointer_b["active_manifest"]
        assert client.get("/release", headers=headers).json()["release"] == (
            f"{entry_b['object']}#{entry_b['generation']}"
        )
        assert (
            "October 12" in json.loads(rpc("tools/call", read_args)["content"][0]["text"])["text"]
        )


def test_cloud_pointer_rollback(tmp_path, encoder, qdrant):
    """Rollback rewinds the authoritative cloud pointer to the previous manifest."""
    from fake_gcs import FakeGCSClient

    settings = Settings(
        releases_root=tmp_path / "releases",
        data_dir=tmp_path / "releases" / "current",
    )
    source_a = make_source(tmp_path, "source_a", "# Atlas\nAtlas ships on October 12, 2026.\n")
    source_b = make_source(tmp_path, "source_b", "# Cedar\nCedar support is 24x7.\n")
    res_a = knowledge_update(source_a, settings.releases_root, settings, encoder)
    res_b = knowledge_update(source_b, settings.releases_root, settings, encoder)

    client = FakeGCSClient()
    activate_cloud(
        settings.releases_root,
        Path(res_a["release"]),
        "nora-test-bucket",
        "releases",
        "releases/current.json",
        client,
        collection=res_a["collection"],
    )
    pointer_b = activate_cloud(
        settings.releases_root,
        Path(res_b["release"]),
        "nora-test-bucket",
        "releases",
        "releases/current.json",
        client,
        collection=res_b["collection"],
    )

    rolled = rollback_cloud(settings.releases_root, "nora-test-bucket", "current.json", client)
    assert rolled["active_manifest"]["object"] != pointer_b["active_manifest"]["object"]
    assert rolled["active_manifest"]["object"].endswith("/manifest.json")


def test_cloud_pointer_conditional_write_rejects_stale_generation(tmp_path, encoder, qdrant):
    """A conditional cloud pointer write fails when the expected generation is stale."""
    from fake_gcs import FakeGCSClient

    from nora.documents import publish_release, write_cloud_pointer

    settings = Settings(
        releases_root=tmp_path / "releases",
    )
    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    result = knowledge_update(source, settings.releases_root, settings, encoder)
    release_dir = Path(result["release"])

    client = FakeGCSClient()
    manifest = publish_release(release_dir, "nora-test-bucket", "releases", client)
    write_cloud_pointer("nora-test-bucket", "current.json", manifest, client, expected_generation=0)
    with pytest.raises(ValueError, match="Generation precondition failed"):
        write_cloud_pointer(
            "nora-test-bucket", "current.json", manifest, client, expected_generation=0
        )


def test_knowledge_update_gcs_mode_activates_cloud_pointer(tmp_path, encoder, qdrant):
    """When GCS is explicitly configured, knowledge_update publishes and points."""
    from fake_gcs import FakeGCSClient

    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    releases = tmp_path / "releases"
    creds = tmp_path / "publisher-creds.json"
    creds.write_text("{}")

    settings = Settings(
        gcs_pointer="gs://nora-test-bucket/releases/current.json",
        gcs_bucket="nora-test-bucket",
        gcs_prefix="releases",
        gcs_publisher_credentials=creds,
    )
    client = FakeGCSClient()
    result = knowledge_update(source, releases, settings, encoder, gcs_client=client)
    assert result["activated"]
    assert "pointer" in result
    assert (releases / "current").resolve() == Path(result["release"]).resolve()


def test_knowledge_update_gcs_mode_rejects_missing_publisher_credentials(tmp_path, encoder, qdrant):
    """Missing publisher credentials are rejected before any job side effects."""
    from nora.config import ConfigurationError

    source = make_source(tmp_path, "source", "# Atlas\nAtlas ships on October 12, 2026.\n")
    releases = tmp_path / "releases"
    settings = Settings(
        gcs_pointer="gs://nora-test-bucket/releases/current.json",
        gcs_bucket="nora-test-bucket",
        gcs_prefix="releases",
    )
    with pytest.raises(ConfigurationError, match="NORA_GCS_PUBLISHER_CREDENTIALS_FILE"):
        knowledge_update(source, releases, settings, encoder)
    assert not any(releases.iterdir())


def test_rollback_cloud_pointer_rewinds_local_and_authoritative(tmp_path, encoder, qdrant):
    """Cloud rollback restores the previous manifest pointer and local current."""
    from fake_gcs import FakeGCSClient

    from nora.jobs import rollback

    releases = tmp_path / "releases"
    creds = tmp_path / "publisher-creds.json"
    creds.write_text("{}")
    settings = Settings(
        releases_root=releases,
        gcs_pointer="gs://nora-test-bucket/releases/current.json",
        gcs_bucket="nora-test-bucket",
        gcs_prefix="releases",
        gcs_publisher_credentials=creds,
    )
    source_a = make_source(tmp_path, "source_a", "# Atlas\nAtlas ships on October 12, 2026.\n")
    source_b = make_source(tmp_path, "source_b", "# Cedar\nCedar support is 24x7.\n")

    client = FakeGCSClient()
    res_a = knowledge_update(source_a, releases, settings, encoder, gcs_client=client)
    res_b = knowledge_update(source_b, releases, settings, encoder, gcs_client=client)
    assert active_release(releases) == Path(res_b["release"]).resolve()

    rolled = rollback(
        releases,
        gcs_pointer=("nora-test-bucket", "releases/current.json"),
        gcs_client=client,
    )
    assert rolled["active_manifest"]["object"].endswith("/manifest.json")
    assert active_release(releases) == Path(res_a["release"]).resolve()


def test_publisher_gcs_client_rejects_missing_credential_file(tmp_path):
    """The publisher client helper rejects a missing credential file before SDK calls."""
    from nora.config import ConfigurationError, Settings
    from nora.jobs import _publisher_gcs_client

    missing = tmp_path / "missing.json"
    settings = Settings(gcs_publisher_credentials=missing)
    with pytest.raises(ConfigurationError, match="credentials file not found"):
        _publisher_gcs_client(settings)


def check_documented_inventory(bundle, client, expected_output, monkeypatch, capsys):
    guide = Path(__file__).resolve().parents[1] / "docs/workflows/ingestion/README.md"
    section = (
        guide.read_text().split("## Retry after an import timeout\n", 1)[1].split("\n## ", 1)[0]
    )
    command = re.search(
        r"```bash\nPYTHONPATH=src python - /path/to/release-B/prepared <<'PYTHON'\n(.*?)\nPYTHON\n```",
        section,
        re.DOTALL,
    )
    assert command is not None
    assert expected_output in section.splitlines()
    reader = SimpleNamespace(scroll=client.scroll, close=Mock())
    with monkeypatch.context() as patch:
        patch.setattr("nora.indexing.connect", lambda settings: reader)
        patch.setattr(sys, "argv", ["-", str(bundle)])
        exec(compile(command[1], str(guide), "exec"), {})
    assert capsys.readouterr().out == expected_output + "\n"
    reader.close.assert_called_once_with()


@pytest.mark.parametrize(
    ("inventory", "expected_output"),
    [
        ("before-write", "expected=129 stored=128 missing=1 unexpected=0"),
        ("lost-ack", "expected=129 stored=129 missing=0 unexpected=0"),
        ("unexpected-id", "expected=129 stored=129 missing=1 unexpected=1"),
    ],
)
def test_partial_import_retry_and_activation(
    tmp_path, encoder, qdrant, monkeypatch, capsys, inventory, expected_output
):
    from nora.indexing import load_bundle, point_ids

    releases = tmp_path / "releases"
    settings = Settings(releases_root=releases, data_dir=releases / "current")
    source = make_source(tmp_path, "source", "# Atlas\nAtlas approval is pending.\n")
    first = knowledge_update(source, releases, settings, encoder, collection="atlas_a")
    service = RetrievalService(
        qdrant, encoder, settings=settings, collection="atlas_a", data_dir=settings.data_dir
    )

    def assert_atlas_passage(expected):
        hit = service.search("Atlas approval", 1)["results"][0]
        assert expected in hit["text"]
        assert expected in service.read(hit["doc_id"])["text"]

    (source / "doc.md").write_text("# Atlas\nAtlas approval is complete.\n")
    for index in range(128):
        (source / f"note-{index}.md").write_text(f"Independent note {index}.\n")
    extracted = tmp_path / "extracted"
    bundle = releases / "revision-b"
    run_convert(source, extracted)
    run_prepare(extracted, bundle, encoder.tokenizer)
    run_embed(bundle, encoder, qdrant_collection="atlas_b")
    _, rows, _ = load_bundle(bundle)
    expected_ids = [row["chunk_id"] for row in rows]
    assert len(set(expected_ids)) == len(expected_ids) == 129
    upsert = qdrant.upsert
    batch_sizes = []

    def fail_second_batch(collection, *, points, wait):
        batch_sizes.append(len(points))
        if len(batch_sizes) == 2:
            if inventory == "lost-ack":
                upsert(collection, points=points, wait=wait)
            raise TimeoutError("second upsert timed out")
        return upsert(collection, points=points, wait=wait)

    with monkeypatch.context() as patch:
        patch.setattr(qdrant, "upsert", fail_second_batch)
        with pytest.raises(TimeoutError, match="second upsert timed out"):
            run_import_verify(bundle, settings)
    assert batch_sizes == [128, 1]
    stored_ids = set(expected_ids if inventory == "lost-ack" else expected_ids[:128])
    if inventory == "unexpected-id":
        # Insert an unrelated integer point ID into the inactive fixture collection.
        from qdrant_client.models import PointStruct

        record = qdrant.retrieve("atlas_b", [expected_ids[0]], with_vectors=True)[0]
        upsert("atlas_b", points=[PointStruct(id=1, vector=record.vector, payload=record.payload)])
        stored_ids.add("1")
    check_documented_inventory(bundle, qdrant, expected_output, monkeypatch, capsys)
    assert point_ids(qdrant, "atlas_b") == stored_ids
    assert not (bundle / "job-import.json").exists()
    with pytest.raises(ValueError, match="has not passed import/verify"):
        activate(releases, bundle)
    assert active_release(releases) == Path(first["release"])
    assert_atlas_passage("Atlas approval is pending.")

    if inventory != "lost-ack":
        with pytest.raises(ValueError, match="existing points are preserved"):
            run_import_verify(bundle, settings)
        assert point_ids(qdrant, "atlas_b") == stored_ids
        assert not (bundle / "job-import.json").exists()
        assert active_release(releases) == Path(first["release"])
        assert_atlas_passage("Atlas approval is pending.")

        # Reset only the disposable, inactive collection in this in-memory fixture.
        qdrant.delete_collection("atlas_b")
    run_import_verify(bundle, settings)
    assert point_ids(qdrant, "atlas_b") == set(expected_ids)
    receipt = json.loads((bundle / "job-import.json").read_text())
    assert receipt["stage"] == "import-verify"
    assert receipt["collection"] == "atlas_b"
    assert qdrant.count("atlas_b", exact=True).count == 129
    assert_atlas_passage("Atlas approval is pending.")
    activate(releases, bundle)
    assert active_release(releases) == bundle
    assert_atlas_passage("Atlas approval is complete.")
