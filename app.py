import io
import os
from datetime import datetime

from dotenv import load_dotenv
import pandas as pd

load_dotenv()
from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from auth import (
    es_admin,
    es_general,
    es_jefe_comision,
    es_jefe_general,
    es_logistica,
    es_misionero_comun,
    get_filtro_misioneros,
    get_usuario_actual,
    hash_password,
    login_required,
    puede_cargar_asistencia,
    puede_cargar_pagos,
    puede_crear_misionero,
    puede_editar_misionero,
    puede_editar_misionero_masa,
    puede_eliminar_asistencia,
    puede_eliminar_misionero,
    puede_marcar_elegido,
    puede_ver_informes,
    puede_ver_misionero,
    puede_ver_pagos,
    puede_exportar_informe_completo,
    puede_ver_todos_misioneros,
    role_required,
    verify_password,
)
from database import get_connection, init_db
from informes import generar_informe_top_pdf
from migrations.migraciones import ejecutar_migraciones, resumen_texto
from scripts.sexo import inferir_sexo

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]

TIPOS_ASISTENCIA = ["1RG", "2RG", "3RG", "Comision", "Candy"]


def get_config(clave, default=None):
    """Lee un valor de configuración desde la tabla configuracion."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT valor FROM configuracion WHERE clave = ?", (clave,))
    row = cursor.fetchone()
    conn.close()
    return row["valor"] if row else default


def set_config(clave, valor):
    """Guarda o actualiza un valor de configuración."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO configuracion (clave, valor) VALUES (?, ?) "
        "ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor",
        (clave, str(valor)),
    )
    conn.commit()
    conn.close()


@app.context_processor
def inject_usuario():
    return {
        "usuario": get_usuario_actual(),
        "es_admin": es_admin,
        "es_general": es_general,
        "es_logistica": es_logistica,
        "es_jefe_comision": es_jefe_comision,
        "es_misionero_comun": es_misionero_comun,
        "puede_ver_todos_misioneros": puede_ver_todos_misioneros,
        "puede_crear_misionero": puede_crear_misionero,
        "puede_editar_misionero": puede_editar_misionero,
        "puede_editar_misionero_masa": puede_editar_misionero_masa,
        "puede_eliminar_misionero": puede_eliminar_misionero,
        "puede_marcar_elegido": puede_marcar_elegido,
        "puede_ver_informes": puede_ver_informes,
        "puede_ver_pagos": puede_ver_pagos,
        "puede_exportar_informe_completo": puede_exportar_informe_completo,
        "puede_cargar_asistencia": puede_cargar_asistencia,
        "puede_cargar_pagos": puede_cargar_pagos,
        "puede_eliminar_asistencia": puede_eliminar_asistencia,
    }


def get_dashboard_stats():
    conn = get_connection()
    cursor = conn.cursor()

    stats = {}
    cursor.execute("SELECT COUNT(*) FROM misioneros")
    stats["total_misioneros"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM misioneros WHERE estado_doc != 'Completo' OR estado_doc IS NULL")
    stats["docs_faltantes"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM misioneros WHERE elegido = TRUE")
    stats["misioneros_elegidos"] = cursor.fetchone()[0]

    cursor.execute(
        """
        SELECT c.nombre, COUNT(*) as total
        FROM misioneros m
        JOIN comisiones c ON c.id = m.comision_id
        GROUP BY c.nombre
        ORDER BY total DESC
        """
    )
    stats["comisiones"] = cursor.fetchall()

    cursor.execute(
        """
        SELECT m.id, m.nombres, m.apellidos, SUM(a.puntos) as total
        FROM misioneros m
        LEFT JOIN asistencias a ON a.misionero_id = m.id
        GROUP BY m.id
        ORDER BY total DESC
        LIMIT 10
        """
    )
    stats["top_puntajes"] = cursor.fetchall()

    conn.close()
    return stats


def get_misionero(misionero_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM misioneros WHERE id = ?", (misionero_id,))
    misionero = cursor.fetchone()

    if not misionero:
        conn.close()
        return None

    cursor.execute(
        "SELECT c.nombre FROM comisiones c WHERE c.id = ?",
        (misionero["comision_id"],),
    )
    row = cursor.fetchone()
    comisiones = [row["nombre"]] if row else []

    cursor.execute(
        """
        SELECT tipo, fecha, puntos, notas
        FROM asistencias
        WHERE misionero_id = ?
        ORDER BY id DESC, tipo
        """,
        (misionero_id,),
    )
    asistencias = cursor.fetchall()

    cursor.execute(
        """
        SELECT tipo, SUM(puntos) as total
        FROM asistencias
        WHERE misionero_id = ?
        GROUP BY tipo
        """,
        (misionero_id,),
    )
    puntajes = {r["tipo"]: r["total"] for r in cursor.fetchall()}

    conn.close()
    return {
        "misionero": misionero,
        "comisiones": comisiones,
        "asistencias": asistencias,
        "puntajes": puntajes,
    }


def get_misioneros_list(filtros=None, usuario=None):
    conn = get_connection()
    cursor = conn.cursor()

    where = []
    params = []

    if filtros:
        if filtros.get("q"):
            q = f"%{filtros['q']}%"
            where.append(
                "(m.nombres ILIKE ? OR m.apellidos ILIKE ? OR m.telefono ILIKE ? OR m.ciudad ILIKE ?)"
            )
            params.extend([q, q, q, q])
        if filtros.get("comision"):
            where.append("c.nombre = ?")
            params.append(filtros["comision"])
        if filtros.get("rol"):
            where.append("m.rol = ?")
            params.append(filtros["rol"])
        if filtros.get("estado_doc"):
            if filtros["estado_doc"] == "faltan":
                where.append("(m.estado_doc != 'Completo' OR m.estado_doc IS NULL)")
            else:
                where.append("m.estado_doc = ?")
                params.append(filtros["estado_doc"])
        if filtros.get("jefe"):
            where.append("m.es_jefe = ?")
            params.append(filtros["jefe"].upper())

    filtro_rol, params_rol = get_filtro_misioneros(usuario)
    if filtro_rol:
        where.append(filtro_rol)
        params.extend(params_rol)

    query = """
        SELECT m.*, c.nombre as comisiones,
               COALESCE((SELECT SUM(puntos) FROM asistencias WHERE misionero_id = m.id), 0) as puntaje_total
        FROM misioneros m
        LEFT JOIN comisiones c ON c.id = m.comision_id
    """
    if where:
        query += " WHERE " + " AND ".join(where)
    query += " GROUP BY m.id, c.nombre ORDER BY m.apellidos, m.nombres"

    cursor.execute(query, params)
    misioneros = cursor.fetchall()

    cursor.execute("SELECT id, nombre FROM comisiones ORDER BY nombre")
    comisiones = cursor.fetchall()

    cursor.execute("SELECT DISTINCT rol FROM misioneros WHERE rol IS NOT NULL ORDER BY rol")
    roles = [r["rol"] for r in cursor.fetchall()]

    cursor.execute("SELECT DISTINCT estado_doc FROM misioneros WHERE estado_doc IS NOT NULL ORDER BY estado_doc")
    estados_doc = [r["estado_doc"] for r in cursor.fetchall()]

    conn.close()
    return misioneros, comisiones, roles, estados_doc


def get_ranking_puntajes(usuario=None):
    conn = get_connection()
    cursor = conn.cursor()

    filtro_rol, params_rol = get_filtro_misioneros(usuario)
    where = ""
    params = []
    if filtro_rol:
        where = "WHERE " + filtro_rol
        params = params_rol

    query = f"""
        SELECT
            m.id,
            m.nombres,
            m.apellidos,
            m.telefono,
            c.nombre as comisiones,
            COALESCE(SUM(CASE WHEN a.tipo = '1RG' THEN a.puntos ELSE 0 END), 0) as RG1,
            COALESCE(SUM(CASE WHEN a.tipo = '2RG' THEN a.puntos ELSE 0 END), 0) as RG2,
            COALESCE(SUM(CASE WHEN a.tipo = '3RG' THEN a.puntos ELSE 0 END), 0) as RG3,
            COALESCE(SUM(CASE WHEN a.tipo = 'Comision' THEN a.puntos ELSE 0 END), 0) as Comisiones,
            COALESCE(SUM(CASE WHEN a.tipo = 'Candy' THEN a.puntos ELSE 0 END), 0) as Candy,
            COALESCE(SUM(a.puntos), 0) as total
        FROM misioneros m
        LEFT JOIN comisiones c ON c.id = m.comision_id
        LEFT JOIN asistencias a ON a.misionero_id = m.id
        {where}
        GROUP BY m.id, c.nombre
        ORDER BY total DESC, m.apellidos, m.nombres
    """
    cursor.execute(query, params)
    ranking = cursor.fetchall()
    conn.close()
    return ranking


def get_ranking_general(filtros=None):
    """Ranking general: solo misioneros (rol='Misionero') que no sean jefes."""
    conn = get_connection()
    cursor = conn.cursor()

    where = ["m.rol = ?", "(m.es_jefe IS NULL OR m.es_jefe != ?)"]
    params = ["Misionero", "SI"]

    if filtros:
        if filtros.get("q"):
            q = f"%{filtros['q']}%"
            where.append("(m.nombres ILIKE ? OR m.apellidos ILIKE ?)")
            params.extend([q, q])
        if filtros.get("comision"):
            where.append("c.nombre = ?")
            params.append(filtros["comision"])

    query = f"""
        SELECT
            m.id,
            m.nombres,
            m.apellidos,
            m.telefono,
            c.nombre as comisiones,
            COALESCE(SUM(CASE WHEN a.tipo = '1RG' THEN a.puntos ELSE 0 END), 0) as RG1,
            COALESCE(SUM(CASE WHEN a.tipo = '2RG' THEN a.puntos ELSE 0 END), 0) as RG2,
            COALESCE(SUM(CASE WHEN a.tipo = '3RG' THEN a.puntos ELSE 0 END), 0) as RG3,
            COALESCE(SUM(CASE WHEN a.tipo = 'Comision' THEN a.puntos ELSE 0 END), 0) as Comisiones,
            COALESCE(SUM(CASE WHEN a.tipo = 'Candy' THEN a.puntos ELSE 0 END), 0) as Candy,
            COALESCE(SUM(a.puntos), 0) as total
        FROM misioneros m
        LEFT JOIN comisiones c ON c.id = m.comision_id
        LEFT JOIN asistencias a ON a.misionero_id = m.id
        WHERE {' AND '.join(where)}
        GROUP BY m.id, c.nombre
        ORDER BY total DESC, m.apellidos, m.nombres
    """
    cursor.execute(query, params)
    ranking = cursor.fetchall()

    cursor.execute("SELECT DISTINCT nombre FROM comisiones ORDER BY nombre")
    comisiones = [r["nombre"] for r in cursor.fetchall()]

    conn.close()
    return ranking, comisiones


def get_puntajes_data(usuario, filtros=None, sort_by="total", sort_order="desc", corte=55):
    """Datos para la vista única de Asistencias/Puntajes.
    Devuelve todos los misioneros visibles según permisos, con puntajes,
    posición en el ranking general y tipos editables."""
    conn = get_connection()
    cursor = conn.cursor()

    # Tipos editables según rol
    rol = usuario["rol"]
    if rol in ("admin", "general"):
        tipos_editables = TIPOS_ASISTENCIA.copy()
    elif rol == "logistica":
        tipos_editables = ["1RG", "2RG", "3RG", "Candy"]
    elif es_jefe_comision(usuario):
        tipos_editables = ["Comision"]
    else:
        tipos_editables = []

    # Filtro base: solo misioneros (no tíos, hijos ni jefes)
    filtro_rol, params_rol = get_filtro_misioneros(usuario)
    where_ranking = ["m.rol = ?", "(m.es_jefe IS NULL OR m.es_jefe != ?)"]
    params_ranking = ["Misionero", "SI"]

    # Ranking general completo (sin límite) para calcular posiciones
    cursor.execute(
        f"""
        SELECT m.id, COALESCE(SUM(a.puntos), 0) as total
        FROM misioneros m
        LEFT JOIN asistencias a ON a.misionero_id = m.id
        WHERE {' AND '.join(where_ranking)}
        GROUP BY m.id
        ORDER BY total DESC, m.apellidos, m.nombres
        """,
        params_ranking,
    )
    ranking_rows = cursor.fetchall()
    posiciones = {row["id"]: idx + 1 for idx, row in enumerate(ranking_rows)}

    # Misioneros visibles según permisos
    where = ["m.rol = ?", "(m.es_jefe IS NULL OR m.es_jefe != ?)"]
    params = ["Misionero", "SI"]
    if filtro_rol:
        where.append(filtro_rol)
        params.extend(params_rol)
    if filtros:
        if filtros.get("q"):
            q = f"%{filtros['q']}%"
            where.append("(m.nombres ILIKE ? OR m.apellidos ILIKE ?)")
            params.extend([q, q])
        if filtros.get("comision"):
            where.append("c.nombre = ?")
            params.append(filtros["comision"])

    # Validación de ordenamiento
    SORT_COLUMNS = {
        "apellidos": "m.apellidos",
        "nombres": "m.nombres",
        "comision": "c.nombre",
        "1RG": "RG1",
        "2RG": "RG2",
        "3RG": "RG3",
        "Comision": "puntos_comision",
        "Candy": "Candy",
        "total": "total",
    }
    sort_by = sort_by if sort_by in SORT_COLUMNS else "total"
    sort_order = "desc" if sort_order == "desc" else "asc"
    order_sql = f"{SORT_COLUMNS[sort_by]} {sort_order}"
    if sort_by == "total":
        order_sql += ", m.apellidos, m.nombres"
    elif sort_by in ("1RG", "2RG", "3RG", "Comision", "Candy"):
        order_sql += ", total DESC, m.apellidos, m.nombres"
    else:
        order_sql += ", total DESC, m.apellidos, m.nombres"

    query = f"""
        SELECT m.id, m.nombres, m.apellidos, m.telefono, c.nombre as comisiones,
               m.rol, m.es_jefe, m.elegido,
               COALESCE(SUM(CASE WHEN a.tipo = '1RG' THEN a.puntos ELSE 0 END), 0) as RG1,
               COALESCE(SUM(CASE WHEN a.tipo = '2RG' THEN a.puntos ELSE 0 END), 0) as RG2,
               COALESCE(SUM(CASE WHEN a.tipo = '3RG' THEN a.puntos ELSE 0 END), 0) as RG3,
               COALESCE(SUM(CASE WHEN a.tipo = 'Comision' THEN a.puntos ELSE 0 END), 0) as puntos_comision,
               COALESCE(SUM(CASE WHEN a.tipo = 'Candy' THEN a.puntos ELSE 0 END), 0) as Candy,
               COALESCE(SUM(a.puntos), 0) as total
        FROM misioneros m
        LEFT JOIN comisiones c ON c.id = m.comision_id
        LEFT JOIN asistencias a ON a.misionero_id = m.id
    """
    query += " WHERE " + " AND ".join(where)
    query += f" GROUP BY m.id, c.nombre ORDER BY {order_sql}"
    cursor.execute(query, params)
    misioneros = cursor.fetchall()

    # Asistencias existentes por misionero
    cursor.execute("SELECT misionero_id, tipo, puntos FROM asistencias")
    asistencias_dict = {}
    for row in cursor.fetchall():
        asistencias_dict.setdefault(row["misionero_id"], {})[row["tipo"]] = row["puntos"]

    # Comisiones para filtro
    cursor.execute("SELECT DISTINCT nombre FROM comisiones ORDER BY nombre")
    comisiones = [r["nombre"] for r in cursor.fetchall()]

    # Últimas asistencias cargadas (solo las visibles para el usuario)
    query_ultimas = """
        SELECT a.*, m.nombres, m.apellidos, m.telefono, u.username as cargado_por
        FROM asistencias a
        JOIN misioneros m ON m.id = a.misionero_id
        LEFT JOIN usuarios u ON u.id = a.usuario_id
    """
    if filtro_rol:
        query_ultimas += " WHERE " + filtro_rol.replace("m.id", "a.misionero_id")
        query_ultimas += " ORDER BY a.id DESC LIMIT 100"
        cursor.execute(query_ultimas, params_rol)
    else:
        query_ultimas += " ORDER BY a.id DESC LIMIT 100"
        cursor.execute(query_ultimas)
    ultimas = cursor.fetchall()

    conn.close()
    return {
        "misioneros": misioneros,
        "asistencias": asistencias_dict,
        "posiciones": posiciones,
        "comisiones": comisiones,
        "ultimas": ultimas,
        "tipos_editables": tipos_editables,
        "total_en_ranking": len(posiciones),
        "corte": corte,
    }


def calcular_tarifa(edad, descuento_menu, tarifas=None):
    """Devuelve el monto que debe pagar un misionero según edad y descuento de menú.

    Si se pasa la lista de tarifas precargada, no consulta la base de datos.
    Si la edad es 0 o no está cargada, se asume adulto para no cobrar tarifa de niño.
    """
    edad = edad or 18
    aplica_descuento_menu = descuento_menu == "SI"

    if tarifas is None:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM tarifas WHERE activa = TRUE ORDER BY id")
        tarifas = cursor.fetchall()
        conn.close()

    # Primero se evalúa la tarifa especial por descuento de menú
    if aplica_descuento_menu:
        for t in tarifas:
            if (
                t["alimentacion_especial"]
                and (t["edad_min"] is None or t["edad_min"] <= edad)
                and (t["edad_max"] is None or t["edad_max"] >= edad)
            ):
                return t["monto"]

    # Luego la tarifa por rango de edad
    for t in tarifas:
        if (
            not t["alimentacion_especial"]
            and (t["edad_min"] is None or t["edad_min"] <= edad)
            and (t["edad_max"] is None or t["edad_max"] >= edad)
        ):
            return t["monto"]

    return 350000


def get_pagados_data(usuario, filtros=None):
    """Devuelve tíos, hijos, jefes y misioneros elegidos con su estado de pago."""
    conn = get_connection()
    cursor = conn.cursor()

    where = [
        "(m.rol IN (?, ?) OR m.es_jefe = ? OR (m.rol = ? AND m.elegido = TRUE))"
    ]
    params = ["Tio", "Hijo", "SI", "Misionero"]

    filtro_rol, params_rol = get_filtro_misioneros(usuario)
    if filtro_rol:
        where.append(filtro_rol)
        params.extend(params_rol)

    if filtros:
        if filtros.get("q"):
            q = f"%{filtros['q']}%"
            where.append("(m.nombres ILIKE ? OR m.apellidos ILIKE ?)")
            params.extend([q, q])
        if filtros.get("comision"):
            where.append("c.nombre = ?")
            params.append(filtros["comision"])

    query = """
        SELECT m.id, m.nombres, m.apellidos, m.rol, m.es_jefe, m.elegido,
               m.edad, m.descuento_menu,
               COALESCE(p.total_pagado, 0) as total_pagado,
               c.nombre as comisiones
        FROM misioneros m
        LEFT JOIN comisiones c ON c.id = m.comision_id
        LEFT JOIN (
            SELECT misionero_id, SUM(monto) as total_pagado
            FROM pagos
            GROUP BY misionero_id
        ) p ON p.misionero_id = m.id
        WHERE """ + " AND ".join(where) + """
        ORDER BY m.apellidos, m.nombres
    """
    cursor.execute(query, params)
    misioneros = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM tarifas WHERE activa = TRUE ORDER BY id")
    tarifas = cursor.fetchall()

    cursor.execute("SELECT DISTINCT nombre FROM comisiones ORDER BY nombre")
    comisiones = [r["nombre"] for r in cursor.fetchall()]

    for m in misioneros:
        m["tarifa"] = calcular_tarifa(m["edad"], m["descuento_menu"], tarifas)
        m["saldo"] = m["tarifa"] - (m["total_pagado"] or 0)

    def categoria(m):
        if m["rol"] == "Tio":
            return "tios"
        if m["rol"] == "Hijo":
            return "hijos"
        if m["es_jefe"] == "SI":
            return "jefes"
        if m["elegido"]:
            return "elegidos"
        return "otros"

    conteos = {
        "tios": {"M": 0, "F": 0, "I": 0},
        "hijos": {"M": 0, "F": 0, "I": 0},
        "jefes": {"M": 0, "F": 0, "I": 0},
        "elegidos": {"M": 0, "F": 0, "I": 0},
    }
    for m in misioneros:
        cat = categoria(m)
        if cat in conteos:
            sexo = inferir_sexo(m["nombres"])
            conteos[cat][sexo] += 1

    total_por_sexo = {
        "M": sum(v["M"] for v in conteos.values()),
        "F": sum(v["F"] for v in conteos.values()),
        "I": sum(v["I"] for v in conteos.values()),
    }

    resumen = {
        "total": len(misioneros),
        "pagaron": sum(1 for m in misioneros if (m["total_pagado"] or 0) >= m["tarifa"]),
        "faltan": sum(1 for m in misioneros if (m["total_pagado"] or 0) < m["tarifa"]),
        "recaudado": sum(m["total_pagado"] or 0 for m in misioneros),
        "esperado": sum(m["tarifa"] for m in misioneros),
        "conteos": conteos,
        "total_por_sexo": total_por_sexo,
    }

    conn.close()
    return {
        "misioneros": misioneros,
        "comisiones": comisiones,
        "resumen": resumen,
    }


@app.route("/")
@login_required
def index():
    stats = get_dashboard_stats()
    return render_template("index.html", stats=stats)


@app.route("/misioneros", methods=["GET", "POST"])
@login_required
def misioneros():
    usuario = get_usuario_actual()
    if request.method == "POST":
        if not puede_editar_misionero_masa(usuario):
            flash("No tenés permiso para editar misioneros", "danger")
            return redirect(url_for("misioneros"))

        ids = request.form.getlist("misionero_id")
        if not ids:
            flash("No hay misioneros para actualizar", "warning")
        else:
            conn = get_connection()
            cursor = conn.cursor()
            actualizados = 0
            for mid in ids:
                rol = request.form.get(f"rol_{mid}", "").strip() or None
                es_jefe = request.form.get(f"es_jefe_{mid}", "").strip() or None
                comision_id = request.form.get(f"comision_id_{mid}") or None
                estado_doc = request.form.get(f"estado_doc_{mid}", "").strip() or None
                cursor.execute(
                    "UPDATE misioneros SET rol = ?, es_jefe = ?, comision_id = ?, estado_doc = ? WHERE id = ?",
                    (rol, es_jefe, comision_id, estado_doc, mid),
                )
                actualizados += cursor.rowcount
            conn.commit()
            conn.close()
            flash(f"Asignaciones actualizadas para {actualizados} misionero(s)", "success")
        return redirect(url_for(
            "misioneros",
            q=request.form.get("q", ""),
            comision=request.form.get("comision", ""),
            rol=request.form.get("rol", ""),
            estado_doc=request.form.get("estado_doc", ""),
            jefe=request.form.get("jefe", ""),
        ))

    filtros = {
        "q": request.args.get("q", "").strip(),
        "comision": request.args.get("comision", "").strip(),
        "rol": request.args.get("rol", "").strip(),
        "estado_doc": request.args.get("estado_doc", "").strip(),
        "jefe": request.args.get("jefe", "").strip(),
    }
    misioneros, comisiones, roles, estados_doc = get_misioneros_list(filtros, usuario)

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM misioneros WHERE rol IS NULL OR rol = ''")
    sin_rol = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM misioneros WHERE rol = ?", ("Misionero",))
    total_misioneros = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM misioneros WHERE rol = ?", ("Tio",))
    total_tios = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM misioneros WHERE rol = ?", ("Hijo",))
    total_hijos = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM misioneros WHERE es_jefe = ?", ("SI",))
    total_jefes = cursor.fetchone()[0]
    conn.close()

    return render_template(
        "misioneros.html",
        misioneros=misioneros,
        comisiones=comisiones,
        roles=roles,
        estados_doc=estados_doc,
        filtros=filtros,
        puede_editar=puede_editar_misionero_masa(usuario),
        puede_crear=puede_crear_misionero(usuario),
        puede_editar_ficha=puede_editar_misionero(usuario),
        puede_eliminar=puede_eliminar_misionero(usuario),
        conteos={
            "sin_rol": sin_rol,
            "misionero": total_misioneros,
            "tio": total_tios,
            "hijo": total_hijos,
            "jefe": total_jefes,
        },
    )


@app.route("/misioneros/<int:misionero_id>")
@login_required
def misionero(misionero_id):
    usuario = get_usuario_actual()
    if not puede_ver_misionero(usuario, misionero_id):
        flash("No tenés permiso para ver este misionero", "danger")
        return redirect(url_for("misioneros"))
    data = get_misionero(misionero_id)
    if not data:
        flash("Misionero no encontrado", "danger")
        return redirect(url_for("misioneros"))
    return render_template("misionero.html", **data, tipos=TIPOS_ASISTENCIA)


@app.route("/misioneros/<int:misionero_id>/editar", methods=["POST"])
@role_required("admin", "general")
def editar_misionero(misionero_id):
    campos = [
        "nombres", "apellidos", "telefono", "edad", "email", "ciudad",
        "direccion", "rol", "es_jefe", "talle_remera", "emergencia_nombre",
        "emergencia_telefono", "tratamiento_especial", "tratamiento_detalle",
        "alimentacion_especial", "alimentacion_detalle", "descuento_menu", "padre_nombre",
        "padre_telefono", "madre_nombre", "madre_telefono", "doc_requerido",
        "estado_doc"
    ]
    datos = {campo: request.form.get(campo) or None for campo in campos}
    if datos["edad"]:
        try:
            datos["edad"] = int(datos["edad"])
        except ValueError:
            datos["edad"] = None

    conn = get_connection()
    cursor = conn.cursor()
    sets = ", ".join([f"{k} = ?" for k in datos.keys()])
    cursor.execute(f"UPDATE misioneros SET {sets} WHERE id = ?", tuple(datos.values()) + (misionero_id,))
    conn.commit()
    conn.close()

    flash("Datos actualizados correctamente", "success")
    return redirect(url_for("misionero", misionero_id=misionero_id))


@app.route("/misioneros/<int:misionero_id>/eliminar", methods=["POST"])
@role_required("admin", "general")
def eliminar_misionero(misionero_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT nombres, apellidos FROM misioneros WHERE id = ?", (misionero_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        flash("Misionero no encontrado", "danger")
        return redirect(url_for("misioneros"))

    nombre = f"{row['nombres']} {row['apellidos']}".strip()
    cursor.execute("DELETE FROM misioneros WHERE id = ?", (misionero_id,))
    conn.commit()
    conn.close()

    flash(f"Misionero {nombre} eliminado correctamente", "success")
    return redirect(url_for("misioneros"))


PUNTOS_TIPO = {"1RG": 2, "2RG": 2, "3RG": 2, "Candy": 1}


def _guardar_asistencia(conn, misionero_id, usuario_id, tipo, puntos):
    """Inserta, actualiza o elimina una asistencia según los puntos indicados.
    Las asistencias no llevan fecha: cada tipo representa un contador/concepto."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id FROM asistencias WHERE misionero_id = ? AND tipo = ? LIMIT 1",
        (misionero_id, tipo),
    )
    existente = cursor.fetchone()
    try:
        valor = float(puntos) if puntos is not None and puntos != "" else 0
    except (ValueError, TypeError):
        valor = 0
    if tipo == "Comision":
        valor = max(0.0, min(3.0, round(valor * 2) / 2))
    if valor > 0:
        if existente:
            cursor.execute(
                "UPDATE asistencias SET puntos = ?, usuario_id = ? WHERE id = ?",
                (valor, usuario_id, existente["id"]),
            )
        else:
            cursor.execute(
                "INSERT INTO asistencias (misionero_id, usuario_id, tipo, puntos) VALUES (?, ?, ?, ?)",
                (misionero_id, usuario_id, tipo, valor),
            )
    elif existente:
        cursor.execute("DELETE FROM asistencias WHERE id = ?", (existente["id"],))


PUNTOS_CHECKBOX = {"1RG": 2, "2RG": 2, "3RG": 2, "Candy": 1, "Comision": 1}


@app.route("/misioneros/nuevo", methods=["GET", "POST"])
@login_required
def nuevo_misionero():
    usuario = get_usuario_actual()
    if not puede_crear_misionero(usuario):
        flash("No tenés permiso para crear misioneros", "danger")
        return redirect(url_for("misioneros"))

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nombre FROM comisiones ORDER BY nombre")
    comisiones = cursor.fetchall()
    conn.close()

    if request.method == "POST":
        nombres = request.form.get("nombres", "").strip()
        apellidos = request.form.get("apellidos", "").strip()
        telefono = request.form.get("telefono", "").strip().replace(" ", "")
        edad = request.form.get("edad", "").strip()
        email = request.form.get("email", "").strip() or None
        ciudad = request.form.get("ciudad", "").strip() or None
        direccion = request.form.get("direccion", "").strip() or None
        rol = request.form.get("rol", "Misionero").strip() or "Misionero"
        es_jefe = request.form.get("es_jefe", "NO").strip() or "NO"
        comision_id = request.form.get("comision_id") or None
        estado_doc = request.form.get("estado_doc", "").strip() or None

        if not nombres or not apellidos:
            flash("El nombre y el apellido son obligatorios", "danger")
            return render_template("nuevo_misionero.html", comisiones=comisiones, datos=request.form)

        try:
            edad = int(edad) if edad else None
        except ValueError:
            edad = None

        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO misioneros (
                    nombres, apellidos, telefono, edad, email, ciudad, direccion,
                    rol, es_jefe, comision_id, estado_doc, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    nombres, apellidos, telefono, edad, email, ciudad, direccion,
                    rol, es_jefe, comision_id, estado_doc, datetime.now().isoformat(),
                ),
            )
            misionero_id = cursor.fetchone()["id"]

            for tipo in request.form.getlist("asistencias"):
                if tipo in PUNTOS_CHECKBOX:
                    _guardar_asistencia(conn, misionero_id, usuario["id"], tipo, PUNTOS_CHECKBOX[tipo])

            conn.commit()
            flash(f"Misionero {nombres} {apellidos} creado correctamente", "success")
            return redirect(url_for("misionero", misionero_id=misionero_id))
        except Exception as e:
            conn.rollback()
            flash(f"Error al crear misionero: {e}", "danger")
            return render_template("nuevo_misionero.html", comisiones=comisiones, datos=request.form)
        finally:
            conn.close()

    return render_template("nuevo_misionero.html", comisiones=comisiones, datos={})
@app.route("/asistencias/<int:asistencia_id>/eliminar", methods=["POST"])
@login_required
def eliminar_asistencia(asistencia_id):
    usuario = get_usuario_actual()
    if not puede_eliminar_asistencia(usuario, asistencia_id):
        flash("No tenés permiso para eliminar esta asistencia", "danger")
        return redirect(url_for("puntajes"))

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM asistencias WHERE id = ?", (asistencia_id,))
    conn.commit()
    conn.close()
    flash("Asistencia eliminada", "success")
    return redirect(url_for("puntajes"))


@app.route("/informes")
@login_required
def informes():
    usuario = get_usuario_actual()
    if not puede_ver_informes(usuario):
        flash("No tenés permiso para ver informes", "danger")
        return redirect(url_for("index"))
    corte = int(get_config("corte_ranking", 55) or 55)
    return render_template("informes.html", corte=corte)


@app.route("/informe/elegidos")
@login_required
def informe_elegidos():
    pdf = generar_informe_top_pdf()
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": "inline; filename=misioneros_elegidos.pdf"},
    )


@app.route("/exportar/<tipo>")
@login_required
def exportar(tipo):
    usuario = get_usuario_actual()
    conn = get_connection()

    if tipo == "misioneros":
        if not puede_exportar_informe_completo(usuario):
            conn.close()
            flash("No tenés permiso para exportar este informe", "danger")
            return redirect(url_for("informes"))
        df = pd.read_sql_query(
            """
            SELECT m.*, c.nombre as comisiones,
                   COALESCE((SELECT SUM(puntos) FROM asistencias WHERE misionero_id = m.id), 0) as puntaje_total
            FROM misioneros m
            LEFT JOIN comisiones c ON c.id = m.comision_id
            ORDER BY m.apellidos, m.nombres
            """,
            conn,
        )
    elif tipo == "comisiones":
        where = ""
        params = []
        if usuario["rol"] == "comision":
            where = "WHERE m.comision_id = ?"
            params = [usuario["comision_id"]]
        df = pd.read_sql_query(
            f"""
            SELECT c.nombre as comision, m.nombres, m.apellidos, m.telefono, m.ciudad, m.rol
            FROM misioneros m
            JOIN comisiones c ON c.id = m.comision_id
            {where}
            ORDER BY c.nombre, m.apellidos, m.nombres
            """,
            conn,
            params=params,
        )
    elif tipo == "puntajes":
        where = ""
        params = []
        if usuario["rol"] == "comision":
            where = "WHERE m.comision_id = ?"
            params = [usuario["comision_id"]]
        df = pd.read_sql_query(
            f"""
            SELECT m.nombres, m.apellidos, m.telefono, c.nombre as comision,
                   SUM(CASE WHEN a.tipo = '1RG' THEN a.puntos ELSE 0 END) as RG1,
                   SUM(CASE WHEN a.tipo = '2RG' THEN a.puntos ELSE 0 END) as RG2,
                   SUM(CASE WHEN a.tipo = '3RG' THEN a.puntos ELSE 0 END) as RG3,
                   SUM(CASE WHEN a.tipo = 'Comision' THEN a.puntos ELSE 0 END) as Comisiones,
                   SUM(CASE WHEN a.tipo = 'Candy' THEN a.puntos ELSE 0 END) as Candy,
                   COALESCE(SUM(a.puntos), 0) as Total
            FROM misioneros m
            LEFT JOIN comisiones c ON c.id = m.comision_id
            LEFT JOIN asistencias a ON a.misionero_id = m.id
            {where}
            GROUP BY m.id, c.nombre
            ORDER BY Total DESC
            """,
            conn,
            params=params,
        )
    elif tipo == "docs_faltantes":
        if not puede_exportar_informe_completo(usuario):
            conn.close()
            flash("No tenés permiso para exportar este informe", "danger")
            return redirect(url_for("informes"))
        df = pd.read_sql_query(
            """
            SELECT nombres, apellidos, telefono, doc_requerido, estado_doc
            FROM misioneros
            WHERE estado_doc != 'Completo' OR estado_doc IS NULL
            ORDER BY apellidos, nombres
            """,
            conn,
        )
    elif tipo == "no_elegidos":
        if not puede_exportar_informe_completo(usuario):
            conn.close()
            flash("No tenés permiso para exportar este informe", "danger")
            return redirect(url_for("informes"))
        df = pd.read_sql_query(
            """
            SELECT
                m.nombres AS "Nombre",
                m.apellidos AS "Apellido",
                m.telefono AS "Celular"
            FROM misioneros m
            WHERE m.rol = 'Misionero'
              AND (m.es_jefe IS NULL OR m.es_jefe != 'SI')
              AND (m.elegido IS NULL OR m.elegido = FALSE)
            ORDER BY m.apellidos, m.nombres
            """,
            conn,
        )
    else:
        conn.close()
        flash("Informe no válido", "danger")
        return redirect(url_for("informes"))

    conn.close()

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Informe")
    output.seek(0)

    return Response(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=informe_{tipo}.xlsx"},
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM usuarios WHERE username = ? AND activo = TRUE",
            (username,),
        )
        usuario = cursor.fetchone()
        conn.close()

        if usuario and verify_password(password, usuario["password_hash"]):
            session["usuario_id"] = usuario["id"]
            flash(f"Bienvenido, {usuario['username']}", "success")
            return redirect(url_for("index"))

        flash("Usuario o contraseña incorrectos", "danger")

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.pop("usuario_id", None)
    flash("Sesión cerrada", "info")
    return redirect(url_for("login"))


@app.route("/puntajes", methods=["GET", "POST"])
@login_required
def puntajes():
    usuario = get_usuario_actual()
    if request.method == "GET":
        filtros = {
            "q": request.args.get("q", "").strip(),
            "comision": request.args.get("comision", "").strip(),
        }
        sort_by = request.args.get("sort", "total").strip()
        sort_order = request.args.get("order", "desc").strip()
    else:
        filtros = {
            "q": request.form.get("q", "").strip(),
            "comision": request.form.get("comision", "").strip(),
        }
        sort_by = request.form.get("sort", "total").strip()
        sort_order = request.form.get("order", "desc").strip()

    corte = int(get_config("corte_ranking", 55) or 55)
    data = get_puntajes_data(usuario, filtros, sort_by, sort_order, corte=corte)

    if request.method == "POST":
        conn = get_connection()
        try:
            cursor = conn.cursor()
            guardados = 0
            for misionero_id in set(request.form.getlist("misionero_ids")):
                mid = int(misionero_id)
                for tipo in data["tipos_editables"]:
                    campo = f"asist_{mid}_{tipo}"
                    if tipo in ("1RG", "2RG", "3RG", "Candy"):
                        puntos = PUNTOS_TIPO[tipo] if campo in request.form else 0
                    else:
                        puntos = request.form.get(campo, "0") or "0"
                    if not puede_cargar_asistencia(usuario, mid, tipo):
                        continue
                    _guardar_asistencia(conn, mid, usuario["id"], tipo, puntos)
                    guardados += 1

                # Actualizar campo elegido (solo admin y general)
                if puede_marcar_elegido(usuario):
                    elegido = f"elegido_{mid}" in request.form
                    cursor.execute(
                        """
                        UPDATE misioneros
                        SET elegido = ?
                        WHERE id = ?
                        """,
                        (elegido, mid),
                    )
            conn.commit()
            flash("Asistencias y estados guardados", "success")
        except Exception as e:
            conn.rollback()
            flash(f"Error al guardar asistencias: {e}", "danger")
        finally:
            conn.close()
        return redirect(url_for("puntajes", q=filtros["q"], comision=filtros["comision"], sort=sort_by, order=sort_order))

    return render_template(
        "puntajes.html",
        misioneros=data["misioneros"],
        asistencias=data["asistencias"],
        posiciones=data["posiciones"],
        comisiones=data["comisiones"],
        ultimas=data["ultimas"],
        tipos=TIPOS_ASISTENCIA,
        tipos_editables=data["tipos_editables"],
        total_en_ranking=data["total_en_ranking"],
        filtros=filtros,
        sort_by=sort_by,
        sort_order=sort_order,
        corte=corte,
        es_jefe_general=es_jefe_general(usuario),
        es_jefe_comision=es_jefe_comision(usuario),
        es_misionero_comun=es_misionero_comun(usuario),
        puede_eliminar=puede_eliminar_asistencia,
    )




@app.route("/pagados", methods=["GET", "POST"])
@login_required
def pagados():
    usuario = get_usuario_actual()
    if not puede_ver_pagos(usuario):
        flash("No tenés permiso para ver los pagos", "danger")
        return redirect(url_for("index"))

    filtros = {
        "q": request.args.get("q", "").strip() if request.method == "GET" else request.form.get("q", "").strip(),
        "comision": request.args.get("comision", "").strip() if request.method == "GET" else request.form.get("comision", "").strip(),
    }

    data = get_pagados_data(usuario, filtros)

    if request.method == "POST":
        if not puede_cargar_pagos(usuario):
            flash("No tenés permiso para cargar pagos", "danger")
            return redirect(url_for("pagados", q=filtros["q"], comision=filtros["comision"]))

        conn = get_connection()
        cursor = conn.cursor()
        actualizados = 0
        for misionero_id in set(request.form.getlist("misionero_ids")):
            mid = int(misionero_id)
            monto_str = request.form.get(f"pago_{mid}", "").strip().replace(".", "").replace(",", "")
            if not monto_str:
                continue
            try:
                monto = int(monto_str)
            except ValueError:
                continue
            if monto == 0:
                continue
            cursor.execute(
                "INSERT INTO pagos (misionero_id, monto, fecha, notas) VALUES (?, ?, CURRENT_TIMESTAMP, ?)",
                (mid, monto, "Carga desde pantalla de pagos"),
            )
            actualizados += 1
        conn.commit()
        conn.close()
        flash(f"Pagos registrados para {actualizados} persona(s)", "success")
        return redirect(url_for("pagados", q=filtros["q"], comision=filtros["comision"]))

    return render_template(
        "pagados.html",
        misioneros=data["misioneros"],
        comisiones=data["comisiones"],
        resumen=data["resumen"],
        filtros=filtros,
        puede_cargar=puede_cargar_pagos(usuario),
    )


@app.route("/migrar", methods=["POST"])
@login_required
@role_required("admin")
def migrar():
    """Ejecuta las migraciones de esquema de base de datos."""
    resultados = ejecutar_migraciones()
    if all(r["ok"] for r in resultados):
        flash(resumen_texto(resultados), "success")
    else:
        flash(resumen_texto(resultados), "danger")
    return redirect(url_for("index"))


@app.route("/usuarios")
@role_required("admin")
def usuarios():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT u.*, c.nombre as comision_nombre
        FROM usuarios u
        LEFT JOIN comisiones c ON c.id = u.comision_id
        ORDER BY u.rol, u.username
        """
    )
    usuarios_lista = cursor.fetchall()
    conn.close()
    return render_template("usuarios.html", usuarios=usuarios_lista)


@app.route("/usuarios/nuevo", methods=["GET", "POST"])
@role_required("admin")
def nuevo_usuario():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nombre FROM comisiones ORDER BY nombre")
    comisiones = cursor.fetchall()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        rol = request.form.get("rol", "")
        comision_id = request.form.get("comision_id") or None
        es_jefe = True if request.form.get("es_jefe") else False

        if not username or not password or rol not in ("admin", "logistica", "comision"):
            conn.close()
            flash("Complete todos los campos obligatorios", "warning")
            return render_template("usuario_form.html", comisiones=comisiones)

        if rol == "comision" and not comision_id:
            conn.close()
            flash("Debe seleccionar una comisión para el rol de comisión", "warning")
            return render_template("usuario_form.html", comisiones=comisiones)

        if rol != "comision":
            comision_id = None
            es_jefe = False

        try:
            cursor.execute(
                "INSERT INTO usuarios (username, password_hash, rol, comision_id, es_jefe) VALUES (?, ?, ?, ?, ?)",
                (username, hash_password(password), rol, comision_id, es_jefe),
            )
            conn.commit()
            flash("Usuario creado correctamente", "success")
            conn.close()
            return redirect(url_for("usuarios"))
        except Exception:
            conn.close()
            flash("El nombre de usuario ya existe", "danger")
            return render_template("usuario_form.html", comisiones=comisiones)

    conn.close()
    return render_template("usuario_form.html", comisiones=comisiones)


@app.route("/usuarios/nuevo-jefe-comision", methods=["GET", "POST"])
@role_required("admin")
def nuevo_jefe_comision():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nombre FROM comisiones ORDER BY nombre")
    comisiones = cursor.fetchall()

    cursor.execute(
        """
        SELECT u.id, u.username, c.nombre as comision_nombre, u.activo
        FROM usuarios u
        LEFT JOIN comisiones c ON c.id = u.comision_id
        WHERE u.rol = 'comision' AND u.es_jefe = TRUE
        ORDER BY c.nombre, u.username
        """
    )
    jefes_existentes = cursor.fetchall()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        comision_id = request.form.get("comision_id") or None

        if not username or not password or not comision_id:
            conn.close()
            flash("Complete todos los campos obligatorios", "warning")
            return render_template("usuario_jefe_form.html", comisiones=comisiones)

        try:
            cursor.execute(
                "INSERT INTO usuarios (username, password_hash, rol, comision_id, es_jefe) VALUES (?, ?, ?, ?, ?)",
                (username, hash_password(password), "comision", comision_id, TRUE),
            )
            conn.commit()
            flash("Jefe de comisión creado correctamente", "success")
            conn.close()
            return redirect(url_for("usuarios"))
        except Exception:
            conn.close()
            flash("El nombre de usuario ya existe", "danger")
            return render_template("usuario_jefe_form.html", comisiones=comisiones, jefes=jefes_existentes)

    conn.close()
    return render_template("usuario_jefe_form.html", comisiones=comisiones, jefes=jefes_existentes)


@app.route("/usuarios/<int:usuario_id>/editar", methods=["GET", "POST"])
@role_required("admin")
def editar_usuario(usuario_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,))
    usuario_edit = cursor.fetchone()

    if not usuario_edit:
        conn.close()
        flash("Usuario no encontrado", "danger")
        return redirect(url_for("usuarios"))

    cursor.execute("SELECT id, nombre FROM comisiones ORDER BY nombre")
    comisiones = cursor.fetchall()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        rol = request.form.get("rol", "")
        comision_id = request.form.get("comision_id") or None
        es_jefe = True if request.form.get("es_jefe") else False
        password = request.form.get("password", "")

        if not username:
            conn.close()
            flash("El nombre de usuario es obligatorio", "warning")
            return render_template("usuario_form.html", usuario=usuario_edit, comisiones=comisiones)

        if rol not in ("admin", "logistica", "comision"):
            conn.close()
            flash("Rol no válido", "warning")
            return render_template("usuario_form.html", usuario=usuario_edit, comisiones=comisiones)

        if rol == "comision" and not comision_id:
            conn.close()
            flash("Debe seleccionar una comisión para el rol de comisión", "warning")
            return render_template("usuario_form.html", usuario=usuario_edit, comisiones=comisiones)

        if rol != "comision":
            comision_id = None
            es_jefe = False

        # Validar que el nuevo nombre no esté en uso por otro usuario
        if username != usuario_edit["username"]:
            cursor.execute("SELECT id FROM usuarios WHERE username = ?", (username,))
            if cursor.fetchone():
                conn.close()
                flash("El nombre de usuario ya existe", "danger")
                return render_template("usuario_form.html", usuario=usuario_edit, comisiones=comisiones)

        campos = ["username = ?", "rol = ?", "comision_id = ?", "es_jefe = ?"]
        valores = [username, rol, comision_id, es_jefe]
        if password:
            campos.append("password_hash = ?")
            valores.append(hash_password(password))
        valores.append(usuario_id)

        cursor.execute(
            f"UPDATE usuarios SET {', '.join(campos)} WHERE id = ?",
            tuple(valores),
        )
        conn.commit()
        conn.close()
        flash("Usuario actualizado correctamente", "success")
        return redirect(url_for("usuarios"))

    conn.close()
    return render_template("usuario_form.html", usuario=usuario_edit, comisiones=comisiones)


@app.route("/usuarios/<int:usuario_id>/eliminar", methods=["POST"])
@role_required("admin")
def eliminar_usuario(usuario_id):
    usuario_actual = get_usuario_actual()
    if usuario_actual["id"] == usuario_id:
        flash("No podés eliminar tu propio usuario", "danger")
        return redirect(url_for("usuarios"))

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
    conn.commit()
    conn.close()
    flash("Usuario eliminado", "success")
    return redirect(url_for("usuarios"))


@app.route("/recuperar-elegidos", methods=["GET", "POST"])
@role_required("admin")
def recuperar_elegidos():
    """Permite subir un PDF histórico de elegidos y marcar como elegidos los misioneros listados."""
    from scripts.recuperar_elegidos_pdf import extraer_elegidos_pdf, buscar_misionero
    import tempfile
    from werkzeug.utils import secure_filename

    resultado = None
    if request.method == "POST":
        archivo = request.files.get("pdf")
        if not archivo or archivo.filename == "":
            flash("Debes seleccionar un archivo PDF", "warning")
            return redirect(url_for("recuperar_elegidos"))

        filename = secure_filename(archivo.filename)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            archivo.save(tmp.name)
            tmp_path = tmp.name

        try:
            elegidos = extraer_elegidos_pdf(tmp_path)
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

            resultado = {
                "total_pdf": len(elegidos),
                "marcados": marcados,
                "no_encontrados": no_encontrados,
            }
            flash(
                f"Se marcaron {marcados} de {len(elegidos)} misioneros como elegidos.",
                "success",
            )
        finally:
            os.unlink(tmp_path)

    return render_template("recuperar_elegidos.html", resultado=resultado)


init_db()

# Ejecutar migraciones de esquema automáticamente al iniciar la aplicación.
# Esto garantiza que columnas como 'elegido' existan en entornos
# donde no se puedan correr comandos shell manualmente.
try:
    ejecutar_migraciones()
except Exception as exc:
    print(f"Error ejecutando migraciones automáticas: {exc}")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
