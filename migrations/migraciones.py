"""
Ejecutor de migraciones de esquema de base de datos.

Este módulo expone una función para correr desde la app las migraciones que
normalmente se ejecutan manualmente desde los scripts `migrar_*.py`.
"""

import io
import sys
from contextlib import redirect_stderr, redirect_stdout

from .migrar_configuracion import main as migrar_configuracion
from .migrar_descuento_menu import main as migrar_descuento_menu
from .migrar_desempate import main as migrar_desempate
from .migrar_elegido import main as migrar_elegido
from .migrar_pagado import main as migrar_pagado
from .migrar_pagos_tarifas import main as migrar_pagos_tarifas
from .migrar_prioridad_no_cuenta import main as migrar_prioridad_no_cuenta
from .migrar_rol_general import main as migrar_rol_general
from .migrar_secuencias import main as migrar_secuencias
from .migrar_telefono_no_unico import main as migrar_telefono_no_unico


MIGRACIONES = [
    ("configuracion", migrar_configuracion),
    ("desempate", migrar_desempate),
    ("prioridad_no_cuenta", migrar_prioridad_no_cuenta),
    ("telefono_no_unico", migrar_telefono_no_unico),
    ("elegido", migrar_elegido),
    ("pagado", migrar_pagado),
    ("pagos_tarifas", migrar_pagos_tarifas),
    ("rol_general", migrar_rol_general),
    ("secuencias", migrar_secuencias),
    ("descuento_menu", migrar_descuento_menu),
]


def ejecutar_migraciones():
    """Ejecuta todas las migraciones registradas y devuelve un resumen."""
    resultados = []
    for nombre, funcion in MIGRACIONES:
        salida = io.StringIO()
        errores = io.StringIO()
        try:
            with redirect_stdout(salida), redirect_stderr(errores):
                funcion()
            resultados.append({
                "nombre": nombre,
                "ok": True,
                "mensaje": salida.getvalue().strip() or "Migración completada.",
                "error": errores.getvalue().strip(),
            })
        except Exception as exc:
            resultados.append({
                "nombre": nombre,
                "ok": False,
                "mensaje": salida.getvalue().strip(),
                "error": str(exc),
            })
    return resultados


def resumen_texto(resultados):
    """Devuelve un mensaje compacto con el resultado de las migraciones."""
    total = len(resultados)
    exitosas = sum(1 for r in resultados if r["ok"])
    lineas = [f"Migraciones: {exitosas}/{total} exitosas."]
    for r in resultados:
        estado = "✓" if r["ok"] else "✗"
        lineas.append(f"{estado} {r['nombre']}: {r['mensaje']}")
        if r["error"]:
            lineas.append(f"  Error: {r['error']}")
    return "\n".join(lineas)
