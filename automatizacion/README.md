# Automatización de inspecciones · fuentes

Copia versionada de la automatización WhatsApp → n8n → Google Drive/Sheets + Claude.
**No forma parte de la imagen del panel** (`.dockerignore` la excluye y el `Dockerfile` solo copia `server.js`, `public` y `seed`).

| Carpeta / archivo | Qué es |
|---|---|
| `_fuentes/esquema.py` | Columnas, listas y catálogo inicial (fuente única) |
| `_fuentes/gen_n8n.py` | Genera los flujos 01 (entrada WhatsApp) y 02 (procesar reportes) |
| `_fuentes/gen_panel.py`, `gen_plantilla.py` | Pestañas Resumen/Configuración y plantilla `.xlsx` |
| `_fuentes/gen_mejoras_dic.py` | Flujo manual 04: reorganización de la hoja (02/12/2026) |
| `_fuentes/gen_inicio_3min.py` | Flujo manual 05: aviso de la regla de los 3 minutos en Inicio |
| `_fuentes/desplegar.js` | Sube flujos a n8n por API (lee `../.secrets.env`) |
| `guias/` | Guías publicadas (usuario, administrador, interna) |
| `PROMPTS_IA.md` | Prompts editables de la IA |

## Datos de la instalación (no están en el repositorio)

Esta copia **no incluye datos internos**: los identificadores de la hoja y de las carpetas de Drive, los grupos de
WhatsApp, los teléfonos de aviso, las direcciones de los servidores, los IDs de credenciales y de flujos aparecen como
marcadores `RELLENAR_…` (o `34600000000` para teléfonos). La copia completa y en uso está en el equipo del administrador.
Para reconstruir la instalación desde aquí, sustituye los marcadores antes de generar.

Los flujos de n8n (`n8n/*.json`) y la plantilla `.xlsx` tampoco se suben: se regeneran con los scripts.

## Uso

```bash
cd _fuentes
mkdir -p ../n8n && python gen_n8n.py ../n8n
node desplegar.js 02_procesar_reportes.json   # sin argumentos: 01 y 02
```

`desplegar.js` necesita un archivo `.secrets.env` en la carpeta padre con `N8N_URL` y `N8N_API_KEY`.
**Ese archivo no se sube nunca** (está en `.gitignore`).
