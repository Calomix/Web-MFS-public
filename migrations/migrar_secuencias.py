import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os

from dotenv import load_dotenv

load_dotenv()

from database import get_connection


def main():
    """Repara las secuencias SERIAL que hayan quedado desincronizadas.

    Esto ocurre cuando se insertan filas con IDs explícitos (ej: imports
    de datos) y la secuencia no se actualiza, provocando errores de clave
    duplicada al intentar insertar nuevos registros.
    """
    conn = get_connection()
    cursor = conn.cursor()

    tablas = ["comisiones", "misioneros", "tarifas", "pagos", "usuarios", "asistencias"]
    reparadas = []

    for tabla in tablas:
        seq = f"{tabla}_id_seq"
        cursor.execute(
            f"SELECT setval('{seq}', COALESCE((SELECT MAX(id) FROM {tabla}), 1), TRUE)"
        )
        reparadas.append(f"{tabla}: {seq}")

    conn.commit()
    conn.close()
    print(f"Secuencias reparadas: {', '.join(reparadas)}")


if __name__ == "__main__":
    main()
