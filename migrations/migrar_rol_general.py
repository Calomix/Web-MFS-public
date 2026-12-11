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
        ALTER TABLE usuarios
        DROP CONSTRAINT IF EXISTS usuarios_rol_check
        """
    )

    cursor.execute(
        """
        ALTER TABLE usuarios
        ADD CONSTRAINT usuarios_rol_check
        CHECK (rol IN ('admin', 'general', 'logistica', 'comision'))
        """
    )

    conn.commit()
    conn.close()
    print("Migración completada: rol 'general' habilitado en la tabla usuarios.")


if __name__ == "__main__":
    main()
