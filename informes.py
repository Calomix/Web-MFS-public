import os
import tempfile
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from fpdf import FPDF, FontFace

from database import get_connection

# Paleta de colores
COLOR_PRIMARIO = (52, 152, 219)
COLOR_SECUNDARIO = (108, 117, 125)
COLOR_ACENTO = (255, 193, 7)
COLOR_FONDO = (248, 249, 250)
COLOR_BORDE = (222, 226, 230)
COLOR_TEXTO = (33, 37, 41)
COLOR_BLANCO = (255, 255, 255)


def _find_system_font():
    """Busca una fuente TrueType disponible en el sistema para soportar Unicode."""
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def _get_elegidos():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT m.id, m.nombres, m.apellidos, m.telefono, c.nombre as comision,
               COALESCE(SUM(a.puntos), 0) as total
        FROM misioneros m
        LEFT JOIN comisiones c ON c.id = m.comision_id
        LEFT JOIN asistencias a ON a.misionero_id = m.id
        WHERE m.rol = ? AND (m.es_jefe IS NULL OR m.es_jefe != ?)
          AND m.elegido = TRUE
        GROUP BY m.id, c.nombre
        ORDER BY total DESC, m.apellidos, m.nombres
        """,
        ("Misionero", "SI"),
    )
    rows = cursor.fetchall()
    conn.close()
    return rows


def _get_talles(elegidos):
    conn = get_connection()
    cursor = conn.cursor()
    ids = tuple(m["id"] for m in elegidos) if elegidos else (0,)
    placeholders = ",".join("?" for _ in ids)
    cursor.execute(
        f"""
        SELECT COALESCE(NULLIF(talle_remera, ''), 'Sin talle') as talle, COUNT(*) as total
        FROM misioneros
        WHERE id IN ({placeholders})
        GROUP BY talle
        """,
        ids,
    )
    rows = {r["talle"]: r["total"] for r in cursor.fetchall()}
    conn.close()

    # Orden fijo por talla
    orden_talles = ["XS", "S", "M", "L", "XL", "XXL", "XXXL"]
    resultado = []
    for talle in orden_talles:
        if talle in rows:
            resultado.append((talle, rows[talle]))
    # Agregar cualquier otro talle no estándar al final
    for talle, total in rows.items():
        if talle not in orden_talles:
            resultado.append((talle, total))
    return resultado


def _tiene_info_salud(m):
    """Devuelve True si el misionero tiene algún dato de salud o alimentación relevante."""
    tratamiento = (m["tratamiento_especial"] or "").strip()
    tratamiento_detalle = (m["tratamiento_detalle"] or "").strip()
    alimentacion = (m["alimentacion_especial"] or "").strip()
    alimentacion_detalle = (m["alimentacion_detalle"] or "").strip()
    return (
        (tratamiento and tratamiento != "NO")
        or (alimentacion and alimentacion != "NO")
        or tratamiento_detalle
        or alimentacion_detalle
    )


def _get_viajeros_salud(solo_especiales=True):
    """Devuelve tíos, hijos, jefes y misioneros elegidos con datos de salud.

    Si solo_especiales es True, solo incluye a quienes tengan información
    de tratamiento o alimentación especial distinta a "NO".
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT m.nombres, m.apellidos, m.rol, m.es_jefe, m.elegido,
               m.tratamiento_especial, m.tratamiento_detalle,
               m.alimentacion_especial, m.alimentacion_detalle,
               c.nombre as comision
        FROM misioneros m
        LEFT JOIN comisiones c ON c.id = m.comision_id
        WHERE m.rol IN (?, ?)
           OR m.es_jefe = ?
           OR (m.rol = ? AND m.elegido = TRUE)
        ORDER BY m.apellidos, m.nombres
        """,
        ("Tio", "Hijo", "SI", "Misionero"),
    )
    rows = cursor.fetchall()
    conn.close()

    filas = []
    for m in rows:
        if solo_especiales and not _tiene_info_salud(m):
            continue
        nombre_completo = f"{m['apellidos'] or ''}, {m['nombres'] or ''}".strip(", ")
        filas.append([
            nombre_completo,
            m["tratamiento_detalle"] or "-",
            m["alimentacion_detalle"] or "-",
        ])
    return filas


def _generar_grafico_barras(datos, titulo, xlabel, ylabel, color="#0d6efd"):
    """Genera un PNG con un gráfico de barras y devuelve la ruta del archivo temporal."""
    labels = [str(d[0]) for d in datos]
    values = [int(d[1]) for d in datos]

    fig, ax = plt.subplots(figsize=(8, 4))
    bars = ax.bar(labels, values, color=color, edgecolor="white", linewidth=1.2)
    ax.set_xlabel(xlabel, fontsize=11)
    ax.set_ylabel(ylabel, fontsize=11)
    ax.set_title(titulo, fontsize=13, fontweight="bold", pad=15)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_axisbelow(True)
    ax.yaxis.grid(True, linestyle="--", alpha=0.4)
    for bar, v in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.1,
            str(v),
            ha="center",
            va="bottom",
            fontsize=10,
            fontweight="bold",
        )
    plt.tight_layout()

    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    plt.savefig(tmp.name, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return tmp.name


def _generar_grafico_torta(datos, titulo):
    """Genera un PNG con un gráfico de torta y devuelve la ruta del archivo temporal."""
    labels = [str(d[0]) for d in datos]
    values = [int(d[1]) for d in datos]
    colores = plt.cm.Set3.colors[: len(labels)]

    fig, ax = plt.subplots(figsize=(6, 6))
    wedges, texts, autotexts = ax.pie(
        values,
        labels=labels,
        autopct="%1.0f%%",
        startangle=90,
        colors=colores,
        textprops={"fontsize": 10},
        wedgeprops={"edgecolor": "white", "linewidth": 2},
    )
    for autotext in autotexts:
        autotext.set_fontsize(10)
        autotext.set_fontweight("bold")
    ax.set_title(titulo, fontsize=13, fontweight="bold", pad=20)
    plt.tight_layout()

    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    plt.savefig(tmp.name, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return tmp.name


class _PDF(FPDF):
    def header(self):
        self.set_fill_color(*COLOR_FONDO)
        self.rect(0, 0, self.w, 22, style="F")
        self.set_font(self._font_family, "B", 10)
        self.set_text_color(*COLOR_SECUNDARIO)
        self.cell(0, 10, "Misiones 2026 - Informe de Misioneros", align="L")
        self.set_font(self._font_family, "", 9)
        self.cell(0, 10, f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}", align="R")
        self.ln(14)

    def footer(self):
        self.set_y(-15)
        self.set_font(self._font_family, "", 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, f"Página {self.page_no()}", align="C")

    def _titulo_seccion(self, texto):
        self.set_font(self._font_family, "B", 13)
        self.set_text_color(*COLOR_PRIMARIO)
        self.cell(0, 10, texto, ln=True)
        self.set_text_color(*COLOR_TEXTO)
        self.set_font(self._font_family, "", 9)

    def _subtitulo(self, texto):
        self.set_font(self._font_family, "B", 11)
        self.set_text_color(*COLOR_TEXTO)
        self.cell(0, 8, texto, ln=True)
        self.set_font(self._font_family, "", 9)

    def _caja_resumen(self, titulo, valor):
        self.set_fill_color(*COLOR_PRIMARIO)
        self.set_text_color(*COLOR_BLANCO)
        self.set_font(self._font_family, "B", 9)
        self.cell(45, 8, f"  {titulo}", ln=0, fill=True)
        self.set_fill_color(*COLOR_FONDO)
        self.set_text_color(*COLOR_TEXTO)
        self.set_font(self._font_family, "B", 11)
        self.cell(25, 8, str(valor), align="C", ln=1, fill=True)
        self.ln(2)


def generar_informe_top_pdf():
    elegidos = _get_elegidos()
    talles = _get_talles(elegidos)
    filas_salud = _get_viajeros_salud()

    # Preparar datos para tablas
    filas_elegidos = []
    for idx, m in enumerate(elegidos, start=1):
        filas_elegidos.append([
            str(idx),
            m["nombres"] or "",
            m["apellidos"] or "",
            m["telefono"] or "",
            m["comision"] or "Sin comisión",
            str(m["total"]),
        ])

    # Conteo por comisión dentro de los elegidos
    conteo_comisiones = {}
    for m in elegidos:
        nombre = m["comision"] or "Sin comisión"
        conteo_comisiones[nombre] = conteo_comisiones.get(nombre, 0) + 1

    # Datos para gráfico de torta
    datos_torta = sorted(conteo_comisiones.items(), key=lambda x: x[1], reverse=True)

    # Agrupar elegidos por comisión
    comisiones_unicas = sorted({m["comision"] or "Sin comisión" for m in elegidos})
    por_comision = {c: [] for c in comisiones_unicas}
    for idx, m in enumerate(elegidos, start=1):
        comision = m["comision"] or "Sin comisión"
        por_comision[comision].append([
            str(idx),
            m["nombres"] or "",
            m["apellidos"] or "",
            m["telefono"] or "",
            str(m["total"]),
        ])

    # Cuadro de honor: todos los que tienen 10 puntos
    cuadro_honor = [m for m in elegidos if float(m["total"]) >= 10]
    filas_honor = []
    for m in cuadro_honor:
        filas_honor.append([
            f"{m['nombres'] or ''} {m['apellidos'] or ''}".strip(),
            m["comision"] or "Sin comisión",
            str(m["total"]),
        ])

    # Crear PDF
    pdf = _PDF()
    font_path = _find_system_font()
    if font_path:
        pdf.add_font("CustomFont", "", font_path, uni=True)
        pdf.add_font("CustomFont", "B", font_path, uni=True)
        pdf._font_family = "CustomFont"
    else:
        pdf._font_family = "Helvetica"

    # ==================== PÁGINA 1 ====================
    pdf.add_page()

    # Título principal con fondo
    pdf.set_fill_color(*COLOR_PRIMARIO)
    pdf.set_text_color(*COLOR_BLANCO)
    pdf.set_font(pdf._font_family, "B", 20)
    pdf.cell(0, 16, "  Misioneros Elegidos", ln=True, fill=True)
    pdf.set_text_color(*COLOR_TEXTO)
    pdf.set_font(pdf._font_family, "", 11)
    pdf.cell(0, 8, "  Ranking de Asistencias", ln=True)
    pdf.ln(6)

    # Cajas de resumen
    pdf._caja_resumen("Total en ranking", len(elegidos))
    pdf.ln(4)

    # Tabla resumen por comisión
    pdf._titulo_seccion("Distribución por comisión")
    with pdf.table(width=90, col_widths=(60, 30)) as table:
        header = table.row()
        header.cell("Comisión", style=FontFace(emphasis="BOLD"), align="C")
        header.cell("Cantidad", style=FontFace(emphasis="BOLD"), align="C")
        for comision, cantidad in sorted(conteo_comisiones.items()):
            row = table.row()
            row.cell(comision)
            row.cell(str(cantidad), align="C")
    pdf.ln(8)

    # Tabla principal de elegidos
    pdf._titulo_seccion("Ranking general")
    with pdf.table(col_widths=(12, 34, 34, 34, 34, 18)) as table:
        header = table.row()
        for h in ["#", "Nombre", "Apellido", "Celular", "Comisión", "Puntaje"]:
            header.cell(h, style=FontFace(emphasis="BOLD"), align="C")
        for fila in filas_elegidos:
            row = table.row()
            row.cell(fila[0], align="C")
            row.cell(fila[1])
            row.cell(fila[2])
            row.cell(fila[3])
            row.cell(fila[4])
            row.cell(fila[5], align="C")

    # Listas por comisión
    for comision in sorted(por_comision.keys()):
        pdf.add_page()
        pdf.set_fill_color(*COLOR_ACENTO)
        pdf.set_text_color(*COLOR_TEXTO)
        pdf.set_font(pdf._font_family, "B", 15)
        pdf.cell(0, 12, f"  Comisión: {comision}", ln=True, fill=True)
        pdf.set_text_color(*COLOR_TEXTO)
        pdf.ln(4)
        pdf.set_font(pdf._font_family, "", 8)
        if por_comision[comision]:
            with pdf.table(col_widths=(12, 36, 36, 36, 18)) as table:
                header = table.row()
                for h in ["#", "Nombre", "Apellido", "Celular", "Puntaje"]:
                    header.cell(h, style=FontFace(emphasis="BOLD"), align="C")
                for fila in por_comision[comision]:
                    row = table.row()
                    row.cell(fila[0], align="C")
                    row.cell(fila[1])
                    row.cell(fila[2])
                    row.cell(fila[3])
                    row.cell(fila[4], align="C")
        else:
            pdf.set_font(pdf._font_family, "", 10)
            pdf.cell(0, 8, "No hay misioneros de esta comisión entre los elegidos.", ln=True)

    # ==================== PÁGINA 2: DATOS ADICIONALES ====================
    pdf.add_page()
    pdf.set_fill_color(*COLOR_PRIMARIO)
    pdf.set_text_color(*COLOR_BLANCO)
    pdf.set_font(pdf._font_family, "B", 18)
    pdf.cell(0, 16, "  Datos adicionales", ln=True, fill=True)
    pdf.set_text_color(*COLOR_TEXTO)
    pdf.ln(6)

    # Gráfico de torta por comisiones
    if datos_torta:
        img_path = _generar_grafico_torta(
            datos_torta,
            titulo="Distribución por comisión",
        )
        pdf._titulo_seccion("Proporción por comisión")
        pdf.image(img_path, x=25, w=160)
        os.unlink(img_path)
        pdf.ln(8)

    # Gráfico de talles
    if talles:
        img_path = _generar_grafico_barras(
            talles,
            titulo="Talles de remeras",
            xlabel="Talle",
            ylabel="Cantidad",
        )
        pdf._titulo_seccion("Talles de remeras")
        pdf.image(img_path, x=15, w=180)
        os.unlink(img_path)
        pdf.ln(8)

    # Cuadro de honor
    pdf.add_page()
    pdf.set_fill_color(*COLOR_ACENTO)
    pdf.set_text_color(*COLOR_TEXTO)
    pdf.set_font(pdf._font_family, "B", 18)
    pdf.cell(0, 16, "  Cuadro de Honor", ln=True, fill=True)
    pdf.set_text_color(*COLOR_TEXTO)
    pdf.set_font(pdf._font_family, "", 11)
    pdf.cell(0, 8, "  Misioneros con puntaje perfecto (10 puntos)", ln=True)
    pdf.ln(6)

    if filas_honor:
        with pdf.table(width=150, col_widths=(70, 50, 30)) as table:
            header = table.row()
            header.cell("Misionero", style=FontFace(emphasis="BOLD"))
            header.cell("Comisión", style=FontFace(emphasis="BOLD"), align="C")
            header.cell("Puntaje", style=FontFace(emphasis="BOLD"), align="C")
            for fila in filas_honor:
                row = table.row()
                row.cell(fila[0])
                row.cell(fila[1], align="C")
                row.cell(fila[2], align="C")
    else:
        pdf.set_font(pdf._font_family, "", 11)
        pdf.cell(0, 8, "No hay misioneros con 10 puntos entre los elegidos.", ln=True)

    # ==================== PÁGINA 3: CUESTIONES MÉDICAS ====================
    pdf.add_page()
    pdf.set_fill_color(*COLOR_PRIMARIO)
    pdf.set_text_color(*COLOR_BLANCO)
    pdf.set_font(pdf._font_family, "B", 18)
    pdf.cell(0, 16, "  Cuestiones médicas y alimentarias", ln=True, fill=True)
    pdf.set_text_color(*COLOR_TEXTO)
    pdf.set_font(pdf._font_family, "", 10)
    pdf.cell(
        0, 8,
        f"  Tomando en cuenta los {len(elegidos)} elegidos, más tíos, hijos y jefes que se van",
        ln=True,
    )
    pdf.ln(4)

    if filas_salud:
        with pdf.table(col_widths=(50, 70, 70)) as table:
            header = table.row()
            for h in ["Misionero", "Detalle tratamiento", "Detalle alimentación"]:
                header.cell(h, style=FontFace(emphasis="BOLD"), align="C")
            for fila in filas_salud:
                row = table.row()
                for idx, valor in enumerate(fila):
                    row.cell(str(valor))
    else:
        pdf.set_font(pdf._font_family, "", 11)
        pdf.cell(0, 8, "No hay viajeros registrados.", ln=True)

    return bytes(pdf.output())
