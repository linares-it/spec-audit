from __future__ import annotations

import asyncio
import os
import sys
import webbrowser
from pathlib import Path

import flet as ft

from spec_audit.core.engine import AuditConfig, AuditReport, run_audit

BG_DARK = "#0B1120"
SURFACE = "#131C31"
BORDER = "#334155"
ACCENT = "#3B82F6"
TEXT_MUTED = "#94A3B8"


def resource_path(relative_path: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
    return base / relative_path


def build_app(page: ft.Page) -> None:
    page.title = "Spec-Audit | Auditoría de Especificaciones (BM25)"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG_DARK
    page.theme = ft.Theme(color_scheme_seed=ACCENT)
    page.window.width = 960
    page.window.height = 740
    page.padding = 24
    page.scroll = ft.ScrollMode.AUTO

    icon_file = resource_path("assets/icon.ico")
    if icon_file.exists():
        page.window.icon = str(icon_file)

    # Diálogo "Acerca de"
    def close_about(_) -> None:
        about_dialog.open = False
        page.update()

    about_dialog = ft.AlertDialog(
        modal=True,
        bgcolor=SURFACE,
        title=ft.Text("Acerca de Spec-Audit", weight=ft.FontWeight.BOLD),
        content=ft.Column(
            tight=True,
            spacing=10,
            controls=[
                ft.Text(
                    "Motor determinístico en Python (BM25Okapi + IDF + anclas técnicas) "
                    "para auditar especificaciones candidatas contra un repositorio existente "
                    "en flujos Spec-Driven Development (SDD), sin consumo de tokens ni LLMs.",
                    size=13,
                    color="#E2E8F0",
                ),
                ft.Divider(color=BORDER),
                ft.Text("Autor: Eduardo Alberto Linares Peñailillo", size=13, weight=ft.FontWeight.W_600),
                ft.Text("Versión: 0.2.0 · Licencia MIT", size=12, color=TEXT_MUTED),
                ft.TextButton(
                    "Portafolio: https://linares-it.github.io/",
                    icon=ft.Icons.OPEN_IN_NEW,
                    on_click=lambda _: webbrowser.open("https://linares-it.github.io/"),
                ),
            ],
        ),
        actions=[
            ft.TextButton("Cerrar", on_click=close_about),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.overlay.append(about_dialog)

    def open_about(_) -> None:
        about_dialog.open = True
        page.update()

    # Campos de rutas
    txt_candidates = ft.TextField(
        label="Carpeta de specs candidatas",
        hint_text=r"Ej: C:\LAB\comparador-specs\candidatas",
        bgcolor=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        expand=True,
    )
    txt_repo = ft.TextField(
        label="Carpetas del repositorio (separadas por ;)",
        hint_text=r"Ej: C:\repo\spec; C:\repo\docs\decisiones",
        bgcolor=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        expand=True,
    )
    txt_output = ft.TextField(
        label="Carpeta de salida (informe.md y resumen.csv)",
        value=str(Path.cwd() / "salida"),
        bgcolor=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        expand=True,
    )

    async def pick_folder(target_field: ft.TextField, append: bool = False) -> None:
        path = await ft.FilePicker().get_directory_path()
        if path:
            if append and target_field.value.strip():
                target_field.value = f"{target_field.value.strip()}; {path}"
            else:
                target_field.value = path
            page.update()

    status_text = ft.Text("Listo para auditar.", size=13, color=TEXT_MUTED)
    progress = ft.ProgressBar(visible=False, color=ACCENT, bgcolor=SURFACE)
    results_column = ft.Column(spacing=10)
    btn_open_out = ft.OutlinedButton(
        "Abrir carpeta de salida",
        icon=ft.Icons.FOLDER_OPEN,
        visible=False,
        on_click=lambda _: os.startfile(txt_output.value.strip()),
    )

    def verdict_color(veredicto: str) -> str:
        if "YA EXISTE" in veredicto:
            return ft.Colors.RED_400
        if "PARCIAL" in veredicto:
            return ft.Colors.AMBER_400
        return ft.Colors.GREEN_400

    def render_report(report: AuditReport) -> None:
        results_column.controls.clear()
        if not report.resultados:
            results_column.controls.append(
                ft.Text(
                    "No se encontraron archivos evaluables en la carpeta de candidatas.",
                    color=ft.Colors.AMBER_300,
                )
            )
        for res in report.resultados:
            color = verdict_color(res.veredicto)
            top_files = "\n".join(
                f"• {rk.media_pct:.1f}% ({rk.items_coinciden} ítems) — {rk.ruta}"
                for rk in res.ranking[:3]
            ) or "Sin coincidencias relevantes."

            results_column.controls.append(
                ft.Container(
                    padding=16,
                    border_radius=10,
                    bgcolor=SURFACE,
                    border=ft.Border.all(1, BORDER),
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(res.nombre, weight=ft.FontWeight.BOLD, size=15),
                                    ft.Container(
                                        padding=8,
                                        border_radius=6,
                                        bgcolor=ft.Colors.with_opacity(0.15, color),
                                        content=ft.Text(
                                            f"{res.cobertura_global_pct:.1f}% · {res.veredicto}",
                                            color=color,
                                            weight=ft.FontWeight.BOLD,
                                            size=12,
                                        ),
                                    ),
                                ],
                            ),
                            ft.Text(
                                f"Ítems coincidentes: {res.items_coinciden} de {res.total_items}",
                                size=12,
                                color=TEXT_MUTED,
                            ),
                            ft.Text(top_files, size=12, selectable=True),
                        ],
                    ),
                )
            )
        btn_open_out.visible = True
        page.update()

    async def on_run_click(_) -> None:
        cand_path = Path(txt_candidates.value.strip())
        repo_paths = [Path(p.strip()) for p in txt_repo.value.split(";") if p.strip()]
        out_path = Path(txt_output.value.strip() or "./salida")

        if not txt_candidates.value.strip() or not cand_path.exists():
            status_text.value = "Error: selecciona una carpeta de candidatas válida."
            status_text.color = ft.Colors.RED_400
            page.update()
            return

        if not repo_paths or not any(p.exists() for p in repo_paths):
            status_text.value = "Error: selecciona al menos una carpeta de repositorio válida."
            status_text.color = ft.Colors.RED_400
            page.update()
            return

        btn_run.disabled = True
        btn_open_out.visible = False
        progress.visible = True
        status_text.color = ACCENT
        status_text.value = "Iniciando auditoría..."
        results_column.controls.clear()
        page.update()

        try:
            config = AuditConfig(
                candidates_dir=cand_path,
                repo_dirs=repo_paths,
                output_dir=out_path,
            )

            def on_prog(msg: str) -> None:
                status_text.value = msg
                page.update()

            report = await asyncio.to_thread(run_audit, config, on_prog, True)
            status_text.value = (
                f"Completado: {report.archivos_repo} archivos indexados, "
                f"{len(report.resultados)} candidatas evaluadas."
            )
            status_text.color = ft.Colors.GREEN_400
            render_report(report)
        except Exception as ex:
            status_text.value = f"Error: {ex}"
            status_text.color = ft.Colors.RED_400
        finally:
            btn_run.disabled = False
            progress.visible = False
            page.update()

    btn_run = ft.Button(
        "Ejecutar Auditoría",
        icon=ft.Icons.PLAY_ARROW,
        bgcolor=ACCENT,
        color="#FFFFFF",
        on_click=on_run_click,
    )

    header = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.Column(
                spacing=4,
                controls=[
                    ft.Text("Spec-Audit", size=26, weight=ft.FontWeight.BOLD),
                    ft.Text(
                        "Auditoría determinística de especificaciones técnicas (BM25Okapi + IDF + Anclas).",
                        size=13,
                        color=TEXT_MUTED,
                    ),
                ],
            ),
            ft.OutlinedButton(
                "Acerca de",
                icon=ft.Icons.INFO_OUTLINE,
                on_click=open_about,
            ),
        ],
    )

    page.add(
        header,
        ft.Divider(height=20, color=BORDER),
        ft.Row([
            txt_candidates,
            ft.IconButton(ft.Icons.FOLDER, icon_color=ACCENT, on_click=lambda _: page.run_task(pick_folder, txt_candidates)),
        ]),
        ft.Row([
            txt_repo,
            ft.IconButton(
                ft.Icons.CREATE_NEW_FOLDER,
                icon_color=ACCENT,
                tooltip="Agregar carpeta de repo",
                on_click=lambda _: page.run_task(pick_folder, txt_repo, True),
            ),
        ]),
        ft.Row([
            txt_output,
            ft.IconButton(ft.Icons.FOLDER, icon_color=ACCENT, on_click=lambda _: page.run_task(pick_folder, txt_output)),
        ]),
        ft.Row([btn_run, btn_open_out], spacing=12),
        progress,
        status_text,
        ft.Divider(height=16, color=BORDER),
        results_column,
        ft.Divider(height=16, color=BORDER),
        ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Text("Spec-Audit v0.2.0", size=11, color=TEXT_MUTED),
                ft.Text("by Linares.IT", size=11, weight=ft.FontWeight.W_500, color=ACCENT),
            ],
        ),
    )
    page.update()


def main() -> None:
    ft.run(build_app)


if __name__ == "__main__":
    main()