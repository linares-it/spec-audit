# Spec-Audit

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flet](https://img.shields.io/badge/GUI-Flet%201.x-02569B?logo=flutter&logoColor=white)
![Engine](https://img.shields.io/badge/Engine-BM25Okapi%20%2B%20IDF-3b82f6)
![License](https://img.shields.io/badge/License-MIT-22c55e)

Motor determinístico en Python para auditar especificaciones técnicas candidatas contra un repositorio existente de specs y decisiones de arquitectura.

Diseñado para flujos **Spec-Driven Development (SDD)**, permite detectar requerimientos ya cubiertos o parcialmente resueltos antes de escribir código, sin consumir tokens ni depender de LLMs. Incluye un cliente ligero de consola (**CLI**) y una aplicación de escritorio portátil (**GUI en Flet**).

---

## El Problema

En proyectos con decenas de especificaciones técnicas y registros de decisiones, es común redactar nuevas funcionalidades que solapan criterios ya implementados o acordados en otros documentos. Revisar manualmente el repositorio consume tiempo y deriva en specs redundantes, reglas contradictorias o retrabajo.

## Cómo Funciona

`spec-audit` combina recuperación léxica clásica con extracción de señales determinísticas:

1. **Indexación del repositorio:** Recorre las carpetas indicadas (`.md`, `.txt`, `.yaml`, `.yml`), divide cada documento en fragmentos con solape y construye un índice `BM25Okapi` con pesos IDF.
2. **Descomposición de candidatas:** Extrae criterios de aceptación (`- CA1:`, `- S1:`, listas numeradas o párrafos) ignorando secciones de decisiones abiertas.
3. **Scoring híbrido determinístico:**
   * **60 % Cobertura ponderada por IDF** sobre términos relevantes.
   * **40 % Cobertura de anclas técnicas** (rutas, identificadores con `_` o `/`, cifras formateadas y literales entre comillas o backticks).
   * **Capa semántica opcional (`--use-embeddings`):** Re-ranking ligero con `sentence-transformers` cuando se requiere similitud conceptual.
4. **Veredicto automático:** Clasifica cada candidata en `YA EXISTE`, `PARCIAL` o `CANDIDATA A CREAR`, generando un informe detallado en Markdown y un resumen tabular en CSV.

---

## Arquitectura del Monorepo

El proyecto separa estrictamente la lógica de negocio de las interfaces de usuario bajo estándar `src-layout`:

```text
spec-audit/
├── .githooks/              # Hook versionado de Conventional Commits
├── assets/                 # Icono de producto (icon.ico)
├── scripts/                # Utilitarios de build y generación de assets
├── src/
│   └── spec_audit/
│       ├── core/           # Motor puro (BM25Okapi, anclas, scoring, exportación)
│       ├── cli/            # Cliente ligero de consola (argparse)
│       └── gui/            # Aplicación de escritorio (Flet 1.x Material 3)
├── pyproject.toml
└── README.md
```

---

## Arquitectura y Flujo

```mermaid
graph TD
    %% Definición de Estilos
    classDef highlight fill:#3b82f6,stroke:#3b82f6,color:#fff,font-weight:bold;

    CLI[Cliente CLI: spec-audit] --> Core
    GUI[Cliente Escritorio: Flet 1.x] --> Core

    subgraph Core["Motor de Auditoría (src/spec_audit/core)"]
        Cand[Specs Candidatas: .md / .txt] --> Items[Extracción de Ítems: CA / Reglas]
        Repo[Repositorio: Specs y Decisiones] --> Chunks[Fragmentación con Solape: 700 chars]
        Chunks --> Index[Tokenización + Índice BM25Okapi / IDF]
        Items --> Query[Consulta por Ítem]
        Query --> TopK[Recuperación Top-K BM25]
        Index --> TopK
        Query --> Anchors[Extracción de Anclas: Rutas, IDs, Cifras]
        TopK --> Score{Scoring Híbrido: 60% IDF + 40% Anclas}
        Anchors --> Score
    end

    subgraph VerdictLayer["Capa Semántica y Veredicto"]
        Score --> Emb{¿--use-embeddings?}
        Emb -- Sí --> ReRank[Re-ranking: SentenceTransformers]
        Emb -- No --> Verdict[Veredicto Global]
        ReRank --> Verdict
    end

    Verdict --> Exists((YA EXISTE >= 75%))
    Verdict --> Partial((PARCIAL 45% - 74%))
    Verdict --> New((CANDIDATA A CREAR < 45%))

    Exists --> Out[Salida: UI / Consola + informe.md + resumen.csv]
    Partial --> Out
    New --> Out

    %% Resaltado de componentes clave
    class Index,Score highlight;
```

---

## Descarga Rápida (Ejecutable Windows)

Si solo quieres usar la aplicación de escritorio sin instalar Python ni dependencias:

1. Ve a la sección [**Releases**](https://github.com/linares-it/spec-audit/releases) y descarga `SpecAudit-v0.2.0-windows-x64.zip`.
2. Descomprime el archivo y ejecuta `SpecAudit.exe`.
3. Selecciona tu carpeta de specs candidatas, una o más carpetas del repositorio y la carpeta de salida.

---

## Instalación desde Código Fuente

Recomendado usando [`uv`](https://docs.astral.sh/uv/):

```powershell
git clone [https://github.com/linares-it/spec-audit.git](https://github.com/linares-it/spec-audit.git)
cd spec-audit

# Crear entorno virtual e instalar motor + CLI + GUI (Flet)
uv venv
uv pip install -e ".[gui]"

# Opcional: soporte semántico con embeddings
uv pip install -e ".[gui,embeddings]"
```

*(Opcional para desarrollo local: activa el hook de commits con `git config core.hooksPath .githooks`).*

---

## Uso

### Interfaz de Escritorio (GUI)

```powershell
.venv\Scripts\spec-audit-gui
```

### Ejecución por Consola (CLI — 100 % determinística)

```powershell
.venv\Scripts\spec-audit `
  --candidates .\candidatas `
  --repo .\repo\spec .\repo\docs\decisiones `
  --output .\salida
```

### Con Capa Semántica Opcional

```powershell
.venv\Scripts\spec-audit `
  --candidates .\candidatas `
  --repo .\repo\spec `
  --use-embeddings `
  --emb-weight 0.25
```

### Parámetros CLI

| Argumento | Corto | Default | Descripción |
| :--- | :---: | :---: | :--- |
| `--candidates` | `-c` | Requerido | Carpeta con las especificaciones candidatas (`.md`, `.txt`, `.yaml`). |
| `--repo` | `-r` | Requerido | Una o más carpetas del repositorio de specs y decisiones a indexar. |
| `--output` | `-o` | `./salida` | Carpeta destino para `informe.md` y `resumen.csv`. |
| `--top-k` | — | `8` | Número de fragmentos BM25 evaluados por cada ítem. |
| `--chunk-size` | — | `700` | Tamaño de cada fragmento en caracteres (con solape de 150). |
| `--th-exists` | — | `0.75` | Umbral global para veredicto `YA EXISTE`. |
| `--th-partial` | — | `0.45` | Umbral global para veredicto `PARCIAL`. |
| `--th-item` | — | `0.60` | Umbral mínimo para considerar un ítem como coincidente. |
| `--use-embeddings` | — | `False` | Activa re-ranking semántico con `sentence-transformers`. |

---

## Salidas Generadas

Al finalizar, la herramienta muestra el resumen en pantalla y genera dos archivos en la carpeta de salida:

* **`informe.md`:** Reporte legible con cobertura global, ranking de archivos más similares y citas textuales por cada ítem evaluado.
* **`resumen.csv`:** Tabla delimitada por `;` (UTF-8 con BOM, lista para Excel) para análisis cuantitativo o integración en pipelines.

```text
=== 088-nueva-spec-candidata.md ===
Cobertura global: 96.9%  |  ítems 31/31 >= 60%  |  YA EXISTE (probable)
  96.9%  31 ítems  repo/spec/088-modulo-existente/spec.md
  51.9%  16 ítems  repo/spec/090-reporte-relacionado/spec.md
```

---

## Autor

**Eduardo Linares Peñailillo** — [Portafolio](https://linares-it.github.io/) · [GitHub](https://github.com/linares-it)