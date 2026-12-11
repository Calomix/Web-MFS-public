import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os
import sys

from werkzeug.security import generate_password_hash

from database import get_connection, init_db


def main():
    init_db()

    username = os.environ.get("ADMIN_USERNAME", "root").strip()
    password = os.environ.get("ADMIN_PASSWORD")

    if not password:
        password = input("Contraseña para el usuario admin: ").strip()
        if not password:
            print("La contraseña no puede estar vacía.")
            sys.exit(1)

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM usuarios WHERE username = ?", (username,))
    existente = cursor.fetchone()

    if existente:
        cursor.execute(
            "UPDATE usuarios SET password_hash = ?, rol = 'admin', comision_id = NULL, activo = TRUE WHERE id = ?",
            (generate_password_hash(password), existente["id"]),
        )
        print(f"Usuario '{username}' actualizado como administrador.")
    else:
        cursor.execute(
            "INSERT INTO usuarios (username, password_hash, rol, comision_id, activo) VALUES (?, ?, 'admin', NULL, TRUE)",
            (username, generate_password_hash(password)),
        )
        print(f"Usuario administrador '{username}' creado.")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
