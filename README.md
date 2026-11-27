# Spec-Audit CLI

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat&logo=python&logoColor=white) ![Algorithm](https://img.shields.io/badge/Engine-BM25Okapi%20%2B%20IDF-0F172A?style=flat) ![Workflow](https://img.shields.io/badge/Methodology-Spec--Driven%20Development-2563EB?style=flat) ![License](https://img.shields.io/badge/License-MIT-10B981?style=flat)

Motor CLI determinístico en Python para auditar especificaciones técnicas candidatas contra un repositorio existente de specs y decisiones de arquitectura.

Diseñado para flujos **Spec-Driven Development (SDD)**: permite detectar requerimientos duplicados o parcialmente cubiertos **antes de escribir código**, con costo cero de tokens y resultados reproducibles.

---

## El Problema

En proyectos que crecen con documentación técnica y agentes de programación, es común redactar nuevas especificaciones que solapan reglas de negocio o decisiones ya tomadas en otros archivos. Revisar esto manualmente es lento, y delegarlo completamente a un LLM introduce latencia, costo variable y resultados no determinísticos.

## Cómo Funciona

`spec-audit-cli` combina recuperación léxica clásica con extracción estructural de evidencias:

1. **Indexación del repositorio:** Recorre las carpetas indicadas (`--repo`), divide cada documento en fragmentos con solape y construye un índice **BM25Okapi** con pesos **IDF**.  
2. **Descomposición de candidatas:** Extrae criterios de aceptación (`- CA1:`, `- S1:`, listas numeradas o párrafos) ignorando secciones abiertas.  
3. **Puntaje híbrido determinístico:**  
   - **60% Cobertura ponderada por IDF** de términos relevantes.  
   - **40% Cobertura de anclas técnicas** (rutas, identificadores con `_` o `-`, cifras formateadas y literales entre comillas o backticks).  
   - **Capa semántica opcional (`--use-embeddings`):** Re-ranking ligero con `sentence-transformers` cuando se requiere similitud conceptual.  
4. **Veredicto automático:** Clasifica cada spec candidata en `YA EXISTE (probable)`, `PARCIAL (revisar)` o `CANDIDATA A CREAR`, generando trazabilidad exacta del archivo y fragmento coincidente.

## Arquitectura y Flujo

```mermaid
graph TD
    %% Definición de Estilos
    classDef highlight fill:#3b82f6,stroke:#3b82f6,color:#fff,font-weight:bold;

    Cand[Specs Candidatas: .md / .txt] --> Items[Extracción de Ítems: CA / Reglas]
    Repo[Repositorio: Specs y Decisiones] --> Chunks[Fragmentación con Solape: 700 chars]
    Chunks --> Index[Tokenización + Índice BM25Okapi / IDF]

    subgraph "Motor de Auditoría (Determinístico)"
        Items --> Query[Consulta por Ítem]
        Query --> TopK[Recuperación Top-K BM25]
        Index --> TopK
        Query --> Anchors[Extracción de Anclas: Rutas, IDs, Cifras]
        TopK --> Score{Scoring Híbrido: 60% IDF + 40% Anclas}
        Anchors --> Score
    end

    subgraph "Capa Semántica y Veredicto"
        Score --> Emb{¿--use-embeddings?}
        Emb -- Sí --> ReRank[Re-ranking: SentenceTransformers]
        Emb -- No --> Verdict[Veredicto Global]
        ReRank --> Verdict
    end

    Verdict --> Exists((YA EXISTE >= 75%))
    Verdict --> Partial((PARCIAL 45% - 74%))
    Verdict --> New((CANDIDATA A CREAR < 45%))

    Exists --> Out[Salida: Consola + informe.md + resumen.csv]
    Partial --> Out
    New --> Out

    %% Resaltado de componentes clave
    class Index,Score highlight;
```

---

## Instalación

```sh
git clone https://github.com/linares-it/spec-audit-cli.git
cd spec-audit-cli

# Con uv (recomendado)
uv venv
uv pip install numpy rank-bm25

# Opcional: soporte semántico con embeddings
uv pip install sentence-transformers
```

---

## Uso

### Ejecución básica (100% determinística, sin LLM)

```sh
python spec_audit.py \
  --candidates ./examples/candidatas \
  --repo ./examples/specs ./examples/decisiones \
  --output ./salida
```

### En Windows PowerShell

```
python spec_audit.py --candidates .\examples\candidatas --repo .\examples\specs .\examples\decisiones --output .\salida
```

### Con capa semántica opcional

```sh
python spec_audit.py \
  --candidates ./examples/candidatas \
  --repo ./examples/specs \
  --use-embeddings \
  --emb-weight 0.25
```

### Parámetros CLI

| Argumento | Corto | Default | Descripción |
| :---- | :---: | :---: | :---- |
| `--candidates` | `-c` | *Requerido* | Carpeta con las especificaciones candidatas (`.md`, `.txt`, `.yaml`). |
| `--repo` | `-r` | *Requerido* | Una o más carpetas del repositorio de specs/decisiones a indexar. |
| `--output` | `-o` | `./salida` | Carpeta destino para `informe.md` y `resumen.csv`. |
| `--top-k` | — | `8` | Número de fragmentos BM25 evaluados por cada ítem. |
| `--chunk-size` | — | `700` | Tamaño de cada fragmento en caracteres (con solape de 150). |
| `--th-exists` | — | `0.75` | Umbral global para veredicto `YA EXISTE`. |
| `--th-partial` | — | `0.45` | Umbral global para veredicto `PARCIAL`. |
| `--th-item` | — | `0.60` | Umbral mínimo para contar un ítem como coincidente. |
| `--use-embeddings` | — | `False` | Activa re-ranking semántico con `sentence-transformers`. |

---

## Salidas Generadas

Al finalizar, la herramienta imprime un resumen en consola y genera dos artefactos en `--output`:

- **`informe.md`**: Reporte legible con cobertura global, ranking de archivos más similares y citas textuales por cada ítem evaluado.  
- **`resumen.csv`**: Tabla delimitada por `;` (UTF-8 con BOM, lista para Excel) para análisis cuantitativo o integración en pipelines CI.

```
=== spec-094-validacion-stock.md ===
Cobertura global: 78.4%  |  ítems 6/8 ≥ 60%  |  YA EXISTE (probable)
   74.2%   5 ítems  repo/specs/spec-042-kardex-inmutable.md
   31.0%   1 ítems  repo/decisiones/d08-stock-negativo.md
```

---

## Autor

**Eduardo Linares Peñailillo** · [Portafolio](https://linares-it.github.io/) · [LinkedIn](https://www.linkedin.com/in/linares-it)