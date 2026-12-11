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
        ADD COLUMN IF NOT EXISTS prioridad BOOLEAN DEFAULT FALSE,
        ADD COLUMN IF NOT EXISTS no_cuenta_ranking BOOLEAN DEFAULT FALSE
        """
    )

    conn.commit()
    conn.close()
    print("Migración completada: columnas prioridad y no_cuenta_ranking agregadas.")


if __name__ == "__main__":
    main()
