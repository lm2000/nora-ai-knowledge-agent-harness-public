"""Reproduce a lost upsert acknowledgement against a disposable Qdrant server."""

import argparse
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from doubles import DeterministicEncoderDouble
from qdrant_client.http.exceptions import ResponseHandlingException

from nora.config import Settings
from nora.indexing import connect, import_bundle, load_bundle, point_ids
from nora.jobs import (
    activate,
    knowledge_update,
    run_convert,
    run_embed,
    run_import_verify,
    run_prepare,
)
from nora.retrieval import RetrievalService


@contextmanager
def local_server(binary, root):
    with closing(socket.socket()) as http, closing(socket.socket()) as grpc:
        http.bind(("127.0.0.1", 0))
        grpc.bind(("127.0.0.1", 0))
        port = http.getsockname()[1]
        grpc_port = grpc.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {k: v for k, v in os.environ.items() if not k.startswith("QDRANT__")}
    env.update(
        QDRANT__SERVICE__HOST="127.0.0.1",
        QDRANT__SERVICE__HTTP_PORT=str(port),
        QDRANT__SERVICE__GRPC_PORT=str(grpc_port),
        QDRANT__SERVICE__API_KEY="fixture-only",
    )
    with (root / "server.log").open("w") as log:
        process = subprocess.Popen(
            [binary, "--disable-telemetry"], cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT
        )
        try:
            for _ in range(150):
                if process.poll() is not None:
                    raise RuntimeError((root / "server.log").read_text()[-2000:])
                try:
                    with urlopen(url + "/readyz", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError("Local Qdrant did not become ready")
            yield port, url
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


@contextmanager
def drop_final_response(port):
    acknowledgements = []

    class Handler(BaseHTTPRequestHandler):
        def forward(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=30)) as upstream:
                upstream.request(
                    self.command,
                    self.path,
                    body,
                    {"Content-Type": "application/json", "api-key": "fixture-only"},
                )
                response = upstream.getresponse()
                data = response.read()
                if (
                    self.command == "PUT"
                    and self.path.partition("?")[0] == "/collections/atlas_b/points"
                ):
                    acknowledgements.append(
                        (len(json.loads(body)["points"]), json.loads(data)["result"]["status"])
                    )
                    if len(acknowledgements) == 2:
                        self.connection.shutdown(socket.SHUT_RDWR)
                        self.close_connection = True
                        return
                self.send_response(response.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        do_GET = do_POST = do_PUT = forward

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as proxy:
        thread = threading.Thread(target=proxy.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{proxy.server_port}", acknowledgements
        finally:
            proxy.shutdown()
            thread.join()


def prepare(root, collection, size, encoder):
    source = root / (collection + "-source")
    source.mkdir()
    for index in range(size):
        text = "Atlas approval is complete." if index == 0 else f"Synthetic note {index}."
        (source / f"{index}.md").write_text(text)
    extracted = root / (collection + "-extracted")
    bundle = root / "releases" / collection
    run_convert(source, extracted)
    run_prepare(extracted, bundle, encoder.tokenizer)
    run_embed(bundle, encoder, qdrant_collection=collection)
    return bundle


def verify_retry(root, port, settings, client, encoder):
    source = root / "source-a"
    source.mkdir()
    (source / "atlas.md").write_text("Atlas approval is pending.")
    knowledge_update(source, settings.releases_root, settings, encoder, collection="atlas_a")
    bundle = prepare(root, "atlas_b", 129, encoder)
    _, rows, _ = load_bundle(bundle)
    expected = {row["chunk_id"] for row in rows}
    assert len(expected) == 129
    with drop_final_response(port) as (url, acknowledgements):
        try:
            run_import_verify(bundle, Settings(qdrant_url=url))
        except ResponseHandlingException as error:
            transport_error = type(error.source).__name__
        else:
            raise AssertionError("The client received the final acknowledgement")
    assert acknowledgements == [(128, "completed"), (1, "completed")]
    receipt = bundle / "job-import.json"
    assert not receipt.exists() and point_ids(client, "atlas_b") == expected
    service = RetrievalService(
        client, encoder, settings=settings, collection="atlas_a", data_dir=settings.data_dir
    )

    def assert_served(word):
        hit = service.search("Atlas approval", 1)["results"][0]
        assert word in hit["text"] and word in service.read(hit["doc_id"])["text"]

    assert_served("pending")
    report = run_import_verify(bundle, settings)
    assert json.loads(receipt.read_text()) == report and report["verified"]["verified"]
    assert (
        point_ids(client, "atlas_b") == expected
        and client.count("atlas_b", exact=True).count == 129
    )
    assert_served("pending")
    activate(settings.releases_root, bundle)
    assert_served("complete")
    print(
        json.dumps(
            {
                "acknowledgements": acknowledgements,
                "client_error": transport_error,
                "verified_points": 129,
                "served": ["A", "A", "B"],
            }
        ),
        flush=True,
    )


def benchmark(root, client, encoder):
    guide = Path("docs/workflows/ingestion/README.md").read_text()
    command = re.search(r"<<'PYTHON'\n(.*?)\nPYTHON\n", guide, re.S)[1]
    for size in (1000, 10000):
        bundle = prepare(root, f"n{size}", size, encoder)
        import_bundle(client, bundle.name, bundle)
        for trial in range(1, 4):
            start = time.perf_counter()
            result = subprocess.run(
                ["/usr/bin/time", "-lp", sys.executable, "-", str(bundle)],
                input=command,
                text=True,
                capture_output=True,
                check=True,
            )
            elapsed = time.perf_counter() - start
            assert result.stdout.strip() == f"expected={size} stored={size} missing=0 unexpected=0"
            rss = int(re.search(r"(\d+)\s+maximum resident set size", result.stderr)[1])
            print(
                json.dumps(
                    {
                        "chunks": size,
                        "trial": trial,
                        "seconds": round(elapsed, 3),
                        "peak_client_mib": round(rss / 1048576, 1),
                    }
                ),
                flush=True,
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qdrant", default="qdrant", help="Path to the Qdrant 1.19.1 executable")
    parser.add_argument(
        "--benchmark", action="store_true", help="Also measure the inventory command on macOS"
    )
    args = parser.parse_args()
    binary = shutil.which(args.qdrant)
    if (
        not binary
        or subprocess.check_output([binary, "--version"], text=True).strip() != "qdrant 1.19.1"
    ):
        parser.error("Supply a Qdrant 1.19.1 executable with --qdrant")
    if args.benchmark and sys.platform != "darwin":
        parser.error("--benchmark uses macOS /usr/bin/time -lp")
    if not __debug__:
        parser.error("Run with Python assertions enabled")
    for key in list(os.environ):
        if key.startswith("NORA_"):
            del os.environ[key]
    os.environ["NORA_QDRANT_KEY"] = "fixture-only"
    with TemporaryDirectory() as directory:
        root = Path(directory)
        with local_server(str(Path(binary).resolve()), root) as (port, url):
            os.environ["NORA_QDRANT_URL"] = url
            settings = Settings(
                qdrant_url=url, releases_root=root / "releases", data_dir=root / "releases/current"
            )
            with closing(connect(settings)) as client:
                encoder = DeterministicEncoderDouble()
                verify_retry(root, port, settings, client, encoder)
                if args.benchmark:
                    benchmark(root, client, encoder)


if __name__ == "__main__":
    main()
