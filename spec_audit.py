"""
Spec-Audit CLI: Compara especificaciones candidatas contra un repositorio existente.
Método: BM25Okapi recupera fragmentos; el puntaje combina cobertura ponderada por IDF
+ cobertura de anclas (rutas, identificadores, literales y cifras) + embeddings opcionales.
Salida: consola + resumen.csv + informe.md.
"""
import argparse
import csv
import os
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

EXTENSIONES_DEFAULT = {".md", ".txt", ".yaml", ".yml"}

STOP = set("""
a al algo ante con como cada cual cuando de del desde donde el ella ellos en entre es esa ese eso esta este esto
la las le les lo los mas me mi muy no nos o para pero por que se si sin sobre su sus tambien te tiene un una uno
unos unas y ya son ser hay han fue sea solo cada todo todos toda todas debe deben puede pueden segun
""".split())


def leer(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def tokenizar(s: str) -> list[str]:
    s = sin_acentos(s.lower())
    toks = re.findall(r"[a-z0-9]+(?:[_\-][a-z0-9]+)*", s)
    out = []
    for t in toks:
        if t in STOP:
            continue
        if len(t) < 3 and not t.isdigit():
            continue
        if len(t) > 4 and t.endswith("es"):
            t = t[:-2]
        elif len(t) > 3 and t.endswith("s"):
            t = t[:-1]
        out.append(t)
    return out


def normaliza_ancla(a: str) -> str:
    if re.fullmatch(r"[\d\.\, ]+", a):
        return re.sub(r"[\s\.\,]", "", sin_acentos(a.lower()))
    return sin_acentos(a.lower()).strip()


def extraer_anclas(texto: str) -> list[str]:
    anclas = []
    anclas += re.findall(r"`([^`]{4,})`", texto)
    anclas += re.findall(r'"([^"]{6,})"', texto)
    anclas += re.findall(r"«([^»]{6,})»", texto)
    anclas += re.findall(r"\b\d{1,3}(?:[\.,]\d{3})+(?:[\.,]\d+)?\b", texto)
    anclas += re.findall(r"[A-Za-z]+(?:[_/\-][A-Za-z0-9]+){1,}", texto)
    vistos, out = set(), []
    for a in anclas:
        n = normaliza_ancla(a)
        if len(n) >= 4 and n not in vistos:
            vistos.add(n)
            out.append(n)
    return out


def listar_archivos(raiz: Path, extensiones: set[str]):
    for dirpath, _, files in os.walk(raiz):
        for f in files:
            p = Path(dirpath) / f
            if p.suffix.lower() in extensiones:
                yield p


def recortar_duplicado(texto: str) -> str:
    partes = re.split(r"(?m)^(?=# Spec \d+)", texto)
    partes = [p for p in partes if p.strip()]
    return partes[0] if partes else texto


def extraer_items(texto: str) -> list[str]:
    texto = recortar_duplicado(texto)
    texto = re.split(r"(?m)^## Decisiones abiertas", texto)[0]
    items = []
    for linea in texto.splitlines():
        l = linea.strip()
        if re.match(r"^- CA\d+:", l) or re.match(r"^\d+\.\s+\*\*", l) or re.match(r"^- S\d+:", l):
            items.append(l)
    if not items:
        items = [p.strip() for p in re.split(r"\n\s*\n", texto) if len(p.strip()) > 60]
    return items


def fragmentar(texto: str, tam: int):
    frags, buf = [], ""
    for linea in texto.splitlines():
        if len(buf) + len(linea) > tam and buf:
            frags.append(buf)
            buf = buf[-150:]
        buf += linea + "\n"
    if buf.strip():
        frags.append(buf)
    return frags


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audita specs candidatas contra un repositorio usando BM25Okapi + anclas."
    )
    parser.add_argument(
        "--candidates", "-c", type=Path, required=True,
        help="Carpeta con las especificaciones candidatas (.md/.txt)."
    )
    parser.add_argument(
        "--repo", "-r", type=Path, nargs="+", required=True,
        help="Una o más carpetas del repositorio de specs/decisiones a indexar."
    )
    parser.add_argument(
        "--output", "-o", type=Path, default=Path("./salida"),
        help="Carpeta de salida para informe.md y resumen.csv (default: ./salida)."
    )
    parser.add_argument("--top-k", type=int, default=8, help="Fragmentos evaluados por ítem (default: 8).")
    parser.add_argument("--chunk-size", type=int, default=700, help="Tamaño de fragmento en caracteres (default: 700).")
    parser.add_argument("--th-exists", type=float, default=0.75, help="Umbral YA EXISTE (default: 0.75).")
    parser.add_argument("--th-partial", type=float, default=0.45, help="Umbral PARCIAL (default: 0.45).")
    parser.add_argument("--th-item", type=float, default=0.60, help="Umbral de coincidencia por ítem (default: 0.60).")
    parser.add_argument(
        "--use-embeddings", action="store_true",
        help="Activa capa semántica opcional (requiere sentence-transformers)."
    )
    parser.add_argument(
        "--emb-model", type=str, default="paraphrase-multilingual-MiniLM-L12-v2",
        help="Modelo de SentenceTransformer si --use-embeddings está activo."
    )
    parser.add_argument("--emb-weight", type=float, default=0.25, help="Peso de embeddings en el puntaje final.")
    return parser.parse_args()


def main():
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    meta, textos = [], []
    for raiz in args.repo:
        for p in listar_archivos(raiz, EXTENSIONES_DEFAULT):
            for i, fr in enumerate(fragmentar(leer(p), args.chunk_size)):
                meta.append((str(p), i))
                textos.append(fr)

    if not textos:
        print("No se encontraron documentos en las rutas de --repo.")
        return

    print(f"Repo indexado: {len(set(m[0] for m in meta))} archivos, {len(textos)} fragmentos")

    toks_corpus = [tokenizar(t) for t in textos]
    sets_corpus = [set(t) for t in toks_corpus]
    texto_norm = [sin_acentos(re.sub(r"[\s\.\,]", "", t.lower())) for t in textos]
    bm25 = BM25Okapi(toks_corpus)
    idf = defaultdict(lambda: 0.5, {k: max(v, 0.05) for k, v in bm25.idf.items()})

    emb_corpus = modelo = None
    if args.use_embeddings:
        from sentence_transformers import SentenceTransformer
        modelo = SentenceTransformer(args.emb_model)
        emb_corpus = modelo.encode(textos, normalize_embeddings=True, show_progress_bar=True)

    resumen_csv, informe = [], ["# Informe de comparación de specs candidatas\n"]

    for cand in sorted(listar_archivos(args.candidates, EXTENSIONES_DEFAULT)):
        items = extraer_items(leer(cand))
        if not items:
            continue
        por_archivo = defaultdict(list)
        detalle = []

        for item in items:
            q = tokenizar(item)
            if not q:
                continue
            anclas = extraer_anclas(item)
            scores = bm25.get_scores(q)
            top = np.argsort(scores)[::-1][:args.top_k]
            qset = set(q)
            peso_total = sum(idf[t] for t in qset)
            emb_q = modelo.encode([item], normalize_embeddings=True)[0] if modelo else None

            mejor = (0.0, None, "")
            mejor_por_archivo = {}
            for idx in top:
                if scores[idx] <= 0:
                    continue
                cobertura = sum(idf[t] for t in qset if t in sets_corpus[idx]) / peso_total
                if anclas:
                    hall = sum(1 for a in anclas if a in texto_norm[idx])
                    cov_anclas = hall / len(anclas)
                    s = 0.6 * cobertura + 0.4 * cov_anclas
                else:
                    s = cobertura
                if emb_q is not None:
                    s = (1 - args.emb_weight) * s + args.emb_weight * float(emb_corpus[idx] @ emb_q)
                ruta = meta[idx][0]
                if s > mejor_por_archivo.get(ruta, (0, ""))[0]:
                    mejor_por_archivo[ruta] = (s, textos[idx])
                if s > mejor[0]:
                    mejor = (s, ruta, textos[idx])

            for ruta, (s, _) in mejor_por_archivo.items():
                por_archivo[ruta].append(s)
            detalle.append((item, mejor))

        puntajes = [d[1][0] for d in detalle]
        global_pct = 100 * (sum(puntajes) / len(puntajes)) if puntajes else 0
        coinciden = sum(1 for p in puntajes if p >= args.th_item)
        if global_pct >= args.th_exists * 100:
            veredicto = "YA EXISTE (probable)"
        elif global_pct >= args.th_partial * 100:
            veredicto = "PARCIAL (revisar)"
        else:
            veredicto = "CANDIDATA A CREAR"

        ranking = sorted(
            ((ruta, sum(v) / len(items), len([x for x in v if x >= args.th_item]))
             for ruta, v in por_archivo.items()),
            key=lambda x: (x[2], x[1]), reverse=True
        )[:5]

        print(f"\n=== {cand.name} ===")
        print(f"Cobertura global: {global_pct:.1f}%  |  ítems {coinciden}/{len(items)} ≥ {args.th_item:.0%}  |  {veredicto}")
        for ruta, media, n in ranking:
            print(f"  {media*100:5.1f}%  {n:2d} ítems  {ruta}")

        informe.append(f"\n## {cand.name}\n")
        informe.append(f"- Cobertura global: **{global_pct:.1f}%** — {veredicto}")
        informe.append(f"- Ítems con coincidencia ≥ {args.th_item:.0%}: {coinciden} de {len(items)}\n")
        informe.append("### Archivos del repo con más coincidencia\n")
        informe.append("| % medio | ítems que coinciden | ruta |\n|---|---|---|")
        for ruta, media, n in ranking:
            informe.append(f"| {media*100:.1f} | {n} | `{ruta}` |")
            resumen_csv.append([cand.name, f"{global_pct:.1f}", veredicto, f"{media*100:.1f}", n, ruta])

        informe.append("\n### Detalle por ítem (mejor coincidencia)\n")
        for item, (s, ruta, frag) in detalle:
            informe.append(f"**{s*100:.0f}%** — {item[:160]}")
            informe.append(f"- Ruta: `{ruta}`")
            if frag:
                cita = " ".join(frag.split())[:300]
                informe.append(f"- Fragmento: > {cita}")
            informe.append("")

    csv_path = args.output / "resumen.csv"
    md_path = args.output / "informe.md"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["candidata", "cobertura_global_pct", "veredicto", "pct_medio_archivo", "items_coinciden", "ruta_repo"])
        w.writerows(resumen_csv)
    md_path.write_text("\n".join(informe), encoding="utf-8")
    print(f"\nListo. Revisa {md_path} y {csv_path}")


if __name__ == "__main__":
    main()