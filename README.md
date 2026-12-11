# Sistema de Gestión de Misioneros

Aplicación web local para unificar y administrar los datos de los misioneros: inscripción, comisiones, asistencias y puntajes.

## ¿Qué hace?

- **Unifica** la información de los 3 Excel (`Inscriptos.xlsx`, `Comisiones.xlsx`, `Misioneros Puntajes.xlsx`) en una sola base PostgreSQL.
- Permite **buscar y filtrar** misioneros por nombre, teléfono, ciudad, comisión, rol y estado de documentación.
- Muestra la **ficha completa** de cada misionero.
- Permite **cargar asistencias** (reuniones generales, comisiones, candy) y ver el puntaje acumulado.
- Genera **informes en Excel**:
  - Listado general
  - Misioneros por comisión
  - Puntajes detallados
  - Documentos faltantes

## Requisitos

- Python 3.10 o superior
- Windows (también funciona en Linux/Mac con `run.sh`)

## Instalación

1. Abrir una terminal en esta carpeta.
2. Crear el entorno virtual e instalar dependencias:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Configuración local

Configurá `DATABASE_URL` con una base PostgreSQL propia y `SECRET_KEY` con un valor aleatorio secreto. Podés usar variables de entorno o un archivo `.env` local. La copia pública no incluye respaldos ni registros de participantes.

## Cargar los datos por primera vez

```bash
.venv\Scripts\activate
python scripts/import_data.py
```

El importador lee las planillas locales y carga la información en la base configurada.

## Ejecutar la aplicación

Desde el entorno virtual:

```bash
python app.py
```

Luego abrir el navegador en: http://localhost:5000

## Uso

- **Inicio**: resumen con totales, comisiones y top de puntajes.
- **Misioneros**: lista completa con búsqueda y filtros. Hacer clic en "Ver" para abrir la ficha.
- **Ficha del misionero**: datos personales, contactos, salud, documentación, comisiones, puntajes e historial de asistencias. Se puede editar desde el botón "Editar".
- **Asistencias**: cargar nuevas asistencias individuales. También se pueden eliminar las últimas cargadas.
- **Informes**: descargar Excel según el tipo de informe.

## Hacer backup

Generá un respaldo de PostgreSQL y guardalo en un lugar privado.

## Notas importantes

- El sistema usa el **número de teléfono** como clave principal para cruzar los datos entre los Excel.
- Si un teléfono aparece distinto en dos archivos, se crearán registros separados. Se pueden corregir manualmente desde la ficha del misionero.
- Si los Excel originales tienen caracteres especiales mal codificados (tildes, eñes), se importarán tal cual. Se pueden editar los nombres desde la ficha del misionero.

## Estructura del proyecto

```
.
├── app.py              # Aplicación Flask
├── database.py         # Esquema y conexión a PostgreSQL
├── scripts/            # Importación y tareas de administración
├── requirements.txt    # Dependencias
├── run.sh              # Ejecutar en Linux/Mac
├── static/
│   └── style.css       # Estilos
└── templates/          # Pantallas HTML
```
