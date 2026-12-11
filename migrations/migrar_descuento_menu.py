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
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'misioneros' AND column_name = 'descuento_menu'
        """
    )
    if not cursor.fetchone():
        cursor.execute(
            "ALTER TABLE misioneros ADD COLUMN descuento_menu VARCHAR(10)"
        )
        print("Columna descuento_menu agregada a misioneros.")
    else:
        print("Columna descuento_menu ya existe.")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
