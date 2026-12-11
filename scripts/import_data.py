import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import re
import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd

from database import get_connection, init_db

EXCEL_FILES = {
    "inscriptos": "Inscriptos.xlsx",
    "comisiones": "Comisiones.ods",
    "puntajes": "Misioneros Puntajes.xlsx",
}


def normalizar_telefono(telefono):
    """Devuelve los últimos 9 dígitos del teléfono, sin 0 inicial ni 595."""
    if pd.isna(telefono):
        return None
    telefono = str(telefono).strip()
    digitos = re.sub(r"\D", "", telefono)
    # Quitar prefijos comunes
    if digitos.startswith("595"):
        digitos = digitos[3:]
    if digitos.startswith("0"):
        digitos = digitos[1:]
    # Tomar los últimos 9 dígitos
    if len(digitos) > 9:
        digitos = digitos[-9:]
    return digitos if digitos else None


def normalizar_texto(valor):
    if pd.isna(valor):
        return None
    return str(valor).strip()


def dividir_nombre_apellido(nombre_completo):
    """Divide 'Nombre Apellido' en nombres y apellidos."""
    partes = [p for p in str(nombre_completo).strip().split() if p]
    if len(partes) == 1:
        return partes[0], None
    # Últimas 2 palabras como apellidos, resto como nombres
    if len(partes) >= 3:
        return " ".join(partes[:-2]), " ".join(partes[-2:])
    return partes[0], " ".join(partes[1:])


def clave_misionero(nombres, apellidos, telefono):
    """Clave normalizada para identificar un misionero de forma única."""
    n = normalizar_texto(nombres) or ""
    a = normalizar_texto(apellidos) or ""
    t = normalizar_telefono(telefono) or ""
    return (n.lower(), a.lower(), t)


def obtener_o_crear_comision(conn, nombre):
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM comisiones WHERE nombre = ?", (nombre,))
    row = cursor.fetchone()
    if row:
        return row["id"]
    cursor.execute("INSERT INTO comisiones (nombre) VALUES (?) RETURNING id", (nombre,))
    conn.commit()
    return cursor.fetchone()[0]


def buscar_misionero_por_clave(conn, nombres, apellidos, telefono):
    """Busca un misionero por nombre, apellido y teléfono normalizados."""
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT *
        FROM misioneros
        """
    )
    clave_buscada = clave_misionero(nombres, apellidos, telefono)
    for row in cursor.fetchall():
        clave_row = clave_misionero(row["nombres"], row["apellidos"], row["telefono"])
        if clave_row == clave_buscada:
            return row
    return None


def buscar_misionero_por_telefono(conn, telefono):
    """Busca un misionero solo por teléfono (compatibilidad hacia atrás)."""
    telefono_norm = normalizar_telefono(telefono)
    if not telefono_norm:
        return None
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM misioneros WHERE telefono = ?",
        (telefono_norm,),
    )
    rows = cursor.fetchall()
    if not rows:
        return None
    if len(rows) == 1:
        return rows[0]
    # Si hay varios con el mismo teléfono, no se puede determinar cuál es.
    return None


def insertar_misionero(conn, datos):
    cursor = conn.cursor()
    columnas = ", ".join(datos.keys())
    placeholders = ", ".join(["?"] * len(datos))
    cursor.execute(
        f"INSERT INTO misioneros ({columnas}) VALUES ({placeholders}) RETURNING id",
        tuple(datos.values()),
    )
    conn.commit()
    return cursor.fetchone()[0]


def actualizar_misionero(conn, misionero_id, datos):
    if not datos:
        return
    cursor = conn.cursor()
    sets = ", ".join([f"{k} = ?" for k in datos.keys()])
    valores = tuple(datos.values()) + (misionero_id,)
    cursor.execute(f"UPDATE misioneros SET {sets} WHERE id = ?", valores)
    conn.commit()


def asignar_comision(conn, misionero_id, comision_id):
    """Asigna la comisión única del misionero (sobrescribe la anterior)."""
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE misioneros SET comision_id = ? WHERE id = ?",
        (comision_id, misionero_id),
    )
    conn.commit()


def registrar_asistencia(conn, misionero_id, tipo, puntos, fecha=None):
    if pd.isna(puntos) or puntos == 0:
        # Si el puntaje es 0, eliminar la asistencia existente de ese tipo
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM asistencias WHERE misionero_id = ? AND tipo = ?",
            (misionero_id, tipo),
        )
        conn.commit()
        return
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO asistencias (misionero_id, tipo, fecha, puntos)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(misionero_id, tipo)
        DO UPDATE SET puntos = excluded.puntos, fecha = excluded.fecha
        """,
        (misionero_id, tipo, fecha, int(puntos)),
    )
    conn.commit()


def importar_inscriptos(conn):
    print("Importando Inscriptos.xlsx...")
    df = pd.read_excel(EXCEL_FILES["inscriptos"], sheet_name=0)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    for _, row in df.iterrows():
        telefono = normalizar_telefono(row.get("telefono"))
        nombres = normalizar_texto(row.get("nombres"))
        apellidos = normalizar_texto(row.get("apellidos"))
        if not nombres and not apellidos:
            continue

        datos = {
            "nombres": nombres,
            "apellidos": apellidos,
            "telefono": telefono,
            "edad": int(row["edad"]) if pd.notna(row.get("edad")) else None,
            "email": normalizar_texto(row.get("email")),
            "misiono_antes": normalizar_texto(row.get("misiono_antes")),
            "direccion": normalizar_texto(row.get("direccion")),
            "ciudad": normalizar_texto(row.get("ciudad")),
            "emergencia_nombre": normalizar_texto(row.get("emergencia_nombre")),
            "emergencia_telefono": normalizar_telefono(row.get("emergencia_telefono")),
            "rol": normalizar_texto(row.get("rol")),
            "es_jefe": normalizar_texto(row.get("es_jefe")),
            "talle_remera": normalizar_texto(row.get("talle_remera")),
            "tratamiento_especial": normalizar_texto(row.get("tratamiento_especial")),
            "tratamiento_detalle": normalizar_texto(row.get("tratamiento_detalle")),
            "alimentacion_especial": normalizar_texto(row.get("alimentacion_especial")),
            "alimentacion_detalle": normalizar_texto(row.get("alimentacion_detalle")),
            "padre_nombre": normalizar_texto(row.get("padre_nombre")),
            "padre_telefono": normalizar_telefono(row.get("padre_telefono")),
            "madre_nombre": normalizar_texto(row.get("madre_nombre")),
            "madre_telefono": normalizar_telefono(row.get("madre_telefono")),
            "doc_requerido": normalizar_texto(row.get("doc_requerido")),
            "estado_doc": normalizar_texto(row.get("estado_doc")),
            "autorizacion_url": normalizar_texto(row.get("autorizacion_url")),
            "ficha_medica_url": normalizar_texto(row.get("ficha_medica_url")),
            "firma_url": normalizar_texto(row.get("firma_url")),
            "cedula_frente_url": normalizar_texto(row.get("cedula_frente_url")),
            "cedula_dorso_url": normalizar_texto(row.get("cedula_dorso_url")),
            "created_at": normalizar_texto(row.get("created_at")),
        }

        existente = buscar_misionero_por_clave(conn, nombres, apellidos, telefono)
        if existente:
            # Solo actualizar campos vacíos para no sobrescribir datos manuales
            actualizar = {k: v for k, v in datos.items() if v is not None and existente[k] is None}
            actualizar_misionero(conn, existente["id"], actualizar)
        else:
            insertar_misionero(conn, datos)

    print(f"  {len(df)} filas procesadas.")


def importar_comisiones(conn):
    print("Importando Comisiones.ods (hoja Mejorado)...")
    df = pd.read_excel(EXCEL_FILES["comisiones"], sheet_name="Mejorado", header=None)

    # La fila 0 tiene los nombres de comisiones en columnas pares
    comisiones = {}
    for col in range(0, df.shape[1], 2):
        nombre = normalizar_texto(df.iloc[0, col])
        if nombre:
            comisiones[col] = obtener_o_crear_comision(conn, nombre)

    # Filas 1 en adelante: nombre en col par, teléfono en col impar
    for _, row in df.iloc[1:].iterrows():
        for col, comision_id in comisiones.items():
            nombre = normalizar_texto(row[col])
            telefono = normalizar_telefono(row.get(col + 1))
            if not nombre:
                continue

            # Si no hay teléfono, no se puede cruzar de forma fiable.
            if not telefono:
                print(f"    Omitido (sin teléfono): {nombre}")
                continue

            nombres, apellidos = dividir_nombre_apellido(nombre)
            existente = buscar_misionero_por_clave(conn, nombres, apellidos, telefono)
            if not existente:
                existente = buscar_misionero_por_telefono(conn, telefono)

            if existente:
                misionero_id = existente["id"]
            else:
                datos = {"nombres": nombres, "apellidos": apellidos, "telefono": telefono}
                misionero_id = insertar_misionero(conn, datos)
                print(f"    Nuevo misionero desde comisiones: {nombre} ({telefono})")

            asignar_comision(conn, misionero_id, comision_id)

    print("  Comisiones asignadas.")


def importar_puntajes(conn):
    print("Importando Misioneros Puntajes.xlsx...")
    df = pd.read_excel(EXCEL_FILES["puntajes"], sheet_name=0)
    df.columns = [c.strip() for c in df.columns]

    for _, row in df.iterrows():
        telefono = normalizar_telefono(row.get("Teléfono"))
        nombres = normalizar_texto(row.get("Nombres"))
        apellidos = normalizar_texto(row.get("Apellidos"))
        if not nombres and not apellidos:
            continue

        existente = buscar_misionero_por_clave(conn, nombres, apellidos, telefono)
        if not existente and telefono:
            existente = buscar_misionero_por_telefono(conn, telefono)

        if existente:
            misionero_id = existente["id"]
        else:
            datos = {"nombres": nombres, "apellidos": apellidos, "telefono": telefono}
            misionero_id = insertar_misionero(conn, datos)
            print(f"    Nuevo misionero desde puntajes: {nombres} {apellidos} ({telefono})")

        # Registrar asistencias con puntajes iniciales (sin fecha específica)
        fecha_import = str(date.today())
        registrar_asistencia(conn, misionero_id, "1RG", row.get("1RG"), fecha_import)
        registrar_asistencia(conn, misionero_id, "2RG", row.get("2RG"), fecha_import)
        registrar_asistencia(conn, misionero_id, "3RG", row.get("3RG"), fecha_import)
        registrar_asistencia(conn, misionero_id, "Comision", row.get("Comisiones"), fecha_import)
        registrar_asistencia(conn, misionero_id, "Candy", row.get("Candy"), fecha_import)

    print(f"  {len(df)} filas procesadas.")


def main():
    init_db()
    conn = get_connection()
    try:
        importar_inscriptos(conn)
        importar_comisiones(conn)
        importar_puntajes(conn)
        print("\nImportación completada.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
