from __future__ import annotations

import csv
import os
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
from rank_bm25 import BM25Okapi

EXTENSIONES_DEFAULT = {".md", ".txt", ".yaml", ".yml"}

STOP = set("""
a al algo ante con como cada cual cuando de del desde donde el ella ellos en entre es esa ese eso esta este esto
la las le les lo los mas me mi muy no nos o para pero por que se si sin sobre su sus tambien te tiene un una uno
unos unas y ya son ser hay han fue sea solo cada todo todos toda todas debe deben puede pueden segun
""".split())


@dataclass
class AuditConfig:
    candidates_dir: Path
    repo_dirs: list[Path]
    output_dir: Path = Path("./salida")
    top_k: int = 8
    chunk_size: int = 700
    th_exists: float = 0.75
    th_partial: float = 0.45
    th_item: float = 0.60
    use_embeddings: bool = False
    emb_model: str = "paraphrase-multilingual-MiniLM-L12-v2"
    emb_weight: float = 0.25
    extensiones: set[str] = field(default_factory=lambda: set(EXTENSIONES_DEFAULT))


@dataclass
class ItemMatch:
    item: str
    score: float
    ruta: str | None
    fragmento: str


@dataclass
class FileRank:
    ruta: str
    media_pct: float
    items_coinciden: int


@dataclass
class CandidateResult:
    nombre: str
    cobertura_global_pct: float
    veredicto: str
    items_coinciden: int
    total_items: int
    ranking: list[FileRank]
    detalle: list[ItemMatch]


@dataclass
class AuditReport:
    archivos_repo: int
    fragmentos_repo: int
    resultados: list[CandidateResult]
    csv_path: Path | None = None
    md_path: Path | None = None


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


def fragmentar(texto: str, tam: int) -> list[str]:
    frags, buf = [], ""
    for linea in texto.splitlines():
        if len(buf) + len(linea) > tam and buf:
            frags.append(buf)
            buf = buf[-150:]
        buf += linea + "\n"
    if buf.strip():
        frags.append(buf)
    return frags


def run_audit(
    config: AuditConfig,
    on_progress: Callable[[str], None] | None = None,
    save_files: bool = True,
) -> AuditReport:
    def notify(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    meta, textos = [], []
    for raiz in config.repo_dirs:
        if not raiz.exists():
            continue
        for p in listar_archivos(raiz, config.extensiones):
            for i, fr in enumerate(fragmentar(leer(p), config.chunk_size)):
                meta.append((str(p), i))
                textos.append(fr)

    if not textos:
        raise ValueError("No se encontraron documentos válidos en las rutas del repositorio.")

    archivos_repo = len(set(m[0] for m in meta))
    notify(f"Repo indexado: {archivos_repo} archivos, {len(textos)} fragmentos.")

    toks_corpus = [tokenizar(t) for t in textos]
    sets_corpus = [set(t) for t in toks_corpus]
    texto_norm = [sin_acentos(re.sub(r"[\s\.\,]", "", t.lower())) for t in textos]
    bm25 = BM25Okapi(toks_corpus)
    idf = defaultdict(lambda: 0.5, {k: max(v, 0.05) for k, v in bm25.idf.items()})

    emb_corpus = modelo = None
    if config.use_embeddings:
        notify(f"Cargando modelo de embeddings ({config.emb_model})...")
        from sentence_transformers import SentenceTransformer
        modelo = SentenceTransformer(config.emb_model)
        emb_corpus = modelo.encode(textos, normalize_embeddings=True, show_progress_bar=False)

    candidatas = sorted(listar_archivos(config.candidates_dir, config.extensiones))
    resultados: list[CandidateResult] = []

    for cand in candidatas:
        notify(f"Evaluando {cand.name}...")
        items = extraer_items(leer(cand))
        if not items:
            continue

        por_archivo: dict[str, list[float]] = defaultdict(list)
        detalle: list[ItemMatch] = []

        for item in items:
            q = tokenizar(item)
            if not q:
                continue
            anclas = extraer_anclas(item)
            scores = bm25.get_scores(q)
            top = np.argsort(scores)[::-1][:config.top_k]
            qset = set(q)
            peso_total = sum(idf[t] for t in qset)
            emb_q = modelo.encode([item], normalize_embeddings=True)[0] if modelo else None

            mejor = (0.0, None, "")
            mejor_por_archivo: dict[str, tuple[float, str]] = {}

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
                    s = (1 - config.emb_weight) * s + config.emb_weight * float(emb_corpus[idx] @ emb_q)

                ruta = meta[idx][0]
                if s > mejor_por_archivo.get(ruta, (0.0, ""))[0]:
                    mejor_por_archivo[ruta] = (s, textos[idx])
                if s > mejor[0]:
                    mejor = (s, ruta, textos[idx])

            for ruta, (s, _) in mejor_por_archivo.items():
                por_archivo[ruta].append(s)
            detalle.append(ItemMatch(item=item, score=mejor[0], ruta=mejor[1], fragmento=mejor[2]))

        puntajes = [d.score for d in detalle]
        global_pct = 100 * (sum(puntajes) / len(puntajes)) if puntajes else 0.0
        coinciden = sum(1 for p in puntajes if p >= config.th_item)

        if global_pct >= config.th_exists * 100:
            veredicto = "YA EXISTE (probable)"
        elif global_pct >= config.th_partial * 100:
            veredicto = "PARCIAL (revisar)"
        else:
            veredicto = "CANDIDATA A CREAR"

        ranking_raw = sorted(
            (
                (ruta, 100 * (sum(v) / len(items)), len([x for x in v if x >= config.th_item]))
                for ruta, v in por_archivo.items()
            ),
            key=lambda x: (x[2], x[1]),
            reverse=True,
        )[:5]

        ranking = [FileRank(ruta=r, media_pct=m, items_coinciden=n) for r, m, n in ranking_raw]
        resultados.append(
            CandidateResult(
                nombre=cand.name,
                cobertura_global_pct=global_pct,
                veredicto=veredicto,
                items_coinciden=coinciden,
                total_items=len(items),
                ranking=ranking,
                detalle=detalle,
            )
        )

    report = AuditReport(
        archivos_repo=archivos_repo,
        fragmentos_repo=len(textos),
        resultados=resultados,
    )

    if save_files:
        csv_path, md_path = export_report(report, config)
        report.csv_path = csv_path
        report.md_path = md_path

    return report


def export_report(report: AuditReport, config: AuditConfig) -> tuple[Path, Path]:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    resumen_csv = []
    informe = ["# Informe de comparación de specs candidatas\n"]

    for res in report.resultados:
        informe.append(f"\n## {res.nombre}\n")
        informe.append(f"- Cobertura global: **{res.cobertura_global_pct:.1f}%** — {res.veredicto}")
        informe.append(f"- Ítems con coincidencia ≥ {config.th_item:.0%}: {res.items_coinciden} de {res.total_items}\n")
        informe.append("### Archivos del repo con más coincidencia\n")
        informe.append("| % medio | ítems que coinciden | ruta |\n|---|---|---|")
        for rk in res.ranking:
            informe.append(f"| {rk.media_pct:.1f} | {rk.items_coinciden} | `{rk.ruta}` |")
            resumen_csv.append([
                res.nombre,
                f"{res.cobertura_global_pct:.1f}",
                res.veredicto,
                f"{rk.media_pct:.1f}",
                rk.items_coinciden,
                rk.ruta,
            ])

        informe.append("\n### Detalle por ítem (mejor coincidencia)\n")
        for d in res.detalle:
            informe.append(f"**{d.score*100:.0f}%** — {d.item[:160]}")
            informe.append(f"- Ruta: `{d.ruta}`")
            if d.fragmento:
                cita = " ".join(d.fragmento.split())[:300]
                informe.append(f"- Fragmento: > {cita}")
            informe.append("")

    csv_path = config.output_dir / "resumen.csv"
    md_path = config.output_dir / "informe.md"

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["candidata", "cobertura_global_pct", "veredicto", "pct_medio_archivo", "items_coinciden", "ruta_repo"])
        w.writerows(resumen_csv)

    md_path.write_text("\n".join(informe), encoding="utf-8")
    return csv_path, md_path