from functools import wraps

from flask import redirect, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_connection

ROLES = ["admin", "general", "logistica", "comision"]


def hash_password(password):
    return generate_password_hash(password)


def verify_password(password, password_hash):
    return check_password_hash(password_hash, password)


def get_usuario_actual():
    """Devuelve el usuario logueado o None."""
    usuario_id = session.get("usuario_id")
    if not usuario_id:
        return None
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT u.*, c.nombre as comision_nombre
        FROM usuarios u
        LEFT JOIN comisiones c ON c.id = u.comision_id
        WHERE u.id = ? AND u.activo = TRUE
        """,
        (usuario_id,),
    )
    usuario = cursor.fetchone()
    conn.close()
    return usuario


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if get_usuario_actual() is None:
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated_function


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            usuario = get_usuario_actual()
            if usuario is None:
                return redirect(url_for("login"))
            if usuario["rol"] not in roles:
                return redirect(url_for("index"))
            return f(*args, **kwargs)

        return decorated_function

    return decorator


# -----------------------------------------------------------------------------
# Funciones básicas de rol
# -----------------------------------------------------------------------------

def es_admin(usuario):
    return usuario and usuario["rol"] == "admin"


def es_general(usuario):
    return usuario and usuario["rol"] == "general"


def es_logistica(usuario):
    return usuario and usuario["rol"] == "logistica"


def es_comision(usuario):
    return usuario and usuario["rol"] == "comision"


def es_jefe_comision(usuario):
    """Jefe de comisión: rol comision con es_jefe=TRUE."""
    return usuario and usuario["rol"] == "comision" and usuario["es_jefe"]


def es_misionero_comun(usuario):
    """Usuario común de comisión: puede ver su comisión pero no cargar asistencia."""
    return usuario and usuario["rol"] == "comision" and not usuario["es_jefe"]


# -----------------------------------------------------------------------------
# Funciones semánticas de permisos sobre misioneros
# -----------------------------------------------------------------------------

def puede_ver_todos_misioneros(usuario):
    """Pueden ver listado y ficha de todos los misioneros."""
    return usuario and usuario["rol"] in ("admin", "general", "logistica")


def puede_crear_misionero(usuario):
    return usuario and usuario["rol"] in ("admin", "general")


def puede_editar_misionero(usuario):
    """Editar datos completos de un misionero (ficha individual)."""
    return usuario and usuario["rol"] in ("admin", "general")


def puede_editar_misionero_masa(usuario):
    """Editar rol/comisión/jefe/estado_doc desde el listado de misioneros."""
    return usuario and usuario["rol"] in ("admin", "general", "logistica")


def puede_eliminar_misionero(usuario):
    return usuario and usuario["rol"] in ("admin", "general")


# -----------------------------------------------------------------------------
# Funciones semánticas de permisos sobre asistencias / puntajes
# -----------------------------------------------------------------------------

def puede_marcar_elegido(usuario):
    return usuario and usuario["rol"] in ("admin", "general")


def puede_cargar_asistencia(usuario, misionero_id, tipo=None):
    """
    Admin / General: cualquier tipo.
    Logística: 1RG, 2RG, 3RG, Candy (no Comision).
    Jefe de comisión: solo el tipo 'Comision' y solo misioneros de su comisión.
    Misionero común: no puede cargar.
    """
    if not usuario:
        return False

    rol = usuario["rol"]

    if rol in ("admin", "general"):
        return True

    if rol == "logistica":
        return tipo != "Comision"

    if es_jefe_comision(usuario):
        if tipo and tipo != "Comision":
            return False
        return puede_ver_misionero(usuario, misionero_id)

    return False


def puede_eliminar_asistencia(usuario, asistencia_id):
    """
    Admin / General: pueden eliminar cualquier asistencia.
    Logística: puede eliminar 1RG, 2RG, 3RG, Candy (no Comision).
    Jefe de comisión: solo asistencias tipo 'Comision' que él cargó para misioneros de su comisión.
    """
    if not usuario:
        return False

    rol = usuario["rol"]

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT tipo, usuario_id, misionero_id FROM asistencias WHERE id = ?",
        (asistencia_id,),
    )
    row = cursor.fetchone()
    if not row:
        conn.close()
        return False

    tipo = row["tipo"]
    usuario_cargo = row["usuario_id"]
    misionero_id = row["misionero_id"]

    if rol in ("admin", "general"):
        conn.close()
        return True

    if rol == "logistica":
        conn.close()
        return tipo != "Comision"

    if es_jefe_comision(usuario):
        cursor.execute(
            "SELECT 1 FROM misioneros WHERE id = ? AND comision_id = ?",
            (misionero_id, usuario["comision_id"]),
        )
        es_de_su_comision = cursor.fetchone() is not None
        conn.close()
        return tipo == "Comision" and es_de_su_comision and usuario_cargo == usuario["id"]

    conn.close()
    return False


# -----------------------------------------------------------------------------
# Funciones de visibilidad y filtros
# -----------------------------------------------------------------------------

def get_filtro_misioneros(usuario):
    """Devuelve (clausula_where, parametros) para restringir misioneros según el rol."""
    if puede_ver_todos_misioneros(usuario):
        return "", []
    return "m.comision_id = ?", [usuario["comision_id"]]


def puede_ver_misionero(usuario, misionero_id):
    if puede_ver_todos_misioneros(usuario):
        return True
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT 1 FROM misioneros WHERE id = ? AND comision_id = ?",
        (misionero_id, usuario["comision_id"]),
    )
    resultado = cursor.fetchone()
    conn.close()
    return resultado is not None


# -----------------------------------------------------------------------------
# Funciones de informes y configuración
# -----------------------------------------------------------------------------

def puede_ver_pagos(usuario):
    """Ver pantalla de Pagados."""
    return usuario and usuario["rol"] in ("admin", "general", "logistica")


def puede_cargar_pagos(usuario):
    """Cargar/actualizar el importe pagado de un misionero."""
    return usuario and usuario["rol"] in ("admin", "general", "logistica")


def puede_ver_informes(usuario):
    return usuario and usuario["rol"] in ("admin", "general", "logistica")


def puede_exportar_informe_completo(usuario):
    """Exportar misioneros, docs_faltantes, no_elegidos."""
    return usuario and usuario["rol"] in ("admin", "general", "logistica")


def puede_gestionar_usuarios(usuario):
    return es_admin(usuario)


def puede_ejecutar_migraciones(usuario):
    return es_admin(usuario)


# -----------------------------------------------------------------------------
# Alias legacy (para compatibilidad con código existente que aún no se migre)
# -----------------------------------------------------------------------------

def es_jefe_general(usuario):
    """Alias legacy. Ahora representa a quienes tienen visión total de misioneros."""
    return puede_ver_todos_misioneros(usuario)


def puede_ver_todo(usuario):
    return puede_ver_todos_misioneros(usuario)
