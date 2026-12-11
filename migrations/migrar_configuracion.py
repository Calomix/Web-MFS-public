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
        CREATE TABLE IF NOT EXISTS configuracion (
            clave VARCHAR(100) PRIMARY KEY,
            valor TEXT
        )
        """
    )

    cursor.execute(
        """
        INSERT INTO configuracion (clave, valor) VALUES ('corte_ranking', '55')
        ON CONFLICT (clave) DO NOTHING
        """
    )

    conn.commit()
    conn.close()
    print("Migración completada: tabla configuracion creada y corte_ranking inicializado en 55.")


if __name__ == "__main__":
    main()
