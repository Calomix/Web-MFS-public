# Repository Guidelines

## Agent Instructions

Cada respuesta que des al usuario debe comenzar siempre con el nombre "Calomix, " seguido de la respuesta propiamente dicha.

## Project Structure & Module Organization

```
.
├── app.py                  # Aplicación principal Flask (rutas, lógica de negocio)
├── auth.py                 # Autenticación, roles (admin/general/logistica/comision)
├── database.py             # Conexión PostgreSQL + cursor compatible con sintaxis SQLite
├── informes.py             # Generación de informes PDF (fpdf2 + matplotlib)
├── requirements.txt        # Dependencias Python
├── run.sh                  # Script de arranque local (Flask dev server)
├── render.yaml             # Config de despliegue en Render (web service + PostgreSQL)
├── Procfile                # Comando para gunicorn en producción
├── push.bat                # Script Windows: git add/commit/push interactivo
├── migrations/             # Migraciones incrementales de base de datos
├── scripts/                # Utilidades (import_data.py, create_admin.py, sexo.py)
├── static/                 # Assets estáticos (style.css, filter.js)
├── templates/              # Plantillas Jinja2 (base, index, misioneros, informes, etc.)
└── data/                   # Backups SQL (la base de datos .db está en .gitignore)
```

La lógica de negocio está concentrada en `app.py` (~1600 líneas). Los módulos `auth.py`, `database.py` e `informes.py` son módulos de soporte.

## Build, Test, and Development Commands

```bash
# Entorno virtual (una sola vez)
python -m venv .venv
source .venv/Scripts/activate   # Git Bash
pip install -r requirements.txt

# Ejecutar localmente
bash run.sh                     # Flask dev server en http://localhost:5000

# Producción (Render usa gunicorn automáticamente vía render.yaml)
gunicorn app:app

# Crear usuario admin (primera vez)
python -m scripts.create_admin
```

No hay tests automatizados ni suite de testing configurada en este proyecto.

## Coding Style & Naming Conventions

- **Idioma**: Código, comentarios, mensajes de commit y UI en español.
- **Indentación**: 4 espacios (Python estándar).
- **Nombres**: snake_case para funciones y variables Python (ej. `get_usuario_actual`, `filtro_misioneros`); camelCase en JavaScript (`applyFilters`, `initFilters`).
- **SQL**: Se usa placeholder `?` (estilo SQLite) que `database.py` convierte a `%s` (psycopg2) mediante la clase `SQLiteStyleCursor`.
- **Rutas Flask**: Usan `url_for` y decoradores con rutas descriptivas en español.
- **Plantillas**: Jinja2 con herencia desde `base.html`. Las variables se pasan con nombres en español.
- No hay linters ni formateadores configurados (no existe `.flake8`, `.pylintrc`, `pyproject.toml` ni `.prettierrc`).

## Testing Guidelines

El proyecto no cuenta con tests automatizados. Las verificaciones se hacen manualmente:

1. Levantar el servidor local con `bash run.sh`.
2. Navegar las pantallas (login, misioneros, asistencias, informes).
3. Validar que las operaciones CRUD funcionan correctamente.
4. Verificar los PDF generados desde la sección Informes.

Si se agregan tests en el futuro, usar `pytest` y colocarlos en un directorio `tests/` en la raíz.

## Commit & Pull Request Guidelines

El historial de commits muestra dos estilos:

- **Conventional commits** (preferido): `feat:`, `fix:`, `chore:` seguido de descripción en español.
  - Ejemplos: `feat: informe PDF top 60 misioneros con ranking`, `fix: endpoint /migrar ejecuta todas las migraciones`
- **Genérico** (evitar): commits con mensaje `update` sin detalle.

No se usa branching strategy formal; se commitea directamente sobre `main`. El script `push.bat` automatiza `git add -A`, commit interactivo y `git push origin main`.

## Architecture Overview

- **Stack**: Flask (Python) + PostgreSQL + Jinja2 + Bootstrap (CDN).
- **Hosting**: [Render](https://render.com) (PaaS) con `render.yaml` como infraestructura como código.
- **Base de datos**: PostgreSQL gestionado por Render. La app usa `psycopg2` con un cursor personalizado que traduce placeholders `?` → `%s` para mantener compatibilidad con sintaxis SQLite heredada.
- **Autenticación**: Basada en sesiones de Flask (`flask.session`). Cuatro roles: admin, general, logistica, comision.
- **Migraciones**: Scripts incrementales en `migrations/` que se ejecutan desde `app.py` vía el endpoint `/migrar` o desde `migrations.migraciones`.

## Security & Configuration

- Variables de entorno en `.env` (no se commitea): `DATABASE_URL`, `SECRET_KEY`.
- Contraseñas hasheadas con `werkzeug.security.generate_password_hash`.
- El decorador `@login_required` protege todas las rutas sensibles.
- El decorador `@role_required` restringe endpoints por rol.
