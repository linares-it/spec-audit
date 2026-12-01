# AGENTS.md — Spec-Audit

Guía operativa para agentes y desarrolladores que trabajen en este repositorio (`spec-audit` v0.2.0).

---

## 1. Arquitectura y Stack Tecnológico

`spec-audit` es un motor determinístico en Python para auditar especificaciones técnicas candidatas contra un repositorio existente de specs y decisiones de arquitectura en flujos **Spec-Driven Development (SDD)**, sin depender de LLMs ni consumir tokens.

### Stack Principal

- **Lenguaje:** Python `>=3.10` (entorno local en `.venv`: Python `3.13.4`).
- **Empaquetado / Build system:** `hatchling` (`pyproject.toml`, `src-layout`).
- **Gestor de entorno recomendado:** `uv`.
- **Dependencias core (`pyproject.toml`):**
  - `numpy>=1.26.0`
  - `rank-bm25>=0.2.2` (`BM25Okapi`)
- **Dependencias opcionales:**
  - `gui`: `flet>=0.25.0` (Flet 1.x / `1.1.4` con Material 3; actualmente instalado en `.venv`).
  - `embeddings`: `sentence-transformers>=3.0.0` (para re-ranking semántico opcional con `--use-embeddings`; no instalado por defecto).
- **Herramientas auxiliares presentes en `.venv` (no declaradas en `pyproject.toml`):**
  - `pyinstaller` (`6.22.3`) para generar el ejecutable portable de Windows (`SpecAudit.spec`).
  - `pillow` (`13.0.0`) para generar `assets/icon.ico` vía `scripts/gen_icon.py`.

### Arquitectura y Flujo de Datos

El proyecto separa estrictamente la lógica de negocio de las interfaces bajo `src/spec_audit/`:

1. **Core (`src/spec_audit/core/engine.py`):**
   - Indexa archivos `.md`, `.txt`, `.yaml`, `.yml` (`EXTENSIONES_DEFAULT`) desde `repo_dirs`.
   - Fragmenta documentos por líneas con `fragmentar()` (`chunk_size=700`, solape de `150` caracteres).
   - Normaliza y tokeniza en español (`sin_acentos()`, `tokenizar()`, lista `STOP`, stemming simple `-es`/`-s`) e indexa con `BM25Okapi` + pesos IDF acotados (`max(v, 0.05)`, default `0.5`).
   - Descompone candidatas con `extraer_items()`: corta duplicados en `# Spec \d+`, ignora `## Decisiones abiertas` y extrae líneas `- CA\d+:`, `\d+\.\s+\*\*` o `- S\d+:` (con fallback a párrafos `> 60` caracteres).
   - Extrae anclas técnicas con `extraer_anclas()` (backticks `>=4`, comillas `>=6`, cifras formateadas e identificadores con `_`, `/` o `-`).
   - Evalúa los `top_k=8` fragmentos BM25 por ítem combinando `0.6 * cobertura_idf + 0.4 * cov_anclas` (o solo `cobertura_idf` si no hay anclas), con mezcla opcional de similitud coseno (`emb_weight=0.25`) usando `SentenceTransformer(emb_model)` (`paraphrase-multilingual-MiniLM-L12-v2`).
   - Clasifica cada candidata (`YA EXISTE (probable)` `>= 75%`, `PARCIAL (revisar)` `>= 45%`, `CANDIDATA A CREAR` `< 45%`) y exporta `informe.md` y `resumen.csv` mediante `export_report()`.
2. **CLI (`src/spec_audit/cli/main.py`):**
   - Interfaz ligera con `argparse` (`spec-audit`) que construye `AuditConfig`, ejecuta `run_audit(config, on_progress=print, save_files=True)` e imprime el resumen.
3. **GUI (`src/spec_audit/gui/app.py`):**
   - Aplicación de escritorio en Flet 1.x (`spec-audit-gui` -> `ft.run(build_app)`).
   - Ejecuta `run_audit` en un hilo de trabajo con `asyncio.to_thread` para no bloquear la UI y actualiza progreso/resultados en `page`.

---

## 2. Comandos Exactos (Instalación, Ejecución, Build, Linting y Pruebas)

### Instalación y entorno local

```powershell
# Crear entorno virtual con uv
uv venv

# Instalar motor + CLI + GUI (editable)
uv pip install -e ".[gui]"

# Instalar solo motor + CLI
uv pip install -e .

# Instalar incluyendo soporte opcional de embeddings
uv pip install -e ".[gui,embeddings]"

# Activar hook local de Conventional Commits (requerido para commitear con validación)
git config core.hooksPath .githooks
```

### Ejecución

```powershell
# CLI (determinística por defecto)
.venv\Scripts\spec-audit.exe --candidates .\candidatas --repo .\repo\spec --output .\salida

# Ver opciones disponibles del CLI
.venv\Scripts\spec-audit.exe --help

# GUI de escritorio (Flet)
.venv\Scripts\spec-audit-gui.exe
```

### Build y Assets

```powershell
# Regenerar assets/icon.ico (requiere Pillow)
.venv\Scripts\python.exe scripts\gen_icon.py

# Empaquetar ejecutable portable Windows (requiere PyInstaller y SpecAudit.spec local)
.venv\Scripts\pyinstaller.exe SpecAudit.spec
```

### Linting y Pruebas

- **Estado actual del repositorio:** No existe carpeta `tests/`, ni suite automatizada (`pytest`/`unittest`), ni configuración de linters o type-checkers (`ruff`, `flake8`, `mypy`, `pyright`) en `pyproject.toml` ni en `.venv`.
- **Verificación mínima tras editar código Python:**

```powershell
# Verificar sintaxis de todos los módulos fuente
.venv\Scripts\python.exe -m py_compile src\spec_audit\core\engine.py src\spec_audit\cli\main.py src\spec_audit\gui\app.py

# Smoke check del punto de entrada CLI
.venv\Scripts\spec-audit.exe --help
```

- Si agregas tests en el futuro, colócalos bajo `tests/` usando `pytest` o `unittest` de la librería estándar y documenta aquí el comando exacto una vez verificado.

---

## 3. Convenciones de Estilo, Patrones y Estructura de Directorios

### Estructura de Directorios

```text
spec-audit-cli/
├── .githooks/
│   └── commit-msg              # Hook POSIX sh que valida Conventional Commits
├── assets/
│   └── icon.ico                # Icono embebido en GUI y PyInstaller
├── scripts/
│   └── gen_icon.py             # Generador de assets/icon.ico con Pillow
├── src/
│   └── spec_audit/
│       ├── __init__.py
│       ├── core/
│       │   ├── __init__.py
│       │   └── engine.py       # Dataclasses, tokenización, BM25/anclas, run_audit, export_report
│       ├── cli/
│       │   ├── __init__.py
│       │   └── main.py         # Entrypoint CLI (argparse)
│       └── gui/
│           ├── __init__.py
│           └── app.py          # Entrypoint GUI (Flet 1.x Material 3)
├── pyproject.toml              # Metadatos, dependencias y entrypoints
├── README.md                   # Documentación de usuario y diagrama Mermaid
└── LICENSE                     # Licencia MIT
```

Artefactos locales ignorados por `.gitignore` (no versionados): `.venv/`, `salida/`, `build/`, `dist/`, `*.spec` (incluido `SpecAudit.spec`), `__pycache__/`.

### Convenciones de Código y Patrones

- **Tipado moderno:** Usar `from __future__ import annotations` (presente en `engine.py` y `app.py`), anotaciones de retorno explícitas (`-> None`, `-> AuditReport`) y sintaxis Python 3.10+ (`X | None`, `list[...]`, `dict[...]`, `tuple[...]`).
- **Modelos de datos:** Usar `@dataclass` en `core/engine.py` (`AuditConfig`, `ItemMatch`, `FileRank`, `CandidateResult`, `AuditReport`) para contratos entre `core`, `cli` y `gui`.
- **Rutas de archivo:** Usar `pathlib.Path` en lugar de manipulación manual con strings.
- **Idioma:** Mensajes de usuario, textos de ayuda CLI, UI, reportes generados y comentarios están en **español**. Los nombres de clases/configs siguen inglés (`AuditConfig`, `run_audit`) y los helpers de dominio/campos de reporte en español (`tokenizar`, `extraer_anclas`, `cobertura_global_pct`, `veredicto`). Mantén consistencia con el módulo que edites.
- **Desacoplamiento de progreso:** Reportar avances desde `core` mediante el callback `on_progress: Callable[[str], None] | None = None` (`notify()`), sin usar `print()` ni referencias de UI dentro de `core/`.
- **Importación diferida (lazy import):** Importar `sentence_transformers` únicamente dentro de `run_audit()` cuando `config.use_embeddings` sea `True`, para no exigir dependencias pesadas en modo determinístico.
- **Compatibilidad PyInstaller en GUI:** Resolver recursos estáticos con `resource_path()` usando `getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3])`.
- **API Flet 1.x:** Utilizar APIs vigentes de Flet 1.x (`ft.run(build_app)`, `ft.Colors`, `ft.Icons`, `ft.Button`, `await ft.FilePicker().get_directory_path()`, `page.run_task(...)`). No introducir APIs deprecadas de Flet 0.x (`ft.app`, `ft.colors`, `ft.icons`, `ft.ElevatedButton`).
- **Paleta de marca en GUI:** Mantener las constantes `BG_DARK = "#0B1120"`, `SURFACE = "#131C31"`, `BORDER = "#334155"`, `ACCENT = "#3B82F6"`, `TEXT_MUTED = "#94A3B8"` (también reflejadas en `scripts/gen_icon.py`).

---

## 4. Reglas y Restricciones Importantes Antes de Modificar Archivos

1. **Aislamiento estricto del `core`:** Nunca importes `flet`, `argparse` ni lógica específica de presentación dentro de `src/spec_audit/core/`. Toda nueva capacidad de análisis o exportación debe vivir en `core/` y exponerse vía `AuditConfig` / `AuditReport`.
2. **Determinismo por defecto:** Con `use_embeddings=False`, el motor debe permanecer 100 % determinístico, offline y sin dependencias de LLMs o red.
3. **Contrato de codificación y exportación:**
   - `leer()` intenta decodificar en orden `utf-8-sig`, `utf-8`, `cp1252`, `latin-1` (con fallback `errors="ignore"`). No romper compatibilidad con archivos Windows/Excel.
   - `export_report()` debe escribir `resumen.csv` con `encoding="utf-8-sig"` y delimitador `;` (compatible con Excel en configuraciones regionales en español), e `informe.md` en `utf-8`.
4. **Rutas de recursos y empaquetado:**
   - Si agregas nuevos archivos bajo `assets/`, asegúrate de acceder a ellos vía `resource_path()` en `gui/app.py` y reflejarlos en `datas` si modificas `SpecAudit.spec` local.
   - Ten en cuenta que `SpecAudit.spec`, `build/`, `dist/` y `salida/` están en `.gitignore`: no los agregues por error con `git add -f` salvo cambio intencional en `.gitignore`.
5. **Dependencias no declaradas:** `scripts/gen_icon.py` usa `PIL` (`Pillow`) y `C:/Windows/Fonts/segoeuib.ttf` (con fallback a `ImageFont.load_default()`), y `gui/app.py` usa `os.startfile(...)` (exclusivo de Windows). Si modificas GUI o scripts, considera el impacto en Windows o añade guardas multiplataforma explícitas si se requiere portabilidad.
6. **Validación de commits (`.githooks/commit-msg`):** Todos los mensajes de commit deben cumplir la expresión regular:
   `^(feat|fix|chore|docs|refactor|test|style|perf|ci|build)(\([a-z0-9._-]+\))?: .{3,}$`
   Ejemplo válido: `feat(core): agregar filtro por extensiones`.
