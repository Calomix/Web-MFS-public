import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os

from dotenv import load_dotenv

load_dotenv()

from database import get_connection


def main():
    conn = get_connection()
    cursor = conn.cursor()

    # 1. Tabla de tarifas
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS tarifas (
            id SERIAL PRIMARY KEY,
            nombre VARCHAR(100) UNIQUE NOT NULL,
            edad_min INTEGER,
            edad_max INTEGER,
            alimentacion_especial BOOLEAN DEFAULT FALSE,
            monto INTEGER NOT NULL,
            activa BOOLEAN DEFAULT TRUE
        )
        """
    )

    # 2. Tabla de pagos parciales
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS pagos (
            id SERIAL PRIMARY KEY,
            misionero_id INTEGER NOT NULL REFERENCES misioneros(id) ON DELETE CASCADE,
            monto INTEGER NOT NULL,
            fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            metodo VARCHAR(50),
            notas TEXT,
            usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL
        )
        """
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_pagos_misionero ON pagos(misionero_id)"
    )

    # 3. Cargar tarifas iniciales
    cursor.execute(
        """
        INSERT INTO tarifas (nombre, edad_min, edad_max, alimentacion_especial, monto) VALUES
            ('Adulto / Joven', 14, NULL, FALSE, 350000),
            ('Hijo 10 a 13 años', 10, 13, FALSE, 175000),
            ('Menor de 9 años', 0, 9, FALSE, 38500),
            ('Joven alimentación especial', 14, NULL, TRUE, 200000)
        ON CONFLICT (nombre) DO UPDATE SET
            edad_min = EXCLUDED.edad_min,
            edad_max = EXCLUDED.edad_max,
            alimentacion_especial = EXCLUDED.alimentacion_especial,
            monto = EXCLUDED.monto
        """
    )

    # 4. Migrar el campo pagado a la tabla de pagos y eliminar la columna
    cursor.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'misioneros' AND column_name = 'pagado'
        """
    )
    if cursor.fetchone():
        cursor.execute(
            """
            INSERT INTO pagos (misionero_id, monto, fecha, notas)
            SELECT id, pagado, CURRENT_TIMESTAMP, 'Migrado desde campo pagado'
            FROM misioneros
            WHERE pagado > 0
            """
        )
        cursor.execute("ALTER TABLE misioneros DROP COLUMN pagado")

    conn.commit()
    conn.close()
    print("Migración completada: tarifas, pagos creados y columna pagado eliminada.")


if __name__ == "__main__":
    main()
