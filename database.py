import os
import re

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.environ["DATABASE_URL"]


def _convert_placeholders(query):
    """Reemplaza placeholders '?' estilo sqlite3 por '%s' de psycopg2.

    Trata de no tocar '?' que aparezcan dentro de literales de texto.
    Para el SQL actual de la aplicación esto es suficiente.
    """
    result = []
    in_string = False
    string_char = None
    i = 0
    while i < len(query):
        ch = query[i]
        if not in_string and ch in ("'", '"'):
            in_string = True
            string_char = ch
            result.append(ch)
        elif in_string and ch == string_char:
            # Posible cierre; verificar si está escapado ('')
            if i + 1 < len(query) and query[i + 1] == string_char:
                result.append(ch)
                result.append(ch)
                i += 2
                continue
            in_string = False
            string_char = None
            result.append(ch)
        elif not in_string and ch == "?":
            result.append("%s")
        else:
            result.append(ch)
        i += 1
    return "".join(result)


class SQLiteStyleCursor(psycopg2.extras.DictCursor):
    """Cursor que acepta consultas con placeholders '?' al estilo sqlite3."""

    def execute(self, query, params=None):
        query = _convert_placeholders(query)
        return super().execute(query, params)

    def executemany(self, query, params_list):
        query = _convert_placeholders(query)
        return super().executemany(query, params_list)

    def executescript(self, script):
        """psycopg2 no tiene executescript; ejecutamos varias sentencias juntas."""
        return super().execute(script)


def get_connection():
    return psycopg2.connect(DATABASE_URL, cursor_factory=SQLiteStyleCursor)


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.executescript(
        """
        CREATE TABLE IF NOT EXISTS comisiones (
            id SERIAL PRIMARY KEY,
            nombre VARCHAR(255) UNIQUE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS misioneros (
            id SERIAL PRIMARY KEY,
            nombres VARCHAR(255),
            apellidos VARCHAR(255),
            telefono VARCHAR(50),
            edad INTEGER,
            email VARCHAR(255),
            misiono_antes VARCHAR(50),
            direccion TEXT,
            ciudad VARCHAR(255),
            emergencia_nombre VARCHAR(255),
            emergencia_telefono VARCHAR(50),
            rol VARCHAR(50),
            es_jefe VARCHAR(10),
            talle_remera VARCHAR(20),
            tratamiento_especial VARCHAR(50),
            tratamiento_detalle TEXT,
            alimentacion_especial VARCHAR(50),
            alimentacion_detalle TEXT,
            descuento_menu VARCHAR(10),
            padre_nombre VARCHAR(255),
            padre_telefono VARCHAR(50),
            madre_nombre VARCHAR(255),
            madre_telefono VARCHAR(50),
            doc_requerido VARCHAR(255),
            estado_doc VARCHAR(100),
            autorizacion_url TEXT,
            ficha_medica_url TEXT,
            firma_url TEXT,
            cedula_frente_url TEXT,
            cedula_dorso_url TEXT,
            comision_id INTEGER REFERENCES comisiones(id) ON DELETE SET NULL,
            elegido BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS tarifas (
            id SERIAL PRIMARY KEY,
            nombre VARCHAR(100) UNIQUE NOT NULL,
            edad_min INTEGER,
            edad_max INTEGER,
            alimentacion_especial BOOLEAN DEFAULT FALSE,
            monto INTEGER NOT NULL,
            activa BOOLEAN DEFAULT TRUE
        );

        CREATE TABLE IF NOT EXISTS pagos (
            id SERIAL PRIMARY KEY,
            misionero_id INTEGER NOT NULL REFERENCES misioneros(id) ON DELETE CASCADE,
            monto INTEGER NOT NULL,
            fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            metodo VARCHAR(50),
            notas TEXT,
            usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_pagos_misionero ON pagos(misionero_id);

        CREATE INDEX IF NOT EXISTS idx_misioneros_telefono ON misioneros(telefono);
        CREATE INDEX IF NOT EXISTS idx_misioneros_nombres ON misioneros(nombres);
        CREATE INDEX IF NOT EXISTS idx_misioneros_apellidos ON misioneros(apellidos);
        CREATE INDEX IF NOT EXISTS idx_misioneros_nombre_apellido ON misioneros(nombres, apellidos);
        CREATE INDEX IF NOT EXISTS idx_misioneros_comision ON misioneros(comision_id);

        CREATE TABLE IF NOT EXISTS usuarios (
            id SERIAL PRIMARY KEY,
            username VARCHAR(100) UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            rol VARCHAR(50) NOT NULL CHECK(rol IN ('admin', 'general', 'logistica', 'comision')),
            comision_id INTEGER REFERENCES comisiones(id) ON DELETE SET NULL,
            es_jefe BOOLEAN DEFAULT FALSE,
            activo BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_usuarios_username ON usuarios(username);

        CREATE TABLE IF NOT EXISTS asistencias (
            id SERIAL PRIMARY KEY,
            misionero_id INTEGER NOT NULL REFERENCES misioneros(id) ON DELETE CASCADE,
            usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
            tipo VARCHAR(50) NOT NULL,
            fecha TIMESTAMP,
            puntos NUMERIC DEFAULT 0,
            notas TEXT,
            UNIQUE(misionero_id, tipo)
        );

        CREATE INDEX IF NOT EXISTS idx_asistencias_misionero ON asistencias(misionero_id);

        CREATE TABLE IF NOT EXISTS configuracion (
            clave VARCHAR(100) PRIMARY KEY,
            valor TEXT
        );

        INSERT INTO configuracion (clave, valor) VALUES ('corte_ranking', '55')
        ON CONFLICT (clave) DO NOTHING;

        INSERT INTO tarifas (nombre, edad_min, edad_max, alimentacion_especial, monto) VALUES
            ('Adulto / Joven', 14, NULL, FALSE, 350000),
            ('Hijo 10 a 13 años', 10, 13, FALSE, 175000),
            ('Menor de 9 años', 0, 9, FALSE, 38500),
            ('Joven alimentación especial', 14, NULL, TRUE, 200000)
        ON CONFLICT (nombre) DO UPDATE SET
            edad_min = EXCLUDED.edad_min,
            edad_max = EXCLUDED.edad_max,
            alimentacion_especial = EXCLUDED.alimentacion_especial,
            monto = EXCLUDED.monto;
        """
    )

    # Pre-cargar comisiones conocidas
    comisiones = ["Capilla", "Catecismo", "Encuentro", "Matine", "Espiritualidad"]
    for nombre in comisiones:
        cursor.execute(
            "INSERT INTO comisiones (nombre) VALUES (?) ON CONFLICT(nombre) DO NOTHING",
            (nombre,),
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Base de datos inicializada")
