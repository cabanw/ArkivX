"""ArkivX graphical interface (Tkinter, standard library).

On Windows nothing else is required: Tkinter ships with Python.
This module can be imported without a display or without Tk; the window
is only created when main() runs (python -m arkivx.app or
python arkivx/app.py).

Long operations (scan, find duplicates, move, remove, undo) run on a
worker thread so the window does not freeze. Tkinter is not thread-safe:
the worker only calls `core` and puts the result on a queue; the window
picks it up with `after()` and updates the widgets on the main thread.

Look and feel: if the optional `sv-ttk` package is installed, the window
uses the Windows 11 "Sun Valley" theme, light or dark following the
Windows setting. Without it, the standard ttk theme is used.
"""
from __future__ import annotations

import platform
import queue
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import quote

try:
    from arkivx import __version__, core
except ImportError:  # run as a loose script (python arkivx/app.py)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from arkivx import __version__, core

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:  # no Tk available (e.g. a server): importing still works
    tk = None

try:
    import sv_ttk  # optional: Windows 11 look
except ImportError:
    sv_ttk = None

APP_NAME = "ArkivX"
PUBLISHER = "WC Developer-US"
SUPPORT_EMAIL = "info@wcdeveloper-us.com"
URL_GUIDE = "https://wcdeveloper-us.com/arkivx/"
URL_PRIVACY = "https://wcdeveloper-us.com/arkivx/privacy.html"
URL_SUPPORT = "https://wcdeveloper-us.com/arkivx/support.html"

# Internal session types stored in historial.json (kept for compatibility
# with existing histories) and how they are shown to the user.
SESSION_TYPES = {"organizar": "organize", "duplicados": "duplicates"}


def count(n: int, word: str = "file") -> str:
    """'1 file', '2 files'."""
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def dark_title_bar(window) -> None:
    """Ask Windows 10/11 to draw the window title bar in dark mode.
    Does nothing on other systems or if the call is not supported."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        valor = ctypes.c_int(1)
        for atributo in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, atributo, ctypes.byref(valor),
                    ctypes.sizeof(valor)) == 0:
                break
    except Exception:  # cosmetic only: never block the app
        pass


def enable_dpi_awareness() -> str:
    """Make the window sharp on high-DPI screens (125 %, 150 %...).

    The MSIX build declares PerMonitorV2 in ArkivX.exe's manifest. Tk 8.6
    does not redraw itself when a window moves to a monitor with another
    scale, so the windows of this thread are made *system* DPI aware: they
    are drawn sharp at the main display's scale and Windows only rescales
    them on a monitor with a different scale. Must run before tk.Tk().
    Returns the method used ("thread", "process", "legacy" or "none").
    Never raises.
    """
    if sys.platform != "win32":
        return "none"
    try:
        import ctypes
        user32 = ctypes.windll.user32
        try:  # Windows 10 1607+
            fn = user32.SetThreadDpiAwarenessContext
            fn.restype = ctypes.c_void_p
            fn.argtypes = [ctypes.c_void_p]
            if fn(ctypes.c_void_p(-2)):  # DPI_AWARENESS_CONTEXT_SYSTEM_AWARE
                return "thread"
        except AttributeError:
            pass
        try:  # Windows 8.1+
            if ctypes.windll.shcore.SetProcessDpiAwareness(1) == 0:
                return "process"
        except (AttributeError, OSError):
            pass
        if user32.SetProcessDPIAware():
            return "legacy"
    except Exception:  # cosmetic only: never block the app
        pass
    return "none"


def ui_scale(window) -> float:
    """Screen scale relative to 100 % (96 DPI): 1.0, 1.25, 1.5... Used to
    size what Tk does not scale by itself (window size, columns, rows)."""
    try:
        return max(1.0, round(window.winfo_fpixels("1i") / 96.0, 2))
    except Exception:
        return 1.0


def windows_dark_mode() -> bool:
    """True if Windows apps are set to dark mode. False elsewhere or if the
    setting cannot be read."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return value == 0
    except OSError:
        return False


def bug_report_mailto() -> str:
    """mailto: link for "Report a Bug". It only includes the app and
    Windows versions: never file names or paths from the user's PC."""
    subject = f"{APP_NAME} bug report (v{__version__})"
    body = (
        "Please describe what happened:\n\n"
        "1. What were you trying to do?\n\n"
        "2. What happened instead?\n\n"
        "3. Can you make it happen again? How?\n\n"
        "-----\n"
        f"{APP_NAME} version: {__version__}\n"
        f"System: {platform.platform()}\n"
        "(No file names or folder paths are included automatically.)\n"
    )
    return f"mailto:{SUPPORT_EMAIL}?subject={quote(subject)}&body={quote(body)}"


class ArkivXApp:
    """Main window: analysis, duplicates and organization."""

    def __init__(self, raiz):
        self.raiz = raiz
        self.raiz.title(f"{APP_NAME} — Every file in its place")
        self.escala = ui_scale(raiz)
        # Designed at 1040x660 (100 %), never larger than 90 % of the screen.
        ancho = min(self._px(1040), int(raiz.winfo_screenwidth() * 0.9))
        alto = min(self._px(660), int(raiz.winfo_screenheight() * 0.85))
        self.raiz.geometry(f"{ancho}x{alto}")
        self.raiz.minsize(self._px(760), self._px(480))
        self.raiz.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.oscuro = windows_dark_mode()
        if sv_ttk is not None:
            sv_ttk.set_theme("dark" if self.oscuro else "light")
        if self.escala > 1.0:
            self._escalar_fuentes()
            # ttk does not scale the Treeview row height either.
            estilo = ttk.Style(self.raiz)
            try:
                alto = int(estilo.lookup("Treeview", "rowheight") or 20)
            except (tk.TclError, ValueError):
                alto = 20
            estilo.configure("Treeview", rowheight=self._px(alto))

        self.carpeta = tk.StringVar()
        self.estado = tk.StringVar(
            value="Choose a folder to get started. "
                  "Nothing is moved or removed without your confirmation."
        )
        self.resultado_dupes = None
        self.plan = None

        self._cola = queue.Queue()
        self._ocupado = False
        self._botones = []
        self._construir()
        if self.oscuro and sv_ttk is not None:
            # After the window is drawn, so the theme is already in place.
            self.raiz.after(150, lambda: dark_title_bar(self.raiz))

    def _escalar_fuentes(self):
        """sv-ttk sizes its fonts in pixels (negative sizes), which Tk does
        not scale with the screen DPI: scale them by hand."""
        from tkinter import font as tkfont
        for nombre in tkfont.names(self.raiz):
            if not nombre.startswith("SunValley"):
                continue
            fuente = tkfont.nametofont(nombre, root=self.raiz)
            tamano = int(fuente.cget("size"))
            if tamano < 0:
                fuente.configure(size=-self._px(-tamano))

    def _px(self, valor: int) -> int:
        """Pixels designed at 100 % scaled to this screen."""
        return int(round(valor * self.escala))

    # -- Building the interface -------------------------------------------
    def _menu_ayuda(self, padre):
        """Help ▾ button (a themed button instead of a native menu bar,
        which Windows always draws light)."""
        boton = ttk.Menubutton(padre, text="Help")
        ayuda = tk.Menu(boton, tearoff=False)
        ayuda.add_command(label="User Guide",
                          command=lambda: webbrowser.open(URL_GUIDE))
        ayuda.add_command(label="Report a Bug…", command=self._reportar_bug)
        ayuda.add_command(label="Support",
                          command=lambda: webbrowser.open(URL_SUPPORT))
        ayuda.add_command(label="Privacy Policy",
                          command=lambda: webbrowser.open(URL_PRIVACY))
        ayuda.add_separator()
        ayuda.add_command(label=f"About {APP_NAME}", command=self._acerca_de)
        boton["menu"] = ayuda
        return boton

    def _boton(self, padre, texto, comando, acento=False, **pack):
        boton = ttk.Button(padre, text=texto, command=comando)
        if acento and sv_ttk is not None:
            boton.configure(style="Accent.TButton")
        boton.pack(side="left", **pack)
        self._botones.append(boton)
        return boton

    def _construir(self):
        superior = ttk.Frame(self.raiz, padding=(12, 12, 12, 6))
        superior.pack(fill="x")
        ttk.Label(superior, text="Folder:").pack(side="left")
        ttk.Entry(superior, textvariable=self.carpeta, width=70).pack(
            side="left", fill="x", expand=True, padx=8
        )
        self._boton(superior, "Browse…", self._seleccionar)
        self._boton(superior, "Scan", self._escanear, acento=True,
                    padx=(8, 0))

        acciones = ttk.Frame(self.raiz, padding=(12, 0, 12, 6))
        acciones.pack(fill="x")
        self._boton(acciones, "Find Duplicates", self._buscar_duplicados)
        self._boton(acciones, "Remove Duplicates",
                    self._eliminar_duplicados, padx=(8, 0))
        ttk.Separator(acciones, orient="vertical").pack(
            side="left", fill="y", padx=12)
        self._boton(acciones, "Preview Organization", self._generar_plan)
        self._boton(acciones, "Apply Plan", self._aplicar_plan, padx=(8, 0))
        ttk.Separator(acciones, orient="vertical").pack(
            side="left", fill="y", padx=12)
        self._boton(acciones, "Undo Last Session", self._deshacer)
        self._menu_ayuda(acciones).pack(side="right")

        self.pestanas = ttk.Notebook(self.raiz)
        self.pestanas.pack(fill="both", expand=True, padx=12, pady=6)

        self.txt_diagnostico = self._pestana_texto("Overview")
        self.tree_dupes = self._pestana_arbol(
            "Duplicates", ("file", "size", "action")
        )
        self.tree_plan = self._pestana_arbol(
            "Organization Plan", ("file", "category", "destination")
        )

        ttk.Label(self.raiz, textvariable=self.estado,
                  padding=(12, 6, 12, 10)).pack(fill="x", side="bottom")

    def _pestana_texto(self, titulo):
        marco = ttk.Frame(self.pestanas)
        texto = tk.Text(marco, wrap="word", borderwidth=0,
                        highlightthickness=0, padx=10, pady=8,
                        font=("Consolas", 10))
        if self.oscuro and sv_ttk is not None:
            texto.configure(background="#1c1c1c", foreground="#fafafa",
                            insertbackground="#fafafa")
        barra = ttk.Scrollbar(marco, orient="vertical", command=texto.yview)
        texto.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        texto.pack(fill="both", expand=True)
        self.pestanas.add(marco, text=titulo)
        return texto

    def _pestana_arbol(self, titulo, columnas):
        marco = ttk.Frame(self.pestanas)
        arbol = ttk.Treeview(marco, columns=columnas, show="headings")
        for columna in columnas:
            arbol.heading(columna, text=columna.capitalize())
            arbol.column(columna,
                         width=self._px(300 if columna != "size" else 90))
        barra = ttk.Scrollbar(marco, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        arbol.pack(fill="both", expand=True)
        self.pestanas.add(marco, text=titulo)
        return arbol

    # -- Background work ----------------------------------------------------
    def _en_segundo_plano(self, mensaje, funcion, al_terminar):
        """Run funcion() on a thread; al_terminar(result) then runs on the
        window thread. Buttons stay disabled meanwhile so two operations
        cannot run at the same time."""
        if self._ocupado:
            return
        self._ocupado = True
        for boton in self._botones:
            boton.state(["disabled"])
        self.estado.set(mensaje)
        self.raiz.config(cursor="watch")

        def trabajo():
            try:
                salida = ("ok", funcion())
            except Exception as exc:  # shown in the window, never lost
                salida = ("error", exc)
            self._cola.put((salida, al_terminar))

        threading.Thread(target=trabajo, daemon=True).start()
        self.raiz.after(100, self._revisar_cola)

    def _revisar_cola(self):
        try:
            (tipo, valor), al_terminar = self._cola.get_nowait()
        except queue.Empty:
            self.raiz.after(100, self._revisar_cola)
            return
        self._ocupado = False
        for boton in self._botones:
            boton.state(["!disabled"])
        self.raiz.config(cursor="")
        if tipo == "error":
            self.estado.set("The operation did not complete.")
            messagebox.showerror(APP_NAME, str(valor))
            return
        al_terminar(valor)

    def _cerrar(self):
        if self._ocupado:
            messagebox.showwarning(
                APP_NAME,
                "An operation is still running. Wait for it to finish "
                "before closing so no files are left half-moved.",
            )
            return
        self.raiz.destroy()

    # -- Help menu ------------------------------------------------------------
    def _reportar_bug(self):
        if not webbrowser.open(bug_report_mailto()):
            messagebox.showinfo(
                APP_NAME,
                f"Please email {SUPPORT_EMAIL} and tell us what happened.\n\n"
                f"{APP_NAME} version: {__version__}",
            )

    def _acerca_de(self):
        messagebox.showinfo(
            f"About {APP_NAME}",
            f"{APP_NAME} {__version__}\n"
            "Every file in its place.\n\n"
            f"Published by {PUBLISHER}\n"
            f"Support: {SUPPORT_EMAIL}\n\n"
            "ArkivX runs entirely on your PC. It does not collect, send "
            "or share any data.",
        )

    # -- Actions -------------------------------------------------------------
    def _seleccionar(self):
        elegida = filedialog.askdirectory(title="Choose a folder")
        if elegida:
            self.carpeta.set(elegida)
            self.resultado_dupes = None
            self.plan = None
            self._limpiar(self.tree_dupes)
            self._limpiar(self.tree_plan)
            self._escanear()

    def _carpeta_valida(self):
        carpeta = self.carpeta.get().strip()
        if not carpeta:
            messagebox.showwarning(APP_NAME, "Choose a folder first.")
            return None
        return carpeta

    @staticmethod
    def _limpiar(arbol):
        for fila in arbol.get_children():
            arbol.delete(fila)

    def _escanear(self):
        carpeta = self._carpeta_valida()
        if carpeta:
            self._en_segundo_plano(
                "Scanning…", lambda: core.escanear(carpeta),
                self._mostrar_diagnostico,
            )

    def _mostrar_diagnostico(self, resultado):
        lineas = [
            f"Folder: {resultado['carpeta']}",
            f"Files: {resultado['total_archivos']}   "
            f"Total size: {core.formato_tamano(resultado['total_bytes'])}",
            "",
            "By category:",
        ]
        for categoria in core.ORDEN_CATEGORIAS:
            datos = resultado["por_categoria"][categoria]
            if datos["archivos"]:
                lineas.append(
                    f"  {categoria:<14} {count(datos['archivos']):>11}   "
                    f"{core.formato_tamano(datos['bytes'])}"
                )
        lineas.append("")
        lineas.append("By extension:")
        for ext, datos in resultado["por_extension"].items():
            lineas.append(
                f"  {ext:<14} {count(datos['archivos']):>11}   "
                f"{core.formato_tamano(datos['bytes'])}"
            )
        if resultado["omitidas"]:
            lineas.append("")
            lineas.append(
                f"Skipped folders ({len(resultado['omitidas'])}): hidden, "
                "system, application folders or links."
            )
            for omitida in resultado["omitidas"][:50]:
                lineas.append(f"  {omitida['ruta']} — {omitida['motivo']}")
        if resultado["errores"]:
            lineas.append("")
            lineas.append("Skipped (access denied or in use):")
            for error in resultado["errores"]:
                lineas.append(f"  {error['ruta']} — {error['error']}")
        self.txt_diagnostico.delete("1.0", "end")
        self.txt_diagnostico.insert("1.0", "\n".join(lineas))
        self.pestanas.select(0)
        self.estado.set(
            f"Scan complete: {count(resultado['total_archivos'])}, "
            f"{core.formato_tamano(resultado['total_bytes'])}."
        )

    def _buscar_duplicados(self):
        carpeta = self._carpeta_valida()
        if carpeta:
            self._en_segundo_plano(
                "Finding duplicates (this can take a while in large "
                "folders)…",
                lambda: core.encontrar_duplicados(carpeta),
                self._mostrar_duplicados,
            )

    def _mostrar_duplicados(self, resultado):
        self.resultado_dupes = resultado
        self._limpiar(self.tree_dupes)
        for i, grupo in enumerate(resultado["grupos"], 1):
            for archivo in grupo["archivos"]:
                if archivo.get("protegido"):
                    accion = "🔒 protected (project)"
                elif archivo["ruta"] == grupo["conservar"]:
                    accion = "✓ keep"
                else:
                    accion = "✗ removal candidate"
                self.tree_dupes.insert(
                    "", "end",
                    values=(archivo["ruta"],
                            core.formato_tamano(grupo["tamano"]),
                            f"Group {i} — {accion}"),
                )
        self.pestanas.select(1)
        self.estado.set(
            f"Duplicates: {count(resultado['total_grupos'], 'group')}, "
            f"{count(resultado['total_candidatos'], 'candidate')}, "
            f"recoverable space: "
            f"{core.formato_tamano(resultado['espacio_recuperable'])}. "
            "Review the list before removing anything."
        )

    def _generar_plan(self):
        carpeta = self._carpeta_valida()
        if carpeta:
            self._en_segundo_plano(
                "Building the plan…", lambda: core.plan_organizar(carpeta),
                self._mostrar_plan,
            )

    def _mostrar_plan(self, plan):
        self.plan = plan
        self._limpiar(self.tree_plan)
        for mov in plan["movimientos"]:
            self.tree_plan.insert(
                "", "end",
                values=(mov["origen"], mov["categoria"], mov["destino"]),
            )
        self.pestanas.select(2)
        mensaje = (f"Plan ready (preview): "
                   f"{count(len(plan['movimientos']), 'move')}. Nothing has been moved yet; review it and click "
                   "\"Apply Plan\".")
        if plan["errores"]:
            mensaje += (f" {count(len(plan['errores']))} not included "
                        "in the plan.")
        self.estado.set(mensaje)

    def _aplicar_plan(self):
        if not self.plan or not self.plan["movimientos"]:
            messagebox.showwarning(
                APP_NAME, "Preview the organization plan first.")
            return
        plan = self.plan
        if not messagebox.askyesno(
            APP_NAME,
            f"Apply the plan in\n{plan['carpeta']}?\n\n"
            f"{count(len(plan['movimientos']))} will be moved into their "
            "category folders. You can undo this with \"Undo Last "
            "Session\".",
        ):
            return
        self.plan = None
        self._limpiar(self.tree_plan)
        self._en_segundo_plano(
            "Moving files…", lambda: core.aplicar_plan(plan),
            self._plan_aplicado,
        )

    def _plan_aplicado(self, resultado):
        mensaje = (f"Plan applied: {count(len(resultado['movimientos']))} "
                   "moved.")
        if resultado["errores"]:
            mensaje += f" {len(resultado['errores'])} could not be moved."
            messagebox.showwarning(APP_NAME, self._resumen_errores(
                mensaje, resultado["errores"]))
        self._escanear()
        self.estado.set(mensaje)

    def _eliminar_duplicados(self):
        if not self.resultado_dupes or not self.resultado_dupes["grupos"]:
            messagebox.showwarning(
                APP_NAME, "Find duplicates in the folder first.")
            return
        resultado = self.resultado_dupes
        total = resultado["total_candidatos"]
        if not total:
            messagebox.showinfo(
                APP_NAME, "There is nothing to remove: every copy is "
                          "inside a protected project.")
            return
        if core.es_raiz_unidad_datos(resultado["carpeta"]):
            messagebox.showwarning(
                APP_NAME, "At the root of a drive, duplicates can only be "
                          "found, not removed. Choose a subfolder and "
                          "search again.")
            return
        if not messagebox.askyesno(
            APP_NAME,
            f"Remove {count(total, 'duplicate')} in\n{resultado['carpeta']}?\n\n"
            "The copy marked \"keep\" is never touched, and every file is "
            "checked again before it is removed. " + self._destino_duplicados(),
        ):
            return
        self.resultado_dupes = None
        self._limpiar(self.tree_dupes)
        self._en_segundo_plano(
            "Checking and removing duplicates…",
            lambda: core.eliminar_duplicados(resultado),
            self._duplicados_eliminados,
        )

    @staticmethod
    def _destino_duplicados():
        try:
            import send2trash  # noqa: F401  (same check core uses)
            hay_papelera = True
        except ImportError:
            hay_papelera = False
        if hay_papelera:
            return ("Removed copies go to the Recycle Bin (restore them "
                    "from there if needed).")
        return ("Removed copies go to the ArkivX quarantine, and \"Undo "
                "Last Session\" can restore them.")

    def _duplicados_eliminados(self, resultado):
        mensaje = (f"Duplicates removed: {len(resultado['registros'])}. "
                   f"Skipped or failed: {len(resultado['errores'])}.")
        if resultado["errores"]:
            messagebox.showwarning(APP_NAME, self._resumen_errores(
                mensaje, resultado["errores"]))
        self._escanear()
        self.estado.set(mensaje)

    def _deshacer(self):
        self._en_segundo_plano(
            "Undoing the last session…", core.deshacer, self._deshecho)

    def _deshecho(self, resultado):
        if not resultado["ok"]:
            messagebox.showinfo(APP_NAME, resultado["mensaje"])
            return
        sesion = resultado["sesion"]
        tipo = SESSION_TYPES.get(sesion.get("tipo"), sesion.get("tipo", "?"))
        mensaje = (f"Session undone ({tipo} from {sesion['fecha']}): "
                   f"{count(len(resultado['revertidos']))} restored.")
        if resultado["notas"]:
            mensaje += "\n\n" + "\n".join(resultado["notas"][:20])
        if not resultado["completa"]:
            mensaje = self._resumen_errores(
                mensaje + "\n\nSome files could not be restored (in use or "
                "access denied). Close them and click Undo again.",
                resultado["errores"],
            )
        messagebox.showinfo(APP_NAME, mensaje)
        primera = mensaje.split("\n")[0]
        if self.carpeta.get().strip():
            self._escanear()
        self.estado.set(primera)

    @staticmethod
    def _resumen_errores(mensaje, errores, maximo=10):
        lineas = [mensaje, ""]
        for error in errores[:maximo]:
            lineas.append(f"• {error.get('ruta', '?')}: {error.get('error', '')}")
        if len(errores) > maximo:
            lineas.append(f"… and {len(errores) - maximo} more.")
        return "\n".join(lineas)


def main() -> int:
    if tk is None:
        print("ArkivX needs Tkinter for its window, and it is not "
              "available in this Python. Use the CLI: python -m arkivx.cli",
              file=sys.stderr)
        return 1
    enable_dpi_awareness()
    ventana = tk.Tk()
    ArkivXApp(ventana)
    ventana.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
