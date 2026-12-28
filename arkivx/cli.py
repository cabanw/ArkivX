"""ArkivX command-line interface.

Usage:
    python -m arkivx.cli scan <folder> [--json]
    python -m arkivx.cli dupes <folder> [--json]
    python -m arkivx.cli organize <folder> [--dry-run | --apply]
    python -m arkivx.cli trash-dupes <folder> [--apply]
    python -m arkivx.cli undo
    python -m arkivx.cli history

Nothing is moved or removed without --apply: everything is a dry run by
default.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import core

# Internal session types stored in historial.json (kept for compatibility)
# and how they are shown to the user.
TIPO_SESION = {"organizar": "organize", "duplicados": "duplicates"}


def _n(n: int, word: str = "file") -> str:
    """'1 file', '2 files'."""
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _tipo(sesion) -> str:
    return TIPO_SESION.get(sesion.get("tipo"), sesion.get("tipo", "?"))


def _errores(errores) -> None:
    for error in errores or []:
        ruta = error.get("ruta") or error.get("origen") or "?"
        print(f"  ⚠ Skipped: {ruta} — {error.get('error', '')}", file=sys.stderr)


def _omitidas(omitidas) -> None:
    if omitidas:
        print(f"\n({len(omitidas)} folders skipped: hidden, system, "
              "application folders or links.)")


def cmd_scan(args) -> int:
    resultado = core.escanear(args.carpeta)
    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        return 0
    print(f"Folder: {resultado['carpeta']}")
    print(f"Files: {resultado['total_archivos']}  "
          f"Total size: {core.formato_tamano(resultado['total_bytes'])}")
    print("\nBy category:")
    for categoria in core.ORDEN_CATEGORIAS:
        datos = resultado["por_categoria"][categoria]
        if datos["archivos"]:
            print(f"  {categoria:<14} {_n(datos['archivos']):>11}   "
                  f"{core.formato_tamano(datos['bytes'])}")
    print("\nBy extension (largest first):")
    for ext, datos in resultado["por_extension"].items():
        print(f"  {ext:<14} {_n(datos['archivos']):>11}   "
              f"{core.formato_tamano(datos['bytes'])}")
    _omitidas(resultado["omitidas"])
    _errores(resultado["errores"])
    return 0


def cmd_dupes(args) -> int:
    resultado = core.encontrar_duplicados(args.carpeta)
    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        return 0
    _mostrar_duplicados(resultado)
    _omitidas(resultado["omitidas"])
    _errores(resultado["errores"])
    return 0


def _mostrar_duplicados(resultado) -> None:
    print(f"Folder: {resultado['carpeta']}")
    if not resultado["grupos"]:
        print("No duplicates found. 🎉")
        return
    for i, grupo in enumerate(resultado["grupos"], 1):
        tamano = core.formato_tamano(grupo["tamano"])
        print(f"\nGroup {i}: {len(grupo['archivos'])} copies of {tamano} "
              f"({core.formato_tamano(grupo['espacio_recuperable'])} recoverable)")
        for archivo in grupo["archivos"]:
            print(f"  {_marca(archivo, grupo):<12} {archivo['ruta']}")
    print(f"\nDuplicate groups: {resultado['total_grupos']}  "
          f"Removal candidates: {resultado['total_candidatos']}  "
          f"Recoverable space: "
          f"{core.formato_tamano(resultado['espacio_recuperable'])}")
    if any(a["protegido"] for g in resultado["grupos"] for a in g["archivos"]):
        print("🔒 = inside a project/package (.git, package.json, "
              "solution.xml…): never removed.")


def _marca(archivo, grupo) -> str:
    if archivo.get("protegido"):
        return "🔒 protected"
    if archivo["ruta"] == grupo["conservar"]:
        return "✓ keep"
    return "✗ candidate"


def cmd_organize(args) -> int:
    plan = core.plan_organizar(args.carpeta)
    if not plan["movimientos"]:
        print("There are no loose files to organize at the top of this folder.")
        _errores(plan["errores"])
        return 0
    print(f"Organization plan for: {plan['carpeta']}")
    for mov in plan["movimientos"]:
        print(f"  [{mov['categoria']}] {mov['origen']}  ->  {mov['destino']}")
    print(f"\nTotal: {_n(len(plan['movimientos']))}.")
    _errores(plan["errores"])
    if not args.apply:
        print("\nDRY RUN: nothing was moved. "
              "To apply the plan: organize <folder> --apply")
        return 0
    resultado = core.aplicar_plan(plan)
    print(f"\n✔ Applied: {_n(len(resultado['movimientos']))} moved.")
    _errores(resultado["errores"])
    if resultado["sesion"]:
        print(f"Session saved to history (id {resultado['sesion']['id']}). "
              "You can revert it with: undo")
    return 0


def cmd_trash_dupes(args) -> int:
    resultado = core.encontrar_duplicados(args.carpeta)
    _mostrar_duplicados(resultado)
    _errores(resultado["errores"])
    if not resultado["total_candidatos"]:
        if resultado["grupos"]:
            print("\nAll copies are protected: there is nothing to remove.")
        return 0
    if core.es_raiz_unidad_datos(resultado["carpeta"]):
        print("\nDrive root: duplicates can only be found here, not "
              "removed. Choose a subfolder and run again.")
        return 0 if not args.apply else 1
    if not args.apply:
        print("\nDRY RUN: nothing was removed. Files marked as "
              "\"candidate\" are the ones that would be removed.")
        print("To remove them: trash-dupes <folder> --apply "
              "(they go to the Recycle Bin if send2trash is installed; "
              "otherwise to the quarantine in ~/.arkivx).")
        return 0
    salida = core.eliminar_duplicados(resultado)
    print(f"\n✔ Removed: {_n(len(salida['registros']), 'duplicate')}.")
    for registro in salida["registros"]:
        if registro["metodo"] == "papelera":
            print(f"  Recycle Bin: {registro['origen']}")
        else:
            print(f"  Quarantine:  {registro['origen']}  ->  {registro['destino']}")
    _errores(salida["errores"])
    if salida["sesion"]:
        print(f"Session saved to history (id {salida['sesion']['id']}).")
    return 0


def cmd_undo(args) -> int:
    resultado = core.deshacer()
    if not resultado["ok"]:
        print(resultado["mensaje"])
        return 0
    sesion = resultado["sesion"]
    print(f"Session undone: {_tipo(sesion)} from {sesion['fecha']} "
          f"(id {sesion['id']}).")
    for rev in resultado["revertidos"]:
        print(f"  ↩ {rev['de']}  ->  {rev['a']}")
    for nota in resultado["notas"]:
        print(f"  ⚠ {nota}")
    _errores(resultado["errores"])
    print(f"Total reverted: {_n(len(resultado['revertidos']))}.")
    if not resultado["completa"]:
        print("Some files could not be reverted (in use or access "
              "denied). Close them and run again: undo")
        return 1
    return 0


def cmd_historial(args) -> int:
    historial = core.cargar_historial()
    if not historial["sesiones"]:
        print("The history is empty.")
        return 0
    for sesion in historial["sesiones"]:
        if sesion.get("deshecha"):
            estado = "undone"
        elif sesion.get("deshacer_parcial"):
            estado = "partly undone"
        else:
            estado = "active"
        print(f"  [{estado}] {sesion['fecha']}  {_tipo(sesion):<10} "
              f"{len(sesion.get('movimientos', []))} moves  "
              f"folder: {sesion.get('carpeta')}  (id {sesion['id']})")
    return 0


def main(argv=None) -> int:
    # Con salida redirigida en Windows (cp1252) los símbolos ⚠ ✔ ↩ 🎉
    # harían fallar print(); se sustituyen en lugar de reventar.
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(
        prog="arkivx",
        description="ArkivX — organize your files and clean up duplicates. "
                    "Every file in its place.",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("scan", help="Analyze a folder.")
    p.add_argument("carpeta", metavar="folder")
    p.add_argument("--json", action="store_true", help="JSON output.")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("dupes", help="Find duplicates by content.")
    p.add_argument("carpeta", metavar="folder")
    p.add_argument("--json", action="store_true", help="JSON output.")
    p.set_defaults(func=cmd_dupes)

    p = sub.add_parser("organize",
                       help="Organize by file type (dry run by default).")
    p.add_argument("carpeta", metavar="folder")
    grupo = p.add_mutually_exclusive_group()
    grupo.add_argument("--dry-run", dest="apply", action="store_false",
                       help="Only show the plan (default).")
    grupo.add_argument("--apply", dest="apply", action="store_true",
                       help="Apply the planned moves.")
    p.set_defaults(func=cmd_organize, apply=False)

    p = sub.add_parser("trash-dupes",
                       help="Remove duplicates (dry run by default).")
    p.add_argument("carpeta", metavar="folder")
    p.add_argument("--apply", action="store_true",
                   help="Remove the candidates (Recycle Bin or quarantine).")
    p.set_defaults(func=cmd_trash_dupes)

    p = sub.add_parser("undo", help="Undo the last session.")
    p.set_defaults(func=cmd_undo)

    p = sub.add_parser("history", aliases=["historial"],
                       help="Show the session history.")
    p.set_defaults(func=cmd_historial)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
