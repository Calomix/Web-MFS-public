import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os

from dotenv import load_dotenv

load_dotenv()

from database import get_connection


def _columna_existe(cursor, nombre):
    cursor.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'misioneros' AND column_name = ?
        """,
        (nombre,),
    )
    return cursor.fetchone() is not None


def main():
    conn = get_connection()
    cursor = conn.cursor()

    # 1. Agregar columna elegido si no existe
    cursor.execute(
        """
        ALTER TABLE misioneros
        ADD COLUMN IF NOT EXISTS elegido BOOLEAN DEFAULT FALSE
        """
    )

    # 2. Migrar datos: quienes tenían prioridad o entraban por desempate pasan a elegidos.
    # Se migra si existe CUALQUIERA de las columnas legacy (no se requieren ambas).
    migrados = 0
    condiciones = []
    if _columna_existe(cursor, "prioridad"):
        condiciones.append("prioridad = TRUE")
    if _columna_existe(cursor, "entra_por_desempate"):
        condiciones.append("entra_por_desempate = TRUE")

    if condiciones:
        cursor.execute(
            f"""
            UPDATE misioneros
            SET elegido = TRUE
            WHERE {' OR '.join(condiciones)}
            """
        )
        migrados = cursor.rowcount

    # 3. Eliminar columnas obsoletas
    columnas_a_eliminar = ["prioridad", "no_cuenta_ranking", "entra_por_desempate"]
    for columna in columnas_a_eliminar:
        try:
            cursor.execute(f"ALTER TABLE misioneros DROP COLUMN IF EXISTS {columna}")
        except Exception as e:
            print(f"No se pudo eliminar la columna {columna}: {e}")

    conn.commit()
    conn.close()
    print(f"Migración completada: columna elegido agregada. {migrados} misionero(s) marcado(s) como elegido(s).")


if __name__ == "__main__":
    main()
