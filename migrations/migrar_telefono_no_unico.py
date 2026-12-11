import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "misiones.db"


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Verificar si telefono tiene constraint UNIQUE
    cursor.execute("PRAGMA index_list(misioneros)")
    indices = cursor.fetchall()
    telefono_unico = False
    for idx in indices:
        if idx["name"].startswith("sqlite_autoindex_misioneros_"):
            cursor.execute(f"PRAGMA index_info({idx['name']})")
            cols = cursor.fetchall()
            if any(c["name"] == "telefono" for c in cols):
                telefono_unico = True
                break

    if not telefono_unico:
        print("La columna telefono ya no tiene constraint UNIQUE. No se requiere migración.")
        conn.close()
        return

    print("Migrando: quitando constraint UNIQUE de telefono...")

    # Desactivar foreign keys temporalmente
    cursor.execute("PRAGMA foreign_keys = OFF")

    # Obtener schema actual
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='misioneros'")
    schema_original = cursor.fetchone()["sql"]

    # Crear nueva tabla sin UNIQUE en telefono
    schema_nuevo = schema_original.replace("telefono TEXT UNIQUE,", "telefono TEXT,")
    cursor.execute(schema_nuevo.replace("CREATE TABLE misioneros", "CREATE TABLE misioneros_new"))

    # Copiar datos
    cursor.execute("INSERT INTO misioneros_new SELECT * FROM misioneros")

    # Eliminar tabla vieja
    cursor.execute("DROP TABLE misioneros")

    # Renombrar nueva tabla
    cursor.execute("ALTER TABLE misioneros_new RENAME TO misioneros")

    # Recrear índices
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_misioneros_telefono ON misioneros(telefono)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_misioneros_nombres ON misioneros(nombres)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_misioneros_apellidos ON misioneros(apellidos)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_misioneros_nombre_apellido ON misioneros(nombres, apellidos)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_misioneros_comision ON misioneros(comision_id)")

    # Reactivar foreign keys
    cursor.execute("PRAGMA foreign_keys = ON")

    conn.commit()
    conn.close()
    print("Migración completada.")


if __name__ == "__main__":
    main()
