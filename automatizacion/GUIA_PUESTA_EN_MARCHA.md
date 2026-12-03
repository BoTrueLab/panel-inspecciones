# Automatización de inspecciones · Ferronol – Bio Oils
### Guía de puesta en marcha

Los trabajadores envían **foto + texto** a un grupo de WhatsApp. La automatización hace cuatro cosas:
- Guarda las fotos ordenadas en Google Drive.
- Analiza cada reporte con Claude.
- Escribe una fila en Google Sheets.
- Confirma en el grupo. Si el riesgo de seguridad es alto, avisa además a prevención por WhatsApp.

```
Grupo PRODUCCIÓN ─┐                    ┌─ Flujo 1 · Entrada (al instante)
                  ├─ Evolution API ───►│   guarda la foto en Drive/_Entrada y el mensaje en la hoja «Mensajes»
Grupo SEGURIDAD ──┘   (línea nueva)    └─ Flujo 2 · Procesar (cada 2 min)
                                           agrupa → Claude analiza → carpeta en Drive → fila en Producción/Seguridad
                                           → confirmación en el grupo → aviso a prevención si el riesgo es alto
```

## Qué hay en esta carpeta

| Archivo | Para qué |
|---|---|
| `Plantilla_Registro_Inspecciones.xlsx` | La hoja de registro. Se sube a Drive y se convierte en Google Sheets. |
| `n8n/01_entrada_whatsapp.json` | Flujo 1, para importar en n8n. |
| `n8n/02_procesar_reportes.json` | Flujo 2, para importar en n8n. |
| `_fuentes/` | Generadores de la plantilla y de los flujos. Si cambias una columna, se cambia en `esquema.py` y se regenera todo. |

Necesitas unos **60–90 minutos** la primera vez. Sigue los pasos en orden.

---

## Paso 1 · Google (cuenta de Ferronol)

"Google Workspace" es la versión de empresa de Google: la cuenta corporativa de Ferronol, que incluye Gmail, **Google Drive** y **Google Sheets**. Usamos su Drive para las fotos y su Sheets para el registro.

1. En Drive crea esta estructura de carpetas:
   ```
   Inspecciones Ferronol/
   ├── _Entrada        (las fotos llegan aquí y el flujo 2 las mueve; debe quedar vacía)
   ├── Producción      (el flujo crea dentro 2026-11/, 2026-12/…)
   └── Seguridad
   ```
2. Apunta el **ID** de `_Entrada`, `Producción` y `Seguridad`. Es la última parte de la URL al abrir cada carpeta: `drive.google.com/drive/folders/`**`ESTE_TROZO`**.
3. Sube `Plantilla_Registro_Inspecciones.xlsx` a `Inspecciones Ferronol/`.
4. Ábrela y conviértela con **Archivo → Guardar como hoja de cálculo de Google**. Debe quedar como Google Sheets, no como .xlsx. Trabaja siempre con la versión convertida.
5. En la hoja convertida:
   - Borra la **fila 2** (es un ejemplo) de las pestañas *Producción* y *Seguridad*.
   - En la pestaña *Personal* añade una fila por cada persona que va a reportar: **Teléfono** (con prefijo, sin "+" ni espacios: `34600111222`), **Nombre** y **Puesto**. Así el registro muestra nombres reales y no el apodo de WhatsApp.
6. Apunta el **ID de la hoja**: `docs.google.com/spreadsheets/d/`**`ESTE_TROZO`**`/edit`.
7. **Permisos:** comparte la carpeta *Seguridad* y la hoja solo con quien deba verlas, porque pueden contener datos personales.

## Paso 2 · WhatsApp

1. Conecta la **línea nueva** a Evolution API como una instancia, escaneando el QR. Nombre recomendado: `RELLENAR_INSTANCIA`.
2. Crea dos grupos desde cualquier móvil y añade la línea nueva a los dos:
   - **Inspecciones PRODUCCIÓN**
   - **Inspecciones SEGURIDAD**
3. Añade a cada grupo a quienes reportan.

## Paso 3 · Credenciales en n8n (*Credentials → Add credential*)

| Credencial | Tipo en n8n | Datos |
|---|---|---|
| **Evolution API** | Header Auth | Name: `apikey` · Value: la API key de Evolution (global o de la instancia) |
| **Anthropic (Claude)** | Header Auth | Name: `x-api-key` · Value: tu API key de Claude (`sk-ant-…`) |
| **Google Sheets** | Google Sheets OAuth2 API | Se conecta con la cuenta de Ferronol |
| **Google Drive** | Google Drive OAuth2 API | La misma cuenta de Ferronol |

Para las de Google, si aún no tienes cliente OAuth:
1. En Google Cloud Console crea un proyecto y activa **Google Drive API** y **Google Sheets API**.
2. Crea una *pantalla de consentimiento* de tipo **Interno**. Con Workspace no hace falta verificación.
3. Crea unas *credenciales OAuth* de tipo "Aplicación web", con la *Redirect URL* que te muestra n8n al crear la credencial.

## Paso 4 · Importar y configurar los flujos

1. En n8n ve a **Workflows → Import from file**: primero `01_entrada_whatsapp.json` y después `02_procesar_reportes.json`.
2. Rellena el nodo **Config** en **los dos flujos** con los mismos valores:
   - `EVOLUTION_URL`: sin barra final.
   - `EVOLUTION_INSTANCIA`
   - `SHEET_ID`, `CARPETA_ENTRADA_ID`
   - Solo en el flujo 2: `CARPETA_PRODUCCION_ID`, `CARPETA_SEGURIDAD_ID` y `ALERTA_NUMEROS` (los números de prevención o del encargado que reciben los avisos).   - Los `GRUPO_..._JID` se rellenan en el paso 6.
3. Asigna las credenciales a cada nodo. Los que salen con aviso rojo son los que faltan:

| Flujo | Nodo | Credencial |
|---|---|---|
| 1 | Descargar archivo (Evolution) · Pedir que lo escriban | Evolution API |
| 1 | Subir a Drive (_Entrada) | Google Drive |
| 1 | Guardar en Mensajes | Google Sheets |
| 2 | Todos los *Leer…*, *Reclamar mensajes*, *Añadir a…*, *Anotar…*, *Marcar…*, *Cerrar reporte vinculado*, *Añadir comentario* | Google Sheets |
| 2 | Descargar foto (Drive) · Buscar/Crear carpeta… · Mover y renombrar archivo | Google Drive (en el nodo: *Authentication → Predefined → Google Drive OAuth2*) |
| 2 | Claude: analizar reporte | Anthropic (Claude) |
| 2 | Enviar confirmación · Enviar aviso a prevención | Evolution API |

4. En los nodos de Google Sheets, si n8n lo pide, pulsa **"Refresh"** en las columnas para que lea las cabeceras de la hoja.

## Paso 5 · Conectar Evolution con n8n

1. **Activa** el flujo 1 (interruptor *Active*).
2. Abre el nodo *Webhook Evolution* y copia la **Production URL**. Será algo como `https://TU-N8N/webhook/ferronol-inspecciones`.
3. Configura el webhook de la instancia en Evolution, desde el panel (*Webhook*: activado, evento **MESSAGES_UPSERT**, *Webhook Base64* desactivado) o por API:
   ```bash
   curl -X POST "https://RELLENAR-evolution.example.com/webhook/set/RELLENAR_INSTANCIA" \
     -H "apikey: TU_API_KEY_EVOLUTION" -H "Content-Type: application/json" \
     -d '{"webhook":{"enabled":true,"url":"https://TU-N8N/webhook/ferronol-inspecciones",
          "byEvents":false,"base64":false,"events":["MESSAGES_UPSERT"]}}'
   ```

## Paso 6 · Sacar el identificador (JID) de cada grupo

1. Escribe "hola" en cada uno de los dos grupos.
2. En n8n, abre **Executions** del flujo 1. En el nodo *Normalizar mensaje* verás `ruta: descartar` y `grupo_jid: 1203…@g.us`.
3. Copia cada JID en `GRUPO_PRODUCCION_JID` y `GRUPO_SEGURIDAD_JID` del nodo **Config** de **los dos flujos** y guarda.

Alternativa por API: `GET https://RELLENAR-evolution.example.com/group/fetchAllGroups/RELLENAR_INSTANCIA?getParticipants=false` con la cabecera `apikey`.

## Paso 7 · Pruebas (en este orden)

| # | Qué haces | Qué debe pasar |
|---|---|---|
| 1 | En el grupo PRODUCCIÓN: una foto con el texto "Taller, hidrolimpiadora averiada, esto es el antes" | Al momento aparece una fila en *Mensajes* y el archivo en `_Entrada` |
| 2 | Activa el flujo 2 y espera 2–4 minutos | Fila **PRO-0001** en *Producción*, carpeta `Producción/2026-11/… · PRO-0001 · Talleres` con la foto renombrada, `_Entrada` vacía y confirmación en el grupo |
| 3 | **Responde** a esa confirmación con otra foto y el texto "ya limpio" | **PRO-0002** vinculado a PRO-0001, y PRO-0001 pasa a *Cerrado* |
| 4 | **Responde** a una confirmación solo con texto | El texto se añade a *Comentarios* y se marca *Revisar = Sí* |
| 5 | Envía 3 fotos seguidas y un solo texto | Un único reporte con 3 archivos |
| 6 | En el grupo SEGURIDAD: una foto de un riesgo claro ("trabajador en altura sin arnés") | Fila **SEG-0001** con nivel de riesgo y **aviso** a los `ALERTA_NUMEROS` |
| 7 | Una nota de voz | El bot responde pidiendo que lo escriban |
| 8 | "Buenos días" sin foto | No pasa nada (queda como *IGNORADO* en *Mensajes*) |

Si algo falla, abre **Executions** del flujo y busca el nodo en rojo. Los errores típicos son una credencial sin asignar o un ID mal copiado en Config.

## Paso 8 · Mensaje para fijar en cada grupo

> **📋 Cómo reportar una inspección**
> 1. Envía la foto (o varias seguidas) a este grupo.
> 2. Escribe **qué** ves, **dónde** y si es **antes** o **después**. Ej.: *"Taller, hidrolimpiadora averiada, antes de repararla"*.
> 3. El sistema contesta en unos minutos con el número del reporte.
> 4. Para el **después**: mantén pulsado el mensaje de confirmación → **Responder** → envía la foto.
> 5. Para corregir algo: responde a la confirmación con el texto.
> ⚠️ Las notas de voz todavía no se procesan: escríbelo.

---

## Funcionamiento y límites a tener en cuenta

- **Tiempo de respuesta:** el sistema espera 2 minutos sin mensajes nuevos del mismo autor (por si manda más fotos) y procesa cada 2 minutos. La confirmación llega en 2–5 minutos.
- **Coste de la IA:** con Claude Opus 5.5, unos 0,04 $ por reporte, alrededor de 12 $ al mes con 300 inspecciones. Se cambia en Config (`MODELO`).
- **Si Claude falla** (sin saldo, caída): el reporte se guarda igualmente con *Revisar = Sí* y el motivo en *Nota_Revision*.
- **Mensajes atascados:** si una ejecución se corta, sus mensajes quedan *EN_PROCESO* y se reintentan solos a los 15 minutos.
- **Teléfono del autor:** WhatsApp oculta a veces el número en los grupos (lo sustituye por un identificador interno). En ese caso se usa el nombre de perfil de WhatsApp. Por eso conviene que cada uno tenga su nombre real en el perfil.
- **Evolution API** usa una conexión no oficial de WhatsApp. Con este uso (pocos mensajes y solo grupos) el riesgo de bloqueo es bajo. No uses esa línea para envíos masivos.
- **Hoja Mensajes:** crece con cada mensaje. Archívala, por ejemplo, una vez al año (copia la pestaña y deja solo las cabeceras).
- **Estado "Pendiente":** el sistema solo pone *Abierto* o *Cerrado*. *Pendiente* (deficiencia arrastrada de meses anteriores) se marca al preparar el informe mensual, con el criterio del informe.

## Próximas mejoras previstas
1. **Notas de voz:** transcripción con Whisper en el propio servidor (cabe en el VPS de 8 GB). Se añade al flujo 1 sin tocar el resto.
2. **Informe mensual automático:** la pestaña *Producción* ya usa los 10 puntos del informe, así que se puede generar el resumen del mes desde la hoja.
3. **Recordatorio de abiertos:** aviso semanal de los reportes que siguen abiertos.
