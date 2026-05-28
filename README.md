# Prueba tecnica SCM - entrega

Solucion full-stack para la prueba tecnica:

- Backend: FastAPI + SQLAlchemy 2.0 async + SQLite + JWT.
- Frontend: Vue 3 + TypeScript + Vite.
- Tests: pytest para backend, Vitest + Vue Test Utils para frontend.
- Ejercicio 3: email formativo en `docs/email-integracion-wms-api.md`.

## Estado de la entrega

Implementado:

- filtros dinamicos seguros para `POST /items/search`;
- contrato JSON documentado;
- whitelist de columnas desde el modelo ORM;
- whitelist de operadores;
- valores parametrizados mediante SQLAlchemy;
- errores `400` para filtros invalidos;
- limites de filtros, valores `in` y tamano de pagina;
- paginacion y ordenacion;
- indices para patrones de busqueda habituales;
- frontend con login, busqueda, filtros, tabla, paginacion, ordenacion y logout;
- persistencia de tokens en `sessionStorage`;
- renovacion automatica de access token con refresh token;
- `GET /auth/me` para obtener el usuario autenticado sin leer el JWT en cliente;
- tests de backend y frontend;
- email explicativo para la API del PDF.

## Arranque rapido

### Backend con `uv`

```powershell
uv sync
uv run uvicorn app.main:app --reload
```

### Backend sin `uv`

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

El backend queda disponible en:

```text
http://127.0.0.1:8000
```

Swagger local:

```text
http://127.0.0.1:8000/docs
```

### Frontend

En otra terminal:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

El frontend queda disponible en:

```text
http://127.0.0.1:5173
```

En PowerShell uso `npm.cmd` porque algunas instalaciones bloquean `npm.ps1` por politica de ejecucion.

## Configuracion

El frontend usa por defecto:

```text
http://127.0.0.1:8000
```

Si necesitas cambiar la URL del backend, copia:

```text
frontend/.env.example
```

a:

```text
frontend/.env.local
```

y ajusta:

```text
VITE_API_BASE_URL=http://127.0.0.1:8000
```

## Usuarios de prueba

Usuarios del backend local:

| usuario | password |
|---|---|
| `admin` | `admin` |
| `demo` | `demo` |

Al arrancar el backend se crean 3 items de demo si `dev.db` esta vacia.

## Verificacion

Backend:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check .
```

Frontend:

```powershell
cd frontend
npm.cmd run test
npm.cmd run build
npm.cmd audit --audit-level=moderate
```

Resultado esperado:

```text
11 passed
All checks passed!
5 passed
built
found 0 vulnerabilities
```

## Backend: contrato de filtros

`POST /items/search` acepta un cuerpo JSON estructurado:

```json
{
  "filters": [
    { "field": "status", "op": "=", "value": "pending" },
    { "field": "warehouse_id", "op": "in", "value": [1, 2] }
  ],
  "page": 1,
  "page_size": 50,
  "sort_by": "sku",
  "sort_dir": "asc"
}
```

Los filtros se combinan con `AND`.

Campos permitidos, resueltos desde el modelo ORM `Item`:

- `id`
- `sku`
- `status`
- `warehouse_id`
- `created_at`

Operadores permitidos:

- `=`
- `!=`
- `>`
- `<`
- `like`
- `in`
- `is null`

Reglas de valores:

- `in` requiere una lista no vacia.
- `is null` no acepta `value`.
- `like` solo se permite sobre columnas de texto.
- `id` y `warehouse_id` requieren enteros.
- `created_at` acepta fechas ISO-8601.

La implementacion no concatena SQL. Usa expresiones ORM de SQLAlchemy, que generan parametros enlazados.

Respuesta:

```json
{
  "items": [],
  "page": 1,
  "page_size": 50,
  "total_items": 0,
  "total_pages": 0,
  "sort_by": "sku",
  "sort_dir": "asc"
}
```

## Limites elegidos

- Maximo de filtros por peticion: `10`.
- Maximo de valores dentro de un `in`: `50`.
- Pagina inicial por defecto: `1`.
- Tamano de pagina por defecto: `50`.
- Tamano maximo de pagina: `500`.

Si un filtro usa una columna no permitida, un operador desconocido, un tipo de valor incorrecto o supera estos limites, la API responde `400`.

## Indices

El modelo mantiene indices individuales para `sku`, `status` y `warehouse_id`, y anade indices compuestos para las consultas que usa la pantalla:

- `status`, `warehouse_id`, `sku`: filtros combinados habituales.
- `created_at`, `id`: ordenacion estable por fecha.

## Frontend

La carpeta `frontend/` contiene una app Vue 3 con:

- pantalla de login contra `POST /auth/login`;
- pantalla protegida para consultar items;
- filtros por `status`, `warehouse_id` y prefijo de `sku`;
- paginacion con `page` y `page_size`;
- ordenacion por `id`, `sku`, `status`, `warehouse_id` o `created_at`;
- tabla de resultados;
- resumen visual de resultados;
- manejo de credenciales invalidas;
- redireccion al login ante sesion invalida;
- renovacion automatica de access token con `POST /auth/refresh`;
- logout local;
- tests automatizados con Vitest y Vue Test Utils.

Uso `sessionStorage` para `scm_access_token` y `scm_refresh_token` porque mantiene la sesion durante la pestana abierta y evita persistir los tokens mas alla de esa sesion del navegador.

En una aplicacion real valoraria cookies `HttpOnly` con `SameSite`, pero para esta prueba el backend ya devuelve tokens pensados para consumo directo desde el frontend.

Tambien se usa `GET /auth/me` para obtener el usuario autenticado sin inspeccionar el JWT en cliente.

## Ejercicio 3

El email formativo para explicar la API del PDF esta en:

```text
docs/email-integracion-wms-api.md
```

Importante: las credenciales del PDF no son las mismas que las del backend local.

- PDF/API externa: `admin/admin123`, `user/user123`
- Backend local: `admin/admin`, `demo/demo`

## Notas de seguridad y trade-offs

`app/auth.py` mantiene usuarios y secreto JWT hardcodeados porque el enunciado lo entrega asi para la prueba.

En produccion cambiaria:

- secreto JWT en variables de entorno o gestor de secretos;
- contrasenas hasheadas;
- CORS restringido a origenes conocidos;
- cookies `HttpOnly` si el contexto de despliegue lo permite;
- logging y trazabilidad de errores;
- migraciones de base de datos en lugar de `create_all`.

La solucion prioriza claridad, seguridad del filtrado y tests utiles sin sobredimensionar la arquitectura.
