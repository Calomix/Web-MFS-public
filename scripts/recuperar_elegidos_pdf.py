import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os
import re
import sys

from dotenv import load_dotenv
from pypdf import PdfReader

load_dotenv()

from database import get_connection


def normalizar(texto):
    if not texto:
        return ""
    texto = texto.lower().strip()
    texto = (
        texto.replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("ñ", "n")
        .replace("ü", "u")
    )
    return texto


def limpiar_telefono(tel):
    if not tel:
        return ""
    return re.sub(r"\D", "", tel.strip())


def extraer_elegidos_pdf(ruta_pdf):
    reader = PdfReader(ruta_pdf)
    texto = ""
    for page in reader.pages:
        texto += page.extract_text() + "\n"

    # El ranking general está en la página 1, 2 y 3.
    # Buscamos la sección "Ranking general".
    elegidos = []
    en_ranking = False
    for linea in texto.splitlines():
        if "Ranking general" in linea:
            en_ranking = True
            continue
        if en_ranking:
            # Fin del ranking cuando aparece "Pagina" o "Comisi�n:"
            if linea.strip().startswith("Página") or linea.strip().startswith("Comisi"):
                continue
            # Línea tipo: "1 Ian Mat�as Ojeda Alvarenga 992688144 Encuentro N"
            match = re.match(r"^\d+\s+(.+?)\s+(\d{7,15})\s+(\S+)\s+([\dN\.]+)$", linea.strip())
            if match:
                nombre_completo = match.group(1).strip()
                telefono = limpiar_telefono(match.group(2))
                comision = match.group(3).strip()
                puntaje = match.group(4).strip()
                elegidos.append({
                    "nombre_completo": nombre_completo,
                    "telefono": telefono,
                    "comision": comision,
                    "puntaje": puntaje,
                })
    return elegidos


def buscar_misionero(cursor, telefono, nombre_completo):
    # Primero por teléfono
    if telefono:
        cursor.execute(
            "SELECT id, nombres, apellidos, telefono FROM misioneros WHERE regexp_replace(telefono, '\\D', '', 'g') = ?",
            (telefono,),
        )
        row = cursor.fetchone()
        if row:
            return row

    # Fallback por nombres/apellidos
    partes = nombre_completo.split()
    if len(partes) >= 2:
        nombres = " ".join(partes[:-1])
        apellido = partes[-1]
        cursor.execute(
            """
            SELECT id, nombres, apellidos, telefono
            FROM misioneros
            WHERE LOWER(nombres) LIKE ? AND LOWER(apellidos) LIKE ?
            LIMIT 1
            """,
            (f"%{normalizar(nombres)}%", f"%{normalizar(apellido)}%"),
        )
        row = cursor.fetchone()
        if row:
            return row

    return None


def main(ruta_pdf):
    if not os.path.exists(ruta_pdf):
        print(f"No se encontró el archivo: {ruta_pdf}")
        sys.exit(1)

    elegidos = extraer_elegidos_pdf(ruta_pdf)
    print(f"Se encontraron {len(elegidos)} misioneros en el PDF.")

    conn = get_connection()
    cursor = conn.cursor()

    marcados = 0
    no_encontrados = []
    for e in elegidos:
        row = buscar_misionero(cursor, e["telefono"], e["nombre_completo"])
        if row:
            cursor.execute(
                "UPDATE misioneros SET elegido = TRUE WHERE id = ?",
                (row["id"],),
            )
            marcados += cursor.rowcount
        else:
            no_encontrados.append(e)

    conn.commit()
    conn.close()

    print(f"Misioneros marcados como elegidos: {marcados}")
    if no_encontrados:
        print(f"No se encontraron {len(no_encontrados)} misioneros:")
        for e in no_encontrados:
            print(f"  - {e['nombre_completo']} ({e['telefono']})")


if __name__ == "__main__":
    ruta = sys.argv[1] if len(sys.argv) > 1 else "C:/Users/camil/Downloads/Misioneros.pdf"
    main(ruta)
