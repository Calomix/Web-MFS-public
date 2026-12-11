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

    cursor.execute(
        """
        ALTER TABLE misioneros
        ADD COLUMN IF NOT EXISTS entra_por_desempate BOOLEAN DEFAULT NULL
        """
    )

    conn.commit()
    conn.close()
    print("Migración completada: columna entra_por_desempate agregada.")


if __name__ == "__main__":
    main()
