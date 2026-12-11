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
        ADD COLUMN IF NOT EXISTS pagado INTEGER DEFAULT 0
        """
    )

    conn.commit()
    conn.close()
    print("Migración completada: columna pagado agregada a misioneros.")


if __name__ == "__main__":
    main()
