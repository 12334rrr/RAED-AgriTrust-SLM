"""Dependency-free research CLI; this is not an agricultural inference service.

Every subcommand here produces evidence about the pipeline, never an agricultural
recommendation. Nothing in this module contacts the network, loads model weights
or writes outside paths the caller names explicitly.
"""

import argparse
import json
import subprocess
from pathlib import Path

from .evidence import record_session, verify_manifest

RETRIEVER_CHOICES = ("bm25", "bm25-bigram", "hybrid", "dense", "hybrid-dense")
NETWORK_RETRIEVERS = ("dense", "hybrid-dense")
EMBEDDER_CHOICES = ("siliconflow",)


def _git_head(root: Path) -> str | None:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                            capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def _build_embedder(args, config: dict):
    """Construct the network embedder named on the command line, or None."""
    if args.embedder is None:
        return None
    if not args.allow_network:
        raise SystemExit(
            f"--embedder {args.embedder} sends corpus text to an external service. "
            "Repeat the command with --allow-network to confirm you accept that."
        )
    if args.embedder not in EMBEDDER_CHOICES:
        raise SystemExit(f"Unknown embedder: {args.embedder}")
    from .providers import ProviderError, SiliconFlowEmbedder, load_env, require_env

    root = args.root.resolve()
    env = load_env(root / ".env")
    try:
        return SiliconFlowEmbedder(
            api_key=require_env(env, "SILICONFLOW_API_KEY"),
            base_url=env.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1"),
            model=env.get("SILICONFLOW_EMBEDDING_MODEL", "BAAI/bge-m3"),
        )
    except ProviderError as error:
        raise SystemExit(str(error))


def _build_retrievers(names: list[str], dataset, config: dict, embedder=None) -> tuple[list, str]:
    from .retrieval import BM25Index, BM25Retriever, DenseRetriever, HybridRetriever, VectorIndex
    from .text import CjkBigramTokenizer

    documents = [(chunk.chunk_id, chunk.text) for chunk in dataset.corpus]
    settings = config.get("retrieval", {})
    candidate_k = int(settings.get("candidate_k", 50))
    rrf_k = int(settings.get("rrf_k", 60))
    chunking = config.get("tokenizer", {})

    unigram = CjkBigramTokenizer(include_unigrams=True)
    bigram = CjkBigramTokenizer(include_unigrams=False)
    tokenizer = bigram if chunking.get("include_unigrams") is False else unigram

    dense = None
    if "dense" in names or "hybrid-dense" in names:
        if embedder is None:
            raise SystemExit(
                "dense retrieval requires --embedder (and --allow-network); "
                "BGE-M3 weights are not downloaded, so there is no local encoder."
            )
        vectors = dict(zip([chunk_id for chunk_id, _ in documents], embedder.encode([t for _, t in documents])))
        dense = DenseRetriever(
            embedder, VectorIndex(vectors), retriever_id=f"dense:{embedder.embedder_id}"
        )

    built = []
    for name in names:
        if name == "bm25":
            built.append(BM25Retriever(BM25Index(documents, tokenizer), retriever_id="bm25"))
        elif name == "bm25-bigram":
            built.append(
                BM25Retriever(BM25Index(documents, bigram), retriever_id="bm25-bigram-only")
            )
        elif name == "hybrid":
            built.append(
                HybridRetriever(
                    [
                        (BM25Retriever(BM25Index(documents, unigram), retriever_id="bm25-u"), 1.0),
                        (BM25Retriever(BM25Index(documents, bigram), retriever_id="bm25-b"), 1.0),
                    ],
                    candidate_k=candidate_k,
                    rrf_k=rrf_k,
                    retriever_id="hybrid-bm25-rrf",
                )
            )
        elif name == "dense":
            built.append(dense)
        elif name == "hybrid-dense":
            built.append(
                HybridRetriever(
                    [
                        (BM25Retriever(BM25Index(documents, tokenizer), retriever_id="bm25"), 1.0),
                        (dense, 1.0),
                    ],
                    candidate_k=candidate_k,
                    rrf_k=rrf_k,
                    retriever_id=f"hybrid-bm25+dense:{embedder.embedder_id}",
                )
            )
        else:
            raise SystemExit(f"Unknown retriever: {name}")
    return built, tokenizer.tokenizer_id


def _run_retrieval_eval(args) -> int:
    from .evaluation import SCOPE_HARNESS, evaluate, load_dataset

    root = args.root.resolve()
    dataset = load_dataset(
        args.corpus, args.queries, args.qrels,
        manifest_path=args.manifest,
    )
    config = {}
    if args.config is not None:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    retrievers, tokenizer_id = _build_retrievers(
        args.retrievers, dataset, config, embedder=_build_embedder(args, config)
    )
    report = evaluate(
        dataset,
        retrievers,
        scope=args.scope,
        k_values=args.k,
        primary_k=args.primary_k,
        config=config,
        tokenizer_id=tokenizer_id,
        generated_at=args.generated_at,
        git_sha=args.git_sha or _git_head(root),
    )
    if args.scope == SCOPE_HARNESS:
        print("NOTE: harness_validation scope - these numbers are a smoke test of the "
              "pipeline and must not be reported as a research result.")
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out is None:
        print(text)
    else:
        destination = Path(args.out)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.write("\n")
        print(f"Wrote {destination}")
    return 0


def _run_sources_check(args) -> int:
    from .sources import summarize_ledger, validate_ledger

    payload = json.loads(Path(args.ledger).read_text(encoding="utf-8"))
    issues = validate_ledger(payload, as_of=args.as_of)
    errors = [issue for issue in issues if issue.severity == "error"]
    warnings = [issue for issue in issues if issue.severity != "error"]
    for issue in issues:
        print(f"[{issue.severity}] {issue.code} ({issue.field}): {issue.message}")
    summary = summarize_ledger(payload)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Checked {len(payload.get('records', []))} source record(s): "
          f"{len(errors)} error(s), {len(warnings)} warning(s)")
    if errors:
        return 1
    if args.strict and warnings:
        return 2
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    record = commands.add_parser("record")
    record.add_argument("--root", type=Path, default=Path("."))
    record.add_argument("--session", required=True)
    record.add_argument("--file", action="append", required=True)

    verify = commands.add_parser("verify-all")
    verify.add_argument("--root", type=Path, default=Path("."))

    retrieval = commands.add_parser(
        "retrieval-eval", help="Score retrievers against a frozen golden set"
    )
    retrieval.add_argument("--root", type=Path, default=Path("."))
    retrieval.add_argument("--corpus", type=Path, required=True)
    retrieval.add_argument("--queries", type=Path, required=True)
    retrieval.add_argument("--qrels", type=Path, required=True)
    retrieval.add_argument("--manifest", type=Path, default=None)
    retrieval.add_argument("--config", type=Path, default=None)
    retrieval.add_argument("--retrievers", type=lambda value: value.split(","),
                           default=list(RETRIEVER_CHOICES))
    retrieval.add_argument("--embedder", default=None, choices=EMBEDDER_CHOICES)
    retrieval.add_argument("--allow-network", action="store_true",
                           help="Required with --embedder: confirms text may be sent out")
    retrieval.add_argument("--k", type=int, action="append", default=None)
    retrieval.add_argument("--primary-k", type=int, default=5)
    retrieval.add_argument("--scope", default="harness_validation")
    retrieval.add_argument("--generated-at", default=None)
    retrieval.add_argument("--git-sha", default=None)
    retrieval.add_argument("--out", type=Path, default=None)

    sources = commands.add_parser("sources-check", help="Validate a source-rights ledger")
    sources.add_argument("--ledger", type=Path, required=True)
    sources.add_argument("--as-of", default=None)
    sources.add_argument("--strict", action="store_true",
                         help="Exit 2 when only warnings are present")

    unify = commands.add_parser("data-unify", help="Offline full source normalization and gated exports")
    unify.add_argument("--root", type=Path, default=Path("."))
    unify.add_argument("--config", type=Path, default=Path("configs/data-full-unification.json"))
    unify.add_argument("--run-id", required=True)
    unify.add_argument("--stage", choices=("all", "inventory", "normalize", "dedup", "split", "chunk", "validate", "export", "report"), default="all")
    unify.add_argument("--resume", action="store_true")
    unify.add_argument("--dry-run", action="store_true")
    unify.add_argument("--limit", type=int)
    unify.add_argument("--sample-manifest", type=Path)
    unify.add_argument("--verify-only", action="store_true", help="Read-only hash verification of a completed snapshot")

    qualify = commands.add_parser(
        "data-qualify",
        help="Rights/evidence/review qualification over a completed unification snapshot")
    qualify.add_argument("--root", type=Path, default=Path("."))
    qualify.add_argument("--config", type=Path, default=Path("configs/data-qualification.json"))
    qualify.add_argument("--run-id", required=True)
    qualify.add_argument("--stage", default="all",
                         choices=("all", "binding", "rights", "inventory", "evidence",
                                  "packages", "eligibility", "export", "report"))
    qualify.add_argument("--limit", type=int)
    qualify.add_argument("--reviews", type=Path,
                         help="Import one reviewed submission file (roster must exist)")

    auto = commands.add_parser(
        "auto-release",
        help="v2 autonomous qualification and release (no new human review; ADR-0006)")
    auto.add_argument("--root", type=Path, default=Path("."))
    auto.add_argument("--config", type=Path, default=Path("configs/auto-release.json"))
    auto.add_argument("--run-id", required=True)
    auto.add_argument("--stage", default="all",
                      choices=("all", "bind", "rights", "remap", "eligibility", "corpus",
                               "qa", "metadata", "index", "eval", "export", "audit", "report"))
    auto.add_argument("--limit", type=int,
                      help="Calibration mode: cap streamed rows (outputs are marked calibration-only)")

    auto_load = commands.add_parser("auto-release-load",
                                    help="Load and validate a released role file")
    auto_load.add_argument("--root", type=Path, default=Path("."))
    auto_load.add_argument("--run-id", required=True)
    auto_load.add_argument("--role", required=True)
    auto_load.add_argument("--limit", type=int, default=5)

    auto_query = commands.add_parser("auto-release-query",
                                     help="Query the released BM25 index")
    auto_query.add_argument("--root", type=Path, default=Path("."))
    auto_query.add_argument("--run-id", required=True)
    auto_query.add_argument("--query", required=True)
    auto_query.add_argument("--top-k", type=int, default=5)

    auto_status = commands.add_parser("auto-release-status",
                                      help="Show released run status and real counts")
    auto_status.add_argument("--root", type=Path, default=Path("."))
    auto_status.add_argument("--run-id", required=True)

    args = parser.parse_args()
    if args.command == "record":
        print(record_session(args.root, args.session, args.file))
    elif args.command == "verify-all":
        root = args.root.resolve()
        manifests = sorted((root / "docs/ai-sessions").glob("*/manifest.json"))
        if not manifests:
            raise SystemExit("No session manifests found")
        total = sum(verify_manifest(root, p.relative_to(root).as_posix()) for p in manifests)
        print(f"Verified {len(manifests)} session manifest(s), {total} archived artifact(s)")
    elif args.command == "retrieval-eval":
        args.k = args.k or [args.primary_k]
        raise SystemExit(_run_retrieval_eval(args))
    elif args.command == "sources-check":
        raise SystemExit(_run_sources_check(args))
    elif args.command == "data-unify":
        if args.verify_only:
            from .data_pipeline.exports import verify_run
            from .data_pipeline.pipeline import paths_for
            root = args.root.resolve()
            cfg = json.loads(args.config.read_text(encoding="utf-8"))
            print(json.dumps(verify_run(root, paths_for(root, cfg, args.run_id)["processed"]), ensure_ascii=False, indent=2))
            return
        from .data_pipeline.pipeline import run
        print(json.dumps(run(args.root, args.config, args.run_id, stage=args.stage,
                             resume=args.resume, dry_run=args.dry_run, limit=args.limit,
                             sample_manifest=args.sample_manifest), ensure_ascii=False, indent=2))
    elif args.command == "data-qualify":
        from .qualification.stages import run as qualify_run
        print(json.dumps(qualify_run(args.root, args.config, args.run_id, stage=args.stage,
                                     limit=args.limit, reviews=args.reviews),
                         ensure_ascii=False, indent=2))
    elif args.command == "auto-release":
        from .auto_release.stages import run as auto_run
        print(json.dumps(auto_run(args.root, args.config, args.run_id, stage=args.stage,
                                  limit=args.limit), ensure_ascii=False, indent=2))
    elif args.command == "auto-release-load":
        from .auto_release.consumers import load_role
        print(json.dumps(load_role(args.root, args.run_id, args.role, limit=args.limit),
                         ensure_ascii=False, indent=2))
    elif args.command == "auto-release-query":
        from .auto_release.consumers import query_index
        print(json.dumps(query_index(args.root, args.run_id, args.query, top_k=args.top_k),
                         ensure_ascii=False, indent=2))
    elif args.command == "auto-release-status":
        from .auto_release.consumers import status
        print(json.dumps(status(args.root, args.run_id), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
