import argparse
from pathlib import Path

from spec_audit.core.engine import AuditConfig, run_audit


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="spec-audit",
        description="Audita specs candidatas contra un repositorio usando BM25Okapi + anclas.",
    )
    parser.add_argument("--candidates", "-c", type=Path, required=True, help="Carpeta con specs candidatas.")
    parser.add_argument("--repo", "-r", type=Path, nargs="+", required=True, help="Carpetas del repositorio a indexar.")
    parser.add_argument("--output", "-o", type=Path, default=Path("./salida"), help="Carpeta de salida.")
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--chunk-size", type=int, default=700)
    parser.add_argument("--th-exists", type=float, default=0.75)
    parser.add_argument("--th-partial", type=float, default=0.45)
    parser.add_argument("--th-item", type=float, default=0.60)
    parser.add_argument("--use-embeddings", action="store_true")
    parser.add_argument("--emb-model", type=str, default="paraphrase-multilingual-MiniLM-L12-v2")
    parser.add_argument("--emb-weight", type=float, default=0.25)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = AuditConfig(
        candidates_dir=args.candidates,
        repo_dirs=args.repo,
        output_dir=args.output,
        top_k=args.top_k,
        chunk_size=args.chunk_size,
        th_exists=args.th_exists,
        th_partial=args.th_partial,
        th_item=args.th_item,
        use_embeddings=args.use_embeddings,
        emb_model=args.emb_model,
        emb_weight=args.emb_weight,
    )

    report = run_audit(config, on_progress=print, save_files=True)

    for res in report.resultados:
        print(f"\n=== {res.nombre} ===")
        print(
            f"Cobertura global: {res.cobertura_global_pct:.1f}%  |  "
            f"ítems {res.items_coinciden}/{res.total_items} ≥ {config.th_item:.0%}  |  {res.veredicto}"
        )
        for rk in res.ranking:
            print(f"  {rk.media_pct:5.1f}%  {rk.items_coinciden:2d} ítems  {rk.ruta}")

    print(f"\nListo. Revisa {report.md_path} y {report.csv_path}")


if __name__ == "__main__":
    main()