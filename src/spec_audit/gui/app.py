from __future__ import annotations

import asyncio
import os
from pathlib import Path

import flet as ft

from spec_audit.core.engine import AuditConfig, AuditReport, run_audit


def build_app(page: ft.Page) -> None:
    page.title = "Spec-Audit | Auditoría de Especificaciones (BM25)"
    page.theme_mode = ft.ThemeMode.DARK
    page.window.width = 960
    page.window.height = 720
    page.padding = 24
    page.scroll = ft.ScrollMode.AUTO

    txt_candidates = ft.TextField(
        label="Carpeta de specs candidatas",
        hint_text=r"Ej: C:\LAB\comparador-specs\candidatas",
        expand=True,
    )
    txt_repo = ft.TextField(
        label="Carpetas del repositorio (separadas por ;)",
        hint_text=r"Ej: C:\repo\spec; C:\repo\docs\decisiones",
        expand=True,
    )
    txt_output = ft.TextField(
        label="Carpeta de salida (informe.md y resumen.csv)",
        value=str(Path.cwd() / "salida"),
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

    status_text = ft.Text("Listo para auditar.", size=13, color=ft.Colors.GREY_400)
    progress = ft.ProgressBar(visible=False)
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
                ft.Card(
                    content=ft.Container(
                        padding=16,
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
                                    color=ft.Colors.GREY_400,
                                ),
                                ft.Text(top_files, size=12, selectable=True),
                            ],
                        ),
                    )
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
        status_text.color = ft.Colors.BLUE_300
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
        on_click=on_run_click,
    )

    page.add(
        ft.Text("Spec-Audit", size=26, weight=ft.FontWeight.BOLD),
        ft.Text(
            "Auditoría determinística de especificaciones técnicas (BM25Okapi + IDF + Anclas).",
            size=13,
            color=ft.Colors.GREY_400,
        ),
        ft.Divider(height=20),
        ft.Row([
            txt_candidates,
            ft.IconButton(ft.Icons.FOLDER, on_click=lambda _: page.run_task(pick_folder, txt_candidates)),
        ]),
        ft.Row([
            txt_repo,
            ft.IconButton(
                ft.Icons.CREATE_NEW_FOLDER,
                tooltip="Agregar carpeta de repo",
                on_click=lambda _: page.run_task(pick_folder, txt_repo, True),
            ),
        ]),
        ft.Row([
            txt_output,
            ft.IconButton(ft.Icons.FOLDER, on_click=lambda _: page.run_task(pick_folder, txt_output)),
        ]),
        ft.Row([btn_run, btn_open_out], spacing=12),
        progress,
        status_text,
        ft.Divider(height=16),
        results_column,
    )


def main() -> None:
    ft.run(build_app)


if __name__ == "__main__":
    main()