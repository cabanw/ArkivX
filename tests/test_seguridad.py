"""Pruebas de seguridad de Deshacer (ROADMAP #24): historial.json manipulado.

historial.json lo puede editar cualquier proceso con permisos del usuario.
Deshacer no debe mover nada fuera de la carpeta de la sesión ni sacar
archivos de lugares que no sean la carpeta o la cuarentena de ArkivX.

Ejecutar desde la raíz del repositorio:
    python -m unittest discover -s tests -v
"""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from arkivx import core  # noqa: E402
from test_core import BaseTemporal  # noqa: E402


class TestHistorialManipulado(BaseTemporal):
    def setUp(self):
        super().setUp()
        self.fuera = self.trabajo.parent / "fuera"
        self.fuera.mkdir()

    def _editar_ultima_sesion(self, cambio):
        ruta = core.ruta_historial()
        historial = json.loads(ruta.read_text("utf-8"))
        cambio(historial["sesiones"][-1])
        ruta.write_text(json.dumps(historial), encoding="utf-8")

    def _organizar_un_archivo(self):
        origen = self.escribir("foto.jpg", b"x")
        core.aplicar_plan(core.plan_organizar(self.trabajo))
        self.assertFalse(origen.exists())
        return origen

    def test_origen_fuera_de_la_carpeta_se_rechaza(self):
        self._organizar_un_archivo()
        destino_malo = self.fuera / "robado.jpg"

        def cambio(sesion):
            sesion["movimientos"][0]["origen"] = str(destino_malo)
        self._editar_ultima_sesion(cambio)

        resultado = core.deshacer()
        self.assertFalse(destino_malo.exists())
        self.assertTrue(any("Skipped for safety" in n for n in resultado["notas"]))
        self.assertEqual(resultado["revertidos"], [])

    def test_origen_con_puntos_para_escapar_se_rechaza(self):
        self._organizar_un_archivo()
        escape = self.trabajo / ".." / "fuera" / "escape.jpg"

        def cambio(sesion):
            sesion["movimientos"][0]["origen"] = str(escape)
        self._editar_ultima_sesion(cambio)

        core.deshacer()
        self.assertFalse((self.fuera / "escape.jpg").exists())

    def test_archivo_actual_fuera_de_la_carpeta_no_se_mueve(self):
        self._organizar_un_archivo()
        victima = self.fuera / "importante.txt"
        victima.write_bytes(b"no tocar")

        def cambio(sesion):
            sesion["movimientos"][0]["destino"] = str(victima)
        self._editar_ultima_sesion(cambio)

        core.deshacer()
        self.assertTrue(victima.exists())
        self.assertEqual(victima.read_bytes(), b"no tocar")

    def test_carpeta_de_sesion_protegida_se_rechaza(self):
        self._organizar_un_archivo()

        def cambio(sesion):
            sesion["carpeta"] = str(self.home)  # carpeta personal: protegida
            sesion["movimientos"][0]["origen"] = str(self.home / "x.jpg")
        self._editar_ultima_sesion(cambio)

        resultado = core.deshacer()
        self.assertFalse((self.home / "x.jpg").exists())
        self.assertTrue(resultado["notas"])

    def test_duplicado_fuera_de_la_cuarentena_no_se_mueve(self):
        self.escribir("x.txt", b"igual")
        self.escribir("sub/x.txt", b"igual")
        core.eliminar_duplicados(core.encontrar_duplicados(self.trabajo))
        victima = self.fuera / "otro.txt"
        victima.write_bytes(b"no tocar")

        def cambio(sesion):
            sesion["movimientos"][0]["destino"] = str(victima)
        self._editar_ultima_sesion(cambio)

        core.deshacer()
        self.assertTrue(victima.exists())

    @unittest.skipUnless(hasattr(os, "symlink"), "sin enlaces simbólicos")
    def test_origen_dentro_de_un_enlace_que_sale_se_rechaza(self):
        self._organizar_un_archivo()
        enlace = self.trabajo / "atajo"
        try:
            os.symlink(self.fuera, enlace, target_is_directory=True)
        except OSError:
            self.skipTest("no se pueden crear enlaces en este sistema")

        def cambio(sesion):
            sesion["movimientos"][0]["origen"] = str(enlace / "foto.jpg")
        self._editar_ultima_sesion(cambio)

        core.deshacer()
        self.assertFalse((self.fuera / "foto.jpg").exists())

    def test_rechazado_no_bloquea_la_sesion(self):
        self._organizar_un_archivo()

        def cambio(sesion):
            sesion["movimientos"][0]["origen"] = str(self.fuera / "z.jpg")
        self._editar_ultima_sesion(cambio)

        primero = core.deshacer()
        self.assertTrue(primero["completa"])
        segundo = core.deshacer()
        self.assertEqual(segundo["mensaje"], "There are no sessions to undo.")

    def test_historial_legitimo_sigue_funcionando(self):
        origen = self._organizar_un_archivo()
        resultado = core.deshacer()
        self.assertTrue(resultado["completa"])
        self.assertTrue(origen.exists())
        self.assertEqual(resultado["notas"], [])


if __name__ == "__main__":
    unittest.main()
