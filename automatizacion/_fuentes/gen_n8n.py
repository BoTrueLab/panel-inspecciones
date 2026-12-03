"""Genera los dos flujos de n8n (JSON importable).

  01_entrada_whatsapp.json  -> recibe cada mensaje de los grupos (webhook de Evolution API), guarda el archivo en
                               Drive/_Entrada y apunta el mensaje en la hoja «Mensajes».
  02_procesar_reportes.json -> cada 2 min agrupa los mensajes en reportes, los analiza con Claude, ordena las fotos en
                               Drive, escribe la fila en Producción/Seguridad, confirma en el grupo y avisa si hay riesgo alto.
"""
import json
import os
import sys
import uuid
from esquema import (LISTAS, PRODUCCION, SEGURIDAD, MENSAJES, MATRIZ_RIESGO, NIVELES_CON_ALERTA, cols, catalogo_js)

OUT = sys.argv[1]
J = json.dumps  # para incrustar datos de Python en el código JS de los nodos


def uid():
    return str(uuid.uuid4())


def node(name, type_, version, params, pos, **extra):
    n = {"parameters": params, "id": uid(), "name": name, "type": type_, "typeVersion": version, "position": pos}
    n.update(extra)
    return n


def code(name, js, pos, each=False, **extra):
    p = {"jsCode": js.strip() + "\n"}
    if each:
        p["mode"] = "runOnceForEachItem"
    return node(name, "n8n-nodes-base.code", 2, p, pos, **extra)


def if_eq(name, left, right, pos):
    return node(name, "n8n-nodes-base.if", 2, {
        "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
                       "conditions": [{"id": uid(), "leftValue": left, "rightValue": right,
                                       "operator": {"type": "string", "operation": "equals"}}],
                       "combinator": "and"}, "options": {}}, pos)


def if_true(name, left, pos):
    return node(name, "n8n-nodes-base.if", 2, {
        "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
                       "conditions": [{"id": uid(), "leftValue": left, "rightValue": "",
                                       "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                       "combinator": "and"}, "options": {}}, pos)


def if_gt0(name, left, pos):
    return node(name, "n8n-nodes-base.if", 2, {
        "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
                       "conditions": [{"id": uid(), "leftValue": left, "rightValue": 0,
                                       "operator": {"type": "number", "operation": "gt"}}],
                       "combinator": "and"}, "options": {}}, pos)


AUTH = {
    "evolution": {"authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth"},
    "anthropic": {"authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth"},
    "gdrive": {"authentication": "predefinedCredentialType", "nodeCredentialType": "googleDriveOAuth2Api"},
}


def http(name, method, url, pos, body=None, auth=None, headers=None, query=None, file_out=None, timeout=None,
         continue_on_fail=False):
    p = {"method": method, "url": url}
    if auth:
        p.update(AUTH[auth])
    if query:
        p["sendQuery"] = True
        p["queryParameters"] = {"parameters": [{"name": k, "value": v} for k, v in query]}
    if headers:
        p["sendHeaders"] = True
        p["headerParameters"] = {"parameters": [{"name": k, "value": v} for k, v in headers]}
    if body is not None:
        p["sendBody"] = True
        p["specifyBody"] = "json"
        p["jsonBody"] = body
    opts = {}
    if file_out:
        opts["response"] = {"response": {"responseFormat": "file", "outputPropertyName": file_out}}
    if timeout:
        opts["timeout"] = timeout
    p["options"] = opts
    extra = {"onError": "continueRegularOutput"} if continue_on_fail else {}
    return node(name, "n8n-nodes-base.httpRequest", 4.2, p, pos, **extra)


def schema(columns):
    return [{"id": c, "displayName": c, "required": False, "defaultMatch": False, "display": True,
             "type": "string", "canBeUsedToMatch": True} for c in columns]


SHEET_DOC = {"__rl": True, "value": "={{ $('Config').first().json.SHEET_ID }}", "mode": "id"}


def sheet_ref(name):
    return {"__rl": True, "value": name, "mode": "name"}


def gs_read(name, sheet, pos, once=True):
    extra = {"alwaysOutputData": True}
    if once:
        extra["executeOnce"] = True
    return node(name, "n8n-nodes-base.googleSheets", 4.5, {
        "operation": "read", "documentId": SHEET_DOC, "sheetName": sheet_ref(sheet), "options": {}}, pos, **extra)


def gs_append(name, sheet, columns, pos):
    return node(name, "n8n-nodes-base.googleSheets", 4.5, {
        "operation": "append", "documentId": SHEET_DOC, "sheetName": sheet_ref(sheet),
        "columns": {"mappingMode": "autoMapInputData", "value": {}, "matchingColumns": [], "schema": schema(columns)},
        "options": {"cellFormat": "RAW", "handlingExtraData": "insertInNewColumn"}}, pos)


def gs_upsert(name, sheet, columns, match, pos):
    return node(name, "n8n-nodes-base.googleSheets", 4.5, {
        "operation": "appendOrUpdate", "documentId": SHEET_DOC, "sheetName": sheet_ref(sheet),
        "columns": {"mappingMode": "autoMapInputData", "value": {}, "matchingColumns": [match], "schema": schema(columns)},
        "options": {}}, pos)


def gs_update(name, sheet, values, match, pos):
    """values: {columna: expresión}. sheet puede ser una expresión ('={{ $json.hoja }}')."""
    return node(name, "n8n-nodes-base.googleSheets", 4.5, {
        "operation": "update", "documentId": SHEET_DOC, "sheetName": sheet_ref(sheet),
        "columns": {"mappingMode": "defineBelow", "value": values, "matchingColumns": [match],
                    "schema": schema(list(values))},
        "options": {}}, pos)


class Flow:
    def __init__(self, name):
        self.name, self.nodes, self.conn = name, [], {}

    def add(self, *ns):
        self.nodes.extend(ns)
        return ns[0] if len(ns) == 1 else ns

    def link(self, a, b, out=0):
        a = a["name"] if isinstance(a, dict) else a
        b = b["name"] if isinstance(b, dict) else b
        outs = self.conn.setdefault(a, {"main": []})["main"]
        while len(outs) <= out:
            outs.append([])
        outs[out].append({"node": b, "type": "main", "index": 0})

    def chain(self, *ns):
        for a, b in zip(ns, ns[1:]):
            self.link(a, b)

    def save(self, path):
        names = {n["name"] for n in self.nodes}
        assert len(names) == len(self.nodes), 'nombres de nodo duplicados'
        for a, v in self.conn.items():
            assert a in names, a
            for outs in v["main"]:
                for c in outs:
                    assert c["node"] in names, c["node"]
        data = {"name": self.name, "nodes": self.nodes, "connections": self.conn, "pinData": {},
                "settings": {"executionOrder": "v1", "timezone": "Europe/Madrid", "saveManualExecutions": True},
                "tags": []}
        with open(path, 'w', encoding='utf8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return data


CONFIG_COMUN = """
  // --- Grupos de WhatsApp (JID). Se ven en la primera ejecución del flujo 1 (campo grupo_jid) ---
  GRUPO_PRODUCCION_JID: 'RELLENAR_JID_GRUPO_PRODUCCION@g.us',
  GRUPO_SEGURIDAD_JID: 'RELLENAR_JID_GRUPO_SEGURIDAD@g.us',
  // --- Evolution API ---
  EVOLUTION_URL: 'https://RELLENAR-evolution.example.com',   // sin barra final
  EVOLUTION_INSTANCIA: 'RELLENAR_INSTANCIA',
  // --- Google ---
  SHEET_ID: 'RELLENAR_SHEET_ID',                   // de la URL: docs.google.com/spreadsheets/d/<ID>/edit
  CARPETA_ENTRADA_ID: 'RELLENAR_CARPETA_ENTRADA_ID',   // de la URL: drive.google.com/drive/folders/<ID>
"""

# =====================================================================================================
# FLUJO 1 · ENTRADA
# =====================================================================================================
f1 = Flow('Inspecciones · 1 Entrada WhatsApp')
wh = f1.add(node('Webhook Evolution', 'n8n-nodes-base.webhook', 2,
                 {"httpMethod": "POST", "path": "ferronol-inspecciones", "responseMode": "onReceived", "options": {}},
                 [0, 300], webhookId=uid()))
cfg1 = f1.add(code('Config', """
// ================== CONFIGURACIÓN (rellenar una sola vez; mismo valor en los dos flujos) ==================
return [{ json: {""" + CONFIG_COMUN + """
  AVISO_AUDIO: '🎙️ Todavía no proceso notas de voz. Por favor, escribe la descripción en texto (puedes responder a tu foto).',
} }];
""", [220, 300]))

normalizar = f1.add(code('Normalizar mensaje', """
// Convierte el webhook de Evolution API en una fila limpia. Un webhook puede traer uno o varios mensajes.
const cfg = $('Config').first().json;
const body = $('Webhook Evolution').first().json.body || {};
const evento = String(body.event || '').toLowerCase().replace(/_/g, '.');
if (evento !== 'messages.upsert') return [];
const grupos = {};
grupos[cfg.GRUPO_PRODUCCION_JID] = 'Producción';
grupos[cfg.GRUPO_SEGURIDAD_JID] = 'Seguridad';
const ahora = DateTime.now().setZone('Europe/Madrid').toFormat('yyyy-LL-dd HH:mm:ss');
const datos = Array.isArray(body.data) ? body.data : [body.data];
const out = [];
for (const d of datos) {
  if (!d || !d.key || d.key.fromMe) continue;              // nunca procesar los mensajes del propio bot
  const jid = d.key.remoteJid || '';
  if (!jid.endsWith('@g.us')) continue;                    // solo grupos
  const grupo = grupos[jid];
  if (!grupo) {                                            // grupo no configurado: sirve para descubrir el JID
    out.push({ json: { ruta: 'descartar', motivo: 'Grupo no configurado en Config', grupo_jid: jid,
                       nombre_grupo: d.groupSubject || '' } });
    continue;
  }
  const m = d.message || {};
  const msg = (m.ephemeralMessage && m.ephemeralMessage.message) || (m.viewOnceMessage && m.viewOnceMessage.message)
           || (m.viewOnceMessageV2 && m.viewOnceMessageV2.message) || m;
  let tipo = null, texto = '', mime = '', ctx = null;
  const doc = msg.documentMessage || (msg.documentWithCaptionMessage && msg.documentWithCaptionMessage.message
               && msg.documentWithCaptionMessage.message.documentMessage);
  if (msg.imageMessage) { tipo = 'imagen'; texto = msg.imageMessage.caption || ''; mime = msg.imageMessage.mimetype || 'image/jpeg'; ctx = msg.imageMessage.contextInfo; }
  else if (msg.videoMessage) { tipo = 'video'; texto = msg.videoMessage.caption || ''; mime = msg.videoMessage.mimetype || 'video/mp4'; ctx = msg.videoMessage.contextInfo; }
  else if (doc) { mime = doc.mimetype || ''; tipo = mime.startsWith('image/') ? 'imagen' : 'documento'; texto = doc.caption || ''; ctx = doc.contextInfo; }
  else if (msg.audioMessage) { tipo = 'audio'; mime = msg.audioMessage.mimetype || 'audio/ogg'; ctx = msg.audioMessage.contextInfo; }
  else if (msg.conversation) { tipo = 'texto'; texto = msg.conversation; }
  else if (msg.extendedTextMessage) { tipo = 'texto'; texto = msg.extendedTextMessage.text || ''; ctx = msg.extendedTextMessage.contextInfo; }
  else continue;                                           // stickers, reacciones, encuestas… se ignoran
  const cita = (ctx && ctx.stanzaId) || (d.contextInfo && d.contextInfo.stanzaId) || '';
  const ts = Number(d.messageTimestamp) || Math.floor(Date.now() / 1000);
  const autor = d.key.participantPn || d.key.participantAlt || d.key.participant || d.participant || '';
  const tel = String(autor).split('@')[0].split(':')[0].replace(/\\D/g, '');
  out.push({ json: {
    ruta: ['imagen', 'video', 'documento'].includes(tipo) ? 'archivo' : tipo,
    grupo_jid: jid,
    ID_Mensaje: d.key.id, Grupo: grupo,
    Fecha_Hora: DateTime.fromSeconds(ts, { zone: 'Europe/Madrid' }).toFormat('yyyy-LL-dd HH:mm:ss'),
    Timestamp: ts, Autor_Telefono: tel, Autor_Nombre: d.pushName || '', Tipo: tipo,
    Texto: String(texto).trim(), Cita_ID: cita, Drive_File_ID: '', Mime: mime,
    Estado: 'PENDIENTE', ID_Reporte: '', Actualizado_En: ahora,
  } });
}
return out;
""", [440, 300]))

es_archivo = f1.add(if_eq('¿Es foto o vídeo?', "={{ $json.ruta }}", "archivo", [660, 300]))
descargar = f1.add(http('Descargar archivo (Evolution)', 'POST',
                        "={{ $('Config').first().json.EVOLUTION_URL }}/chat/getBase64FromMediaMessage/{{ $('Config').first().json.EVOLUTION_INSTANCIA }}",
                        [880, 180], auth='evolution', timeout=60000,
                        body="={{ JSON.stringify({ message: { key: { id: $json.ID_Mensaje } }, convertToMp4: false }) }}"))
preparar = f1.add(code('Preparar archivo', """
const m = $('Normalizar mensaje').item.json;
const b64 = $json.base64;
if (!b64) throw new Error('Evolution no devolvió el archivo del mensaje ' + m.ID_Mensaje);
const mime = String($json.mimetype || m.Mime || 'application/octet-stream').split(';')[0].trim();
const EXT = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'video/mp4': 'mp4', 'application/pdf': 'pdf' };
const ext = EXT[mime] || (mime.split('/')[1] || 'bin');
return { json: { ...m, Mime: mime, _ext: ext },
         binary: { archivo: { data: b64, mimeType: mime, fileName: `${m.ID_Mensaje}.${ext}`, fileExtension: ext } } };
""", [1100, 180], each=True))
subir = f1.add(node('Subir a Drive (_Entrada)', 'n8n-nodes-base.googleDrive', 3, {
    "name": "={{ $json.ID_Mensaje }}.{{ $json._ext }}",
    "driveId": {"__rl": True, "value": "My Drive", "mode": "list", "cachedResultName": "My Drive"},
    "folderId": {"__rl": True, "value": "={{ $('Config').first().json.CARPETA_ENTRADA_ID }}", "mode": "id"},
    "inputDataFieldName": "archivo", "options": {}}, [1320, 180]))
anadir_id = f1.add(code('Añadir ID de Drive', """
const { _ext, ...m } = $('Preparar archivo').item.json;
return { json: { ...m, Drive_File_ID: $json.id } };
""", [1540, 180], each=True))
es_texto = f1.add(if_eq('¿Es texto?', "={{ $json.ruta }}", "texto", [880, 420]))
fila_msg = f1.add(code('Fila para Mensajes', """
const C = """ + J(cols(MENSAJES)) + """;
const fila = {};
for (const c of C) fila[c] = $json[c] === undefined || $json[c] === null ? '' : $json[c];
return { json: fila };
""", [1760, 300], each=True))
guardar = f1.add(gs_upsert('Guardar en Mensajes', 'Mensajes', cols(MENSAJES), 'ID_Mensaje', [1980, 300]))
es_audio = f1.add(if_eq('¿Es nota de voz?', "={{ $json.ruta }}", "audio", [1100, 520]))
pedir_texto = f1.add(http('Pedir que lo escriban', 'POST',
                          "={{ $('Config').first().json.EVOLUTION_URL }}/message/sendText/{{ $('Config').first().json.EVOLUTION_INSTANCIA }}",
                          [1320, 500], auth='evolution', continue_on_fail=True,
                          body="={{ JSON.stringify({ number: $json.grupo_jid, text: $('Config').first().json.AVISO_AUDIO }) }}"))

f1.chain(wh, cfg1, normalizar, es_archivo)
f1.link(es_archivo, descargar, 0)
f1.chain(descargar, preparar, subir, anadir_id, fila_msg, guardar)
f1.link(es_archivo, es_texto, 1)
f1.link(es_texto, fila_msg, 0)
f1.link(es_texto, es_audio, 1)
f1.link(es_audio, pedir_texto, 0)
f1.add(node('Nota', 'n8n-nodes-base.stickyNote', 1, {"content": (
    "## Flujo 1 · Entrada\nEvolution API llama a este webhook con cada mensaje.\n\n"
    "1. Rellena el nodo **Config** (igual que en el flujo 2).\n"
    "2. Credenciales: *Evolution API* (Header Auth `apikey`) y *Google Drive* / *Google Sheets* (OAuth2).\n"
    "3. Activa el flujo y copia la **Production URL** del webhook en Evolution (evento MESSAGES_UPSERT).\n\n"
    "Grupos no configurados → ruta *descartar* (en la ejecución verás su `grupo_jid`)."),
    "height": 300, "width": 420, "color": 4}, [-40, -60]))
d1 = f1.save(os.path.join(OUT, '01_entrada_whatsapp.json'))

# =====================================================================================================
# FLUJO 2 · PROCESAR REPORTES
# =====================================================================================================
def esquema_json(props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def enum(vals, desc=None):
    d = {"type": "string", "enum": vals}
    if desc:
        d["description"] = desc
    return d


def s(desc):
    return {"type": "string", "description": desc}


ZONAS = LISTAS['Zona']
CLIENTE_F = s("Cliente o instalación donde se hizo la inspección: nombre exacto de la lista de clientes conocidos si "
                "coincide; si es otro, el nombre que aparezca en el texto; 'No consta' si no se sabe.")
ZONA_F = s("Zona, área o equipo: nombre exacto de una zona conocida de ese cliente si coincide; si no, una descripción "
           "breve (2-5 palabras) de lo que indique el texto; 'No consta' si no se sabe.")
SCH_PRO = esquema_json({
    "cliente": CLIENTE_F,
    "categoria": enum(LISTAS['Categoria_Informe']),   # se sustituye por las categorías del Catálogo al ejecutar
    "zona": ZONA_F,
    "tarea": s("Tarea o trabajo concreto (p. ej. 'Limpieza cota 0', 'Limpieza de placas'). Vacío si no consta."),
    "resumen": s("Una o dos frases en español profesional, sin nombres de personas."),
    "deficiencia": enum(['Sí', 'No']),
    "prioridad": enum(LISTAS['Prioridad']),
    "desviacion_planificacion": enum(['Sí', 'No']),
    "motivo_desviacion": enum(LISTAS['Motivo_Desviacion'] + [''], "Vacío si no hay desviación."),
    "fase": enum(LISTAS['Fase_Fotos']),
    "estado": enum(['Abierto', 'Cerrado']),
    "accion_correctora": s("Acción para resolverlo, breve. Vacío si no hace falta."),
    "responsable": enum(LISTAS['Responsable'] + [''], "Quién debe actuar. Vacío si no se deduce."),
    "confianza": enum(LISTAS['Confianza']),
    "posible_seguridad": {"type": "boolean", "description": "true si el reporte trata sobre todo de un riesgo para las personas."},
    "nota_revision": s("Motivo por el que un humano debería revisarlo. Vacío si no hace falta."),
    "es_reporte": None,
})
ES_REPORTE = {"type": "boolean", "description": (
    "true si el mensaje informa de algo de la inspección (una incidencia, un trabajo hecho o pendiente, el estado de una "
    "zona o equipo). false solo si es conversación sin información de inspección: saludos, agradecimientos, preguntas o "
    "comentarios sueltos. Con fotos, normalmente true.")}
SCH_PRO["properties"]["es_reporte"] = ES_REPORTE
SCH_SEG = esquema_json({
    "cliente": CLIENTE_F,
    "zona": ZONA_F,
    "tipo_hallazgo": enum(LISTAS['Tipo_Hallazgo']),
    "riesgo": enum(LISTAS['Riesgo']),
    "epi_implicado": s("EPI que falta o se usa mal (casco, gafas, guantes, arnés…). Vacío si no aplica."),
    "probabilidad": enum(LISTAS['Probabilidad']),
    "consecuencias": enum(LISTAS['Consecuencias']),
    "trabajo_paralizado": enum(LISTAS['Paralizado']),
    "empresa_implicada": enum(LISTAS['Empresa']),
    "resumen": s("Una o dos frases en español profesional, sin nombres ni datos personales."),
    "medida_inmediata": s("Qué hacer ya (señalizar, acordonar, parar el trabajo…)."),
    "medida_preventiva": s("Qué hacer para que no se repita."),
    "responsable": enum(LISTAS['Responsable'] + [''], "Quién debe actuar. Vacío si no se deduce."),
    "plazo": enum(['Inmediato', '24 horas', '1 semana', '1 mes', '']),
    "fase": enum(LISTAS['Fase_Fotos']),
    "estado": enum(['Abierto', 'Cerrado']),
    "confianza": enum(LISTAS['Confianza']),
    "posible_produccion": {"type": "boolean", "description": "true si en realidad es un tema de limpieza/avance de trabajo sin riesgo relevante."},
    "nota_revision": s("Motivo por el que un humano debería revisarlo. Vacío si no hace falta."),
    "es_reporte": ES_REPORTE,
})

def _prompts():
    """Lee los bloques ```text de PROMPTS_IA.md (la fuente editable de los prompts)."""
    import re
    md = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'PROMPTS_IA.md'), encoding='utf8').read()
    out = {}
    for m in re.finditer(r'^## (.+?)\n```text\n(.*?)\n```', md, re.S | re.M):
        out[m.group(1).strip()] = m.group(2).strip()
    faltan = {'ROL PRODUCCIÓN', 'ROL SEGURIDAD', 'CONTEXTO', 'CATEGORÍAS PRODUCCIÓN', 'REGLAS COMUNES',
              'REGLAS PRODUCCIÓN', 'REGLAS SEGURIDAD'} - set(out)
    assert not faltan, f'PROMPTS_IA.md: faltan secciones {faltan}'
    return out


PR = _prompts()
SYS_PRO = (PR['ROL PRODUCCIÓN'] + ' ' + PR['CONTEXTO'] + '\n\n' + PR['CATEGORÍAS PRODUCCIÓN'] + '\n\n' +
           PR['REGLAS COMUNES'] + '\n' + PR['REGLAS PRODUCCIÓN'] + '\n')
SYS_SEG = (PR['ROL SEGURIDAD'] + ' ' + PR['CONTEXTO'] + '\n\n' + PR['REGLAS COMUNES'] + '\n' + PR['REGLAS SEGURIDAD'] + '\n')

f2 = Flow('Inspecciones · 2 Procesar reportes')
sch = f2.add(node('Cada 2 minutos', 'n8n-nodes-base.scheduleTrigger', 1.2,
                  {"rule": {"interval": [{"field": "minutes", "minutesInterval": 2}]}}, [0, 300]))
cfg2 = f2.add(code('Config base', """
// ================== CONFIGURACIÓN (rellenar una sola vez; mismo valor en los dos flujos) ==================
return [{ json: {""" + CONFIG_COMUN + """
  CARPETA_PRODUCCION_ID: 'RELLENAR_CARPETA_PRODUCCION_ID',
  CARPETA_SEGURIDAD_ID: 'RELLENAR_CARPETA_SEGURIDAD_ID',
  // --- Avisos de seguridad (riesgo Importante o Intolerable): números con prefijo, sin + ni espacios ---
  ALERTA_NUMEROS: ['34600000000'],
  // --- IA ---
  MODELO: 'claude-haiku-5-5',   // económico (~0,001 $/reporte). Más precisión: 'claude-sonnet-5-5' o 'claude-opus-5-5'
  MAX_FOTOS_IA: 3,          // fotos que se envían a Claude por reporte
  // --- Agrupación de mensajes ---
  VENTANA_MIN: 3,           // fotos/textos del mismo autor con menos de 3 min entre sí = mismo reporte
  ESPERA_MIN: 2,            // se espera 2 min sin mensajes nuevos del autor antes de procesar
} }];
""", [200, 300]))
leer_cfg = f2.add(node('Leer Configuración', 'n8n-nodes-base.googleSheets', 4.5, {
    "operation": "read", "documentId": {"__rl": True, "value": "={{ $('Config base').first().json.SHEET_ID }}", "mode": "id"},
    "sheetName": sheet_ref('Configuración'), "options": {}}, [200, 500],
    alwaysOutputData=True, executeOnce=True, onError="continueRegularOutput"))
leer_cat = f2.add(node('Leer Catálogo', 'n8n-nodes-base.googleSheets', 4.5, {
    "operation": "read", "documentId": {"__rl": True, "value": "={{ $('Config base').first().json.SHEET_ID }}", "mode": "id"},
    "sheetName": sheet_ref('Catálogo'), "options": {}}, [300, 650],
    alwaysOutputData=True, executeOnce=True, onError="continueRegularOutput"))


def leer_opcional(nombre, hoja, pos):
    return node(nombre, 'n8n-nodes-base.googleSheets', 4.5, {
        "operation": "read", "documentId": {"__rl": True, "value": "={{ $('Config base').first().json.SHEET_ID }}", "mode": "id"},
        "sheetName": sheet_ref(hoja), "options": {}}, pos,
        alwaysOutputData=True, executeOnce=True, onError="continueRegularOutput")


leer_cli = f2.add(leer_opcional('Leer Clientes', 'Clientes', [300, 800]))
leer_zon = f2.add(leer_opcional('Leer Zonas', 'Zonas', [300, 950]))
leer_ctg = f2.add(leer_opcional('Leer Categorías', 'Categorías', [300, 1100]))
cfg_merge = f2.add(code('Config', """
// Valores de la pestaña «Configuración» de la hoja (si existe) sobre los de «Config base».
const cfg = { ...$('Config base').first().json };
const MODELOS = { haiku: 'claude-haiku-5-5', sonnet: 'claude-sonnet-5-5', opus: 'claude-opus-5-5' };
for (const it of $('Leer Configuración').all()) {
  const r = it.json || {};
  const k = String(r['Parámetro'] || r.Parametro || '').trim().toUpperCase();
  const v = String(r.Valor === undefined || r.Valor === null ? '' : r.Valor).trim();
  if (!k || !v) continue;
  if (k === 'ALERTA_NUMEROS') {
    const nums = v.split(/[,;]+/).map(x => x.replace(/[^0-9]/g, '')).filter(x => x.length >= 9).map(x => x.length === 9 ? '34' + x : x);
    if (nums.length) cfg.ALERTA_NUMEROS = nums;
  } else if (k === 'MODELO') {
    const m = Object.values(MODELOS).includes(v) ? v : MODELOS[v.toLowerCase()];
    if (m) cfg.MODELO = m;
  } else if (['VENTANA_MIN', 'ESPERA_MIN', 'MAX_FOTOS_IA'].includes(k)) {
    const n = Number(v.replace(',', '.'));
    if (n > 0 && n <= 60) cfg[k] = n;
  }
}
// Catálogo de clientes, zonas y categorías (pestaña «Catálogo»). Si no existe o está vacía, el inicial.
const DEF = """ + J(catalogo_js(), ensure_ascii=False) + """;
const norm = x => String(x || '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').trim().toLowerCase();
const cat = { clientes: [], zonas: {}, categorias: [] };
// 1) Pestañas nuevas «Clientes», «Zonas» y «Categorías» (cabeceras localizadas por su inicio, sin tildes)
const campo = (r, ...pref) => { for (const k of Object.keys(r || {})) { const nk = norm(k); if (pref.some(p => nk.startsWith(p))) return String(r[k] === undefined || r[k] === null ? '' : r[k]).trim(); } return ''; };
const filasDe = (n) => { try { return $(n).all().map(i => i.json || {}).filter(r => !r.error); } catch (e) { return []; } };
for (const r of filasDe('Leer Clientes')) { const v = campo(r, 'cliente'); if (v) cat.clientes.push({ nombre: v, desc: campo(r, 'descrip') }); }
for (const r of filasDe('Leer Zonas')) { const v = campo(r, 'zona'), cli = campo(r, 'cliente'); if (v) (cat.zonas[cli || 'Cualquier cliente'] = cat.zonas[cli || 'Cualquier cliente'] || []).push(v); }
for (const r of filasDe('Leer Categorías')) { const v = campo(r, 'categor'); if (v) cat.categorias.push({ cliente: campo(r, 'solo'), nombre: v, desc: campo(r, 'descrip') }); }
const nuevas = cat.clientes.length || Object.keys(cat.zonas).length || cat.categorias.length;
// 2) Si no existen, la pestaña antigua «Catálogo» (Tipo | Cliente | Valor | Descripción)
if (!nuevas) for (const it of $('Leer Catálogo').all()) {
  const r = it.json || {};
  const tipo = norm(r.Tipo), cli = String(r.Cliente || '').trim(), val = String(r.Valor || '').trim();
  const desc = String(r['Descripción'] || r.Descripcion || '').trim();
  if (!val) continue;
  if (tipo.startsWith('cliente')) cat.clientes.push({ nombre: val, desc });
  else if (tipo.startsWith('zona')) (cat.zonas[cli || 'Cualquier cliente'] = cat.zonas[cli || 'Cualquier cliente'] || []).push(val);
  else if (tipo.startsWith('categor')) cat.categorias.push({ cliente: cli, nombre: val, desc });
}
if (!cat.clientes.length && !Object.keys(cat.zonas).length && !cat.categorias.length) Object.assign(cat, DEF);
if (!cat.categorias.length) cat.categorias = DEF.categorias;
cfg.CATALOGO = cat;
return [{ json: cfg }];
""", [400, 500]))
leer_msg = f2.add(gs_read('Leer Mensajes', 'Mensajes', [400, 300], once=False))
leer_pro = f2.add(gs_read('Leer Producción', 'Producción', [600, 300]))
leer_seg = f2.add(gs_read('Leer Seguridad', 'Seguridad', [800, 300]))
leer_per = f2.add(gs_read('Leer Personal', 'Personal', [1000, 300]))

agrupar = f2.add(code('Agrupar en reportes', """
// Agrupa los mensajes pendientes en reportes: mismo grupo + mismo autor + menos de VENTANA_MIN minutos entre mensajes.
// Reglas:
//  · Con foto/vídeo → reporte. Si responde a un reporte, es su DESPUÉS y lo cierra solo si el autor está autorizado.
//  · Solo texto respondiendo a un reporte → comentario; si dice «resuelto/hecho/limpio…» y el autor está autorizado, lo cierra.
//  · Solo texto suelto → reporte «Sin foto» (la IA descarta luego lo que sea conversación); «ok», saludos… se ignoran ya aquí.
//  · Autorizado a cerrar = quien reportó (mismo teléfono) o quien tenga marcada la casilla Puede_Cerrar en «Personal».
//  · Estado REPROCESAR en «Mensajes» = procesar sin enviar nada al grupo (recuperaciones).
const cfg = $('Config').first().json;
const filas = (n) => $(n).all().map(i => i.json).filter(r => r && Object.keys(r).length > 0 && !r.error);
const zona = 'Europe/Madrid';
const ahora = DateTime.now().setZone(zona);
const nowS = Math.floor(Date.now() / 1000);
const fmt = 'yyyy-LL-dd HH:mm:ss';
const atascado = (r) => r.Estado === 'EN_PROCESO' && r.Actualizado_En &&
  ahora.diff(DateTime.fromFormat(String(r.Actualizado_En), fmt, { zone: zona }), 'minutes').minutes > 15;
const msgs = filas('Leer Mensajes').filter(r => r.ID_Mensaje && (r.Estado === 'PENDIENTE' || r.Estado === 'REPROCESAR' || atascado(r)));
if (!msgs.length) return [];
const pro = filas('Leer Producción'), seg = filas('Leer Seguridad');
const norm = x => String(x || '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').trim().toLowerCase();
const campo = (r, ...pref) => { for (const k of Object.keys(r || {})) { const nk = norm(k); if (pref.some(p => nk.startsWith(p))) return String(r[k] === undefined || r[k] === null ? '' : r[k]).trim(); } return ''; };
const SI = /^(true|verdadero|s[ií]|si|x|1)$/i;
// Personal: teléfono → nombre, clientes habituales y si puede cerrar reportes de otros
const personal = {};
for (const p of filas('Leer Personal')) {
  const t = campo(p, 'telefono').replace(/\\D/g, '');
  if (!t) continue;
  personal[t] = { nombre: campo(p, 'nombre'), clientes: campo(p, 'cliente').split(/[,;]+/).map(x => x.trim()).filter(Boolean),
                  cerrar: SI.test(campo(p, 'puede')) };
}
const maxN = (l) => l.reduce((mx, r) => Math.max(mx, parseInt(String(r.ID_Reporte || '').replace(/\\D/g, ''), 10) || 0), 0);
let nPro = maxN(pro), nSeg = maxN(seg);
// Índice mensaje -> reporte, para reconocer respuestas (citas) a una confirmación o a una foto ya registrada
const indice = {};
for (const [hoja, lista] of [['Producción', pro], ['Seguridad', seg]]) for (const r of lista) {
  if (!r.ID_Reporte) continue;
  const ref = { hoja, id: r.ID_Reporte, comentarios: r.Comentarios || '', tel: String(r.Telefono || '').replace(/\\D/g, ''),
                autor: r.Reportado_Por || '', estado: r.Estado || '', fecha_cierre: r.Fecha_Cierre || '', revisar: r.Revisar || '' };
  if (r.ID_Msg_Confirmacion) indice[r.ID_Msg_Confirmacion] = ref;
  for (const mid of String(r.IDs_Mensajes || '').split(',').map(x => x.trim()).filter(Boolean)) indice[mid] = ref;
}
const CHARLA = /^(ok|okey|okay|vale|gracias|muchas gracias|de nada|buen[oa]s?( d[ií]as| tardes| noches)?|hola|perfecto|genial|s[ií]|no|entendido|recibido|correcto|de acuerdo)[\\s.,!¡?¿]*$/i;
const SOLO_EMOJI = /^[\\s\\p{Extended_Pictographic}\\uFE0F\\u200D.,!?¿¡]*$/u;
const CIERRE = /(^|[^\\p{L}])(resuelt[oa]s?|solucionad[oa]s?|arreglad[oa]s?|cerrad[oa]s?|terminad[oa]s?|finalizad[oa]s?|hech[oa]s?|reparad[oa]s?|retirad[oa]s?|limpi[oa]s?|ya est[aá])([^\\p{L}]|$)/iu;
const NEGACION = /(^|[^\\p{L}])(no|sin|todav[ií]a|a[uú]n|falta|pendiente)([^\\p{L}]|$)/iu;
const jidDe = { 'Producción': cfg.GRUPO_PRODUCCION_JID, 'Seguridad': cfg.GRUPO_SEGURIDAD_JID };
const porAutor = {};
for (const m of msgs) {
  m.Timestamp = Number(m.Timestamp) || 0;
  const k = m.Grupo + '|' + (m.Autor_Telefono || m.Autor_Nombre);
  (porAutor[k] = porAutor[k] || []).push(m);
}
const conFoto = [], sinFoto = [], otros = [];
for (const lista of Object.values(porAutor)) {
  lista.sort((a, b) => a.Timestamp - b.Timestamp);
  const rafagas = []; let cur = [];
  for (const m of lista) {
    if (cur.length && m.Timestamp - cur[cur.length - 1].Timestamp > cfg.VENTANA_MIN * 60) { rafagas.push(cur); cur = []; }
    cur.push(m);
  }
  if (cur.length) rafagas.push(cur);
  for (const r of rafagas) {
    if (nowS - r[r.length - 1].Timestamp < cfg.ESPERA_MIN * 60) continue;   // el autor puede seguir enviando
    const grupo = r[0].Grupo;
    const silencioso = r.every(m => m.Estado === 'REPROCESAR');
    const archivos = r.filter(m => m.Drive_File_ID).map(m => ({ id: m.Drive_File_ID, tipo: m.Tipo, mime: m.Mime }));
    const hayEvidencia = archivos.some(a => a.tipo === 'imagen' || a.tipo === 'video');
    const texto = r.map(m => String(m.Texto || '').trim()).filter(Boolean).join('\\n');
    const cita = r.map(m => indice[m.Cita_ID]).find(Boolean) || null;
    const ids = r.map(m => m.ID_Mensaje).join(',');
    const tel = String(r[0].Autor_Telefono || '');
    const per = personal[tel] || { nombre: '', clientes: [], cerrar: false };
    const nombre = per.nombre || r[0].Autor_Nombre || tel;
    const t0 = DateTime.fromSeconds(r[0].Timestamp, { zone: zona });
    const autorizado = cita ? ((!!tel && tel === cita.tel) || per.cerrar) : false;
    const nuevo = (archivosR) => ({ accion: 'reporte', hoja: grupo, grupo_jid: jidDe[grupo], silencioso,
      Fecha: t0.toFormat('yyyy-LL-dd'), Hora: t0.toFormat('HH:mm'), Semana: 'S' + t0.toFormat('WW'), Mes: t0.toFormat('yyyy-LL'),
      Reportado_Por: nombre, Telefono: tel, Texto_Original: texto, Origen_Texto: texto ? 'Escrito' : 'Sin texto',
      clientes_persona: per.clientes, vinculo: cita ? { ...cita, autorizado } : null, archivos: archivosR, IDs_Mensajes: ids });
    if (hayEvidencia) {
      conFoto.push(nuevo(archivos));
    } else if (cita && texto) {
      const quiereCerrar = CIERRE.test(texto) && !NEGACION.test(texto) && cita.estado !== 'Cerrado';
      const cerrar = quiereCerrar && autorizado;
      const linea = `[${t0.toFormat('dd/LL HH:mm')} ${nombre}] ${texto}${cerrar ? ' (CIERRA EL REPORTE)' : ''}`;
      let aviso = '';
      if (cerrar) aviso = `✅ *${cita.id}* cerrado por ${nombre}.`;
      else if (quiereCerrar) aviso = `⛔ *${cita.id}* no se ha cerrado: solo puede cerrarlo ${cita.autor || 'quien lo reportó'} o un responsable autorizado. Tu mensaje queda guardado como comentario.`;
      otros.push({ accion: 'comentario', hoja: cita.hoja, ID_Reporte: cita.id, grupo_jid: jidDe[grupo], silencioso,
        Comentarios: cita.comentarios ? cita.comentarios + '\\n' + linea : linea,
        Estado: cerrar ? 'Cerrado' : cita.estado, Fecha_Cierre: cerrar ? t0.toFormat('yyyy-LL-dd') : cita.fecha_cierre,
        Revisar: cerrar ? (cita.revisar || 'No') : 'Sí', aviso, IDs_Mensajes: ids });
      // el siguiente comentario al mismo reporte en esta ejecución parte de este estado (no lo pisa ni lo reabre)
      cita.comentarios = otros[otros.length - 1].Comentarios;
      if (cerrar) { cita.estado = 'Cerrado'; cita.fecha_cierre = t0.toFormat('yyyy-LL-dd'); } else cita.revisar = 'Sí';
    } else if (!cita && texto && !CHARLA.test(texto) && !SOLO_EMOJI.test(texto) && texto.replace(/[^\\p{L}\\p{N}]/gu, '').length >= 8) {
      sinFoto.push(nuevo(archivos));   // reporte solo de texto (la IA confirmará si es un reporte de verdad)
    } else {
      otros.push({ accion: 'ignorar', IDs_Mensajes: ids });
    }
  }
}
// Numeración: primero los reportes con foto y al final los de solo texto (si la IA descarta uno, no deja hueco)
const out = [];
for (const rep of [...conFoto, ...sinFoto]) {
  rep.ID_Reporte = rep.hoja === 'Seguridad' ? 'SEG-' + String(++nSeg).padStart(4, '0') : 'PRO-' + String(++nPro).padStart(4, '0');
  out.push({ json: rep });
}
for (const o of otros) out.push({ json: o });
return out;
""", [1200, 300]))

reclamar_code = f2.add(code('Mensajes a reclamar', """
// Marca los mensajes como EN_PROCESO antes de empezar, para que otra ejecución no los procese dos veces.
const ahora = DateTime.now().setZone('Europe/Madrid').toFormat('yyyy-LL-dd HH:mm:ss');
const out = [];
for (const it of $input.all())
  for (const id of String(it.json.IDs_Mensajes || '').split(',').filter(Boolean))
    out.push({ json: { ID_Mensaje: id, Estado: 'EN_PROCESO', Actualizado_En: ahora } });
return out;
""", [1400, 300]))
reclamar = f2.add(gs_update('Reclamar mensajes', 'Mensajes',
                            {"ID_Mensaje": "={{ $json.ID_Mensaje }}", "Estado": "={{ $json.Estado }}",
                             "Actualizado_En": "={{ $json.Actualizado_En }}"}, 'ID_Mensaje', [1600, 300]))
recuperar = f2.add(code('Recuperar acciones', "return $('Agrupar en reportes').all();", [1800, 300]))
es_reporte = f2.add(if_eq('¿Es un reporte?', "={{ $json.accion }}", "reporte", [2000, 300]))

# --- comentarios e ignorados (fuera del bucle) ---
es_coment = f2.add(if_eq('¿Es un comentario?', "={{ $json.accion }}", "comentario", [2200, 560]))
add_coment = f2.add(gs_update('Añadir comentario al reporte', "={{ $json.hoja }}",
                              {"ID_Reporte": "={{ $json.ID_Reporte }}", "Comentarios": "={{ $json.Comentarios }}",
                               "Estado": "={{ $json.Estado }}", "Fecha_Cierre": "={{ $json.Fecha_Cierre }}",
                               "Revisar": "={{ $json.Revisar }}"}, 'ID_Reporte', [2420, 480]))
MSG_FINAL_JS = """
const ahora = DateTime.now().setZone('Europe/Madrid').toFormat('yyyy-LL-dd HH:mm:ss');
const out = [];
for (const it of $('%s').all())
  for (const id of String(it.json.IDs_Mensajes || '').split(',').filter(Boolean))
    out.push({ json: { ID_Mensaje: id, Estado: '%s', ID_Reporte: it.json.ID_Reporte || '', Actualizado_En: ahora } });
return out;
"""
MSG_UPD = {"ID_Mensaje": "={{ $json.ID_Mensaje }}", "Estado": "={{ $json.Estado }}",
           "ID_Reporte": "={{ $json.ID_Reporte }}", "Actualizado_En": "={{ $json.Actualizado_En }}"}
coment_msgs = f2.add(code('Mensajes del comentario', MSG_FINAL_JS % ('¿Es un comentario?', 'PROCESADO'), [2640, 480]))
coment_upd = f2.add(gs_update('Marcar comentario procesado', 'Mensajes', MSG_UPD, 'ID_Mensaje', [2860, 480]))
coment_aviso = f2.add(code('Avisos de cierre', """
// Respuesta en el grupo cuando un comentario cierra un reporte o alguien no autorizado intenta cerrarlo
return $('¿Es un comentario?').all().map(i => i.json).filter(c => c.aviso && !c.silencioso)
  .map(c => ({ json: { number: c.grupo_jid, text: c.aviso } }));
""", [3080, 480], executeOnce=True))
coment_env = f2.add(http('Enviar aviso de cierre', 'POST', "={{ $('Config').first().json.EVOLUTION_URL }}/message/sendText/{{ $('Config').first().json.EVOLUTION_INSTANCIA }}",
                         [3300, 480], auth='evolution', continue_on_fail=True,
                         body="={{ JSON.stringify({ number: $json.number, text: $json.text }) }}"))
ign_msgs = f2.add(code('Mensajes ignorados', """
const ahora = DateTime.now().setZone('Europe/Madrid').toFormat('yyyy-LL-dd HH:mm:ss');
const out = [];
for (const it of $input.all())
  for (const id of String(it.json.IDs_Mensajes || '').split(',').filter(Boolean))
    out.push({ json: { ID_Mensaje: id, Estado: 'IGNORADO', ID_Reporte: '', Actualizado_En: ahora } });
return out;
""", [2420, 680]))
ign_upd = f2.add(gs_update('Marcar ignorados', 'Mensajes', MSG_UPD, 'ID_Mensaje', [2640, 680]))

# --- bucle: un reporte cada vez (evita carreras al crear carpetas y numerar) ---
bucle = f2.add(node('Bucle reportes', 'n8n-nodes-base.splitInBatches', 3, {"batchSize": 1, "options": {}}, [2200, 100]))
fotos_ia = f2.add(code('Fotos para la IA', """
const r = $('Bucle reportes').first().json;
const cfg = $('Config').first().json;
const fotos = r.archivos.filter(a => a.tipo === 'imagen').slice(0, cfg.MAX_FOTOS_IA);
return fotos.length ? fotos.map(f => ({ json: { fileId: f.id } })) : [{ json: { sin_fotos: true } }];
""", [2420, 100]))
sin_fotos = f2.add(if_true('¿Sin fotos?', "={{ $json.sin_fotos === true }}", [2640, 100]))
desc_foto = f2.add(http('Descargar foto (Drive)', 'GET',
                        "=https://www.googleapis.com/drive/v3/files/{{ $json.fileId }}",
                        [2860, 180], auth='gdrive', file_out='foto',
                        query=[("alt", "media"), ("supportsAllDrives", "true")]))
prep_ia = f2.add(code('Preparar petición a Claude', """
const r = $('Bucle reportes').first().json;
const cfg = $('Config').first().json;
const SYS_PRO = """ + J(SYS_PRO, ensure_ascii=False) + """;
const SYS_SEG = """ + J(SYS_SEG, ensure_ascii=False) + """;
const SCH_PRO = """ + J(SCH_PRO, ensure_ascii=False) + """;
const SCH_SEG = """ + J(SCH_SEG, ensure_ascii=False) + """;
const items = $input.all();
const imagenes = [];
for (let i = 0; i < items.length; i++) {
  const b = items[i].binary && items[i].binary.foto;
  if (!b) continue;
  const buf = await this.helpers.getBinaryDataBuffer(i, 'foto');
  let mt = String(b.mimeType || 'image/jpeg').split(';')[0];
  if (!['image/jpeg', 'image/png', 'image/webp', 'image/gif'].includes(mt)) mt = 'image/jpeg';
  imagenes.push({ type: 'image', source: { type: 'base64', media_type: mt, data: buf.toString('base64') } });
}
const esSeg = r.hoja === 'Seguridad';
// --- catálogo → texto del prompt y lista de categorías del esquema ---
const CAT = cfg.CATALOGO || { clientes: [], zonas: {}, categorias: [] };
const lin = [];
if (CAT.clientes.length) {
  lin.push('Clientes / instalaciones conocidos (campo cliente):');
  for (const c of CAT.clientes) lin.push(`- ${c.nombre}${c.desc ? ': ' + c.desc : ''}`);
}
const zk = Object.keys(CAT.zonas || {});
if (zk.length) {
  lin.push('', 'Zonas conocidas por cliente (campo zona; si la del reporte no está, descríbela brevemente):');
  for (const k of zk) lin.push(`- ${k}: ${CAT.zonas[k].join(', ')}`);
}
const generales = CAT.categorias.filter(c => !c.cliente), propias = CAT.categorias.filter(c => c.cliente);
const cl = [];
if (generales.length) { cl.push('Categorías generales (para cualquier cliente sin categorías propias):'); for (const c of generales) cl.push(`- ${c.nombre}${c.desc ? ': ' + c.desc : ''}`); }
for (const k of [...new Set(propias.map(c => c.cliente))]) {
  cl.push('', `Categorías propias de ${k} (úsalas solo para ese cliente):`);
  for (const c of propias.filter(x => x.cliente === k)) cl.push(`- ${c.nombre}${c.desc ? ': ' + c.desc : ''}`);
}
const nombresCat = [...new Set(CAT.categorias.map(c => c.nombre))];
const sys = (esSeg ? SYS_SEG : SYS_PRO).replace('{CATALOGO}', lin.join('\\n')).replace('{CATEGORIAS}', cl.join('\\n'));
const schema = JSON.parse(JSON.stringify(esSeg ? SCH_SEG : SCH_PRO));
if (!esSeg && nombresCat.length) schema.properties.categoria.enum = nombresCat;
const otros = r.archivos.length - imagenes.length;
const texto = [
  `Grupo de WhatsApp: ${r.hoja}.`,
  `Fecha y hora: ${r.Fecha} ${r.Hora}.`,
  `Texto enviado por el trabajador:`,
  r.Texto_Original ? `«${r.Texto_Original}»` : '(no envió texto)',
  `Fotos adjuntas: ${imagenes.length}${otros > 0 ? ` (además hay ${otros} archivo(s) que no se adjuntan, p. ej. vídeos)` : ''}.`,
  r.vinculo ? `Este reporte responde al reporte ${r.vinculo.id}: probablemente es su foto del DESPUÉS.` : '',
  !r.archivos.length ? 'Este mensaje NO trae fotos: es solo texto. Indica en es_reporte si informa de algo de la inspección o si es conversación.' : '',
  (r.clientes_persona || []).length === 1 ? `Cliente: ${r.clientes_persona[0]} (esta persona trabaja siempre allí; usa ese cliente).` : '',
  (r.clientes_persona || []).length > 1 ? `Esta persona trabaja en: ${r.clientes_persona.join(', ')}. Elige uno de ellos según el texto y las fotos; si no se puede saber, 'No consta'.` : '',
].filter(Boolean).join('\\n');
const body = {
  model: cfg.MODELO,
  max_tokens: 4000,
  output_config: { effort: 'low', format: { type: 'json_schema', schema } },
  system: sys,
  messages: [{ role: 'user', content: [...imagenes, { type: 'text', text: texto }] }],
};
if (!/haiku/.test(cfg.MODELO)) body.fallbacks = 'default';   // si el modelo rechaza, la API reintenta con otro modelo
return [{ json: { claude_body: body, foto_alerta: imagenes[0] ? imagenes[0].source.data : '',
                  foto_alerta_mime: imagenes[0] ? imagenes[0].source.media_type : '' } }];
""", [3080, 100]))
claude = f2.add(http('Claude: analizar reporte', 'POST', "https://api.anthropic.com/v1/messages", [3300, 100],
                     auth='anthropic', timeout=180000, continue_on_fail=True,
                     headers=[("anthropic-version", "2026-10-21"),
                              ("anthropic-beta", "server-side-fallback-2026-07-01")],
                     body="={{ JSON.stringify($json.claude_body) }}"))
interpretar = f2.add(code('Interpretar respuesta', """
const r = $('Bucle reportes').first().json;
const cfg = $('Config').first().json;
const MATRIZ = """ + J(MATRIZ_RIESGO, ensure_ascii=False) + """;
const ALERTA = """ + J(NIVELES_CON_ALERTA, ensure_ascii=False) + """;
const C_PRO = """ + J(cols(PRODUCCION)) + """;
const C_SEG = """ + J(cols(SEGURIDAD)) + """;
const res = $input.first().json || {};
let ia = null, fallo = '';
try {
  if (res.stop_reason === 'refusal') throw new Error('la IA no analizó el reporte (rechazo)');
  const t = (res.content || []).find(b => b.type === 'text');
  if (!t) throw new Error(res.error ? (res.error.message || JSON.stringify(res.error)) : 'respuesta vacía');
  ia = JSON.parse(t.text);
} catch (e) { fallo = 'Clasificación automática fallida: ' + e.message; }
const esSeg = r.hoja === 'Seguridad';
const g = (k, d = '') => (ia && ia[k] !== undefined && ia[k] !== null) ? ia[k] : d;
const vinc = r.vinculo;
const sinArchivos = !r.archivos.length;
let fase = g('fase', 'Única');
if (fase === 'Sin foto' && !sinArchivos) fase = 'Única';
if (vinc && (fase === 'Única' || fase === 'Antes')) fase = 'Después';     // responde a un reporte: es su después
if (sinArchivos) fase = 'Sin foto';
// Cliente: el fijo de la persona si solo tiene uno; si tiene varios, el que diga la IA
const clis = r.clientes_persona || [];
let cliente = g('cliente', 'No consta');
if (clis.length === 1) cliente = clis[0];
else if (clis.length > 1 && cliente !== 'No consta') {
  const nc = x => String(x).normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const m = clis.find(c => nc(c) === nc(cliente) || nc(cliente).includes(nc(c)) || nc(c).includes(nc(cliente)));
  if (m) cliente = m;
}
// ¿Se cierra el reporte al que responde? Solo si el autor es quien lo reportó o está autorizado
const cerrarVinc = !!(vinc && (fase === 'Después' || fase === 'Antes y después') && vinc.autorizado && vinc.estado !== 'Cerrado');
const cierreDenegado = !!(vinc && !vinc.autorizado && vinc.estado !== 'Cerrado');
// Solo texto que la IA considera conversación → no se registra (si la IA falló, se registra para no perderlo)
const registrar = !(sinArchivos && ia && ia.es_reporte === false);
const notas = [];
if (fallo) notas.push(fallo);
if (cierreDenegado) notas.push(`Intento de cierre de ${vinc.id} por alguien no autorizado: ${vinc.id} sigue abierto`);
if (!r.Texto_Original) notas.push('Enviado sin texto: completar descripción');
if (g('nota_revision')) notas.push(g('nota_revision'));
if (esSeg && g('posible_produccion', false)) notas.push('Parece un reporte de PRODUCCIÓN');
if (!esSeg && g('posible_seguridad', false)) notas.push('Posible reporte de SEGURIDAD');
const confianza = g('confianza', 'Baja');
const revisar = (notas.length > 0 || confianza === 'Baja') ? 'Sí' : 'No';
const comun = {
  ID_Reporte: r.ID_Reporte, Fecha: r.Fecha, Hora: r.Hora, Semana: r.Semana, Mes: r.Mes,
  Reportado_Por: r.Reportado_Por, Telefono: r.Telefono, Cliente: cliente, Zona: g('zona', 'No consta'),
  Texto_Original: r.Texto_Original, Origen_Texto: r.Origen_Texto, Resumen: g('resumen', r.Texto_Original),
  Fase_Fotos: fase, ID_Vinculado: vinc ? vinc.id : '', Num_Fotos: r.archivos.length,
  Estado: g('estado', 'Abierto'), Responsable: g('responsable'), Fecha_Cierre: g('estado') === 'Cerrado' ? r.Fecha : '',
  Confianza_IA: confianza, Revisar: revisar, Nota_Revision: notas.join(' · '), Comentarios: '',
  IDs_Mensajes: r.IDs_Mensajes, ID_Msg_Confirmacion: '',
};
let datos, nivel = '';
if (esSeg) {
  const prob = g('probabilidad', 'Media'), cons = g('consecuencias', 'Dañino');
  nivel = ia ? ((MATRIZ[prob] || {})[cons] || '') : '';
  datos = { ...comun, Tipo_Hallazgo: g('tipo_hallazgo'), Riesgo: g('riesgo'), EPI_Implicado: g('epi_implicado'),
    Probabilidad: ia ? prob : '', Consecuencias: ia ? cons : '', Nivel_Riesgo: nivel,
    Trabajo_Paralizado: g('trabajo_paralizado', 'No consta'), Empresa_Implicada: g('empresa_implicada', 'No consta'),
    Medida_Inmediata: g('medida_inmediata'), Medida_Preventiva: g('medida_preventiva'), Plazo: g('plazo'),
    Alerta_Enviada: ALERTA.includes(nivel) ? 'Sí' : 'No' };
} else {
  datos = { ...comun, Categoria_Informe: g('categoria', 'Sin clasificar'), Tarea: g('tarea'),
    Deficiencia: g('deficiencia'), Prioridad: g('prioridad'), Desviacion_Planificacion: g('desviacion_planificacion'),
    Motivo_Desviacion: g('motivo_desviacion'), Accion_Correctora: g('accion_correctora') };
}
const fila = {};
for (const c of (esSeg ? C_SEG : C_PRO)) fila[c] = datos[c] === undefined || datos[c] === null ? '' : datos[c];
const limpio = (x) => String(x).replace(/[\\\\/:*?"<>|#]/g, '-').trim();
const slug = (x) => String(x).normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '');
return [{ json: { fila, meta: {
  hoja: r.hoja, mes: r.Mes, carpeta_padre: esSeg ? cfg.CARPETA_SEGURIDAD_ID : cfg.CARPETA_PRODUCCION_ID,
  carpeta_nombre: limpio([r.Fecha, r.ID_Reporte, fila.Cliente, fila.Zona].filter(x => x && x !== 'No consta').join(' · ')),
  zona_slug: [slug(fila.Cliente === 'No consta' ? '' : fila.Cliente), slug(fila.Zona === 'No consta' ? '' : fila.Zona)].filter(Boolean).join('_').slice(0, 60) || 'sin-zona',
  nivel, alerta: esSeg && ALERTA.includes(nivel) && registrar,
  cerrar_vinculo: cerrarVinc, cierre_denegado: cierreDenegado, vinculo: vinc || null,
  registrar, sin_archivos: sinArchivos, silencioso: !!r.silencioso,
} } }];
""", [3520, 100]))
DRIVE_FILES = "https://www.googleapis.com/drive/v3/files"
buscar_mes = f2.add(http('Buscar carpeta del mes', 'GET', DRIVE_FILES, [3740, 100], auth='gdrive', query=[
    ("q", "=name='{{ $json.meta.mes }}' and '{{ $json.meta.carpeta_padre }}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"),
    ("fields", "files(id,name)"), ("supportsAllDrives", "true"), ("includeItemsFromAllDrives", "true")]))
existe_mes = f2.add(if_gt0('¿Existe la carpeta del mes?', "={{ ($json.files || []).length }}", [3960, 100]))
crear_mes = f2.add(http('Crear carpeta del mes', 'POST', DRIVE_FILES, [4180, 200], auth='gdrive',
                        query=[("supportsAllDrives", "true"), ("fields", "id,name")],
                        body="={{ JSON.stringify({ name: $('Interpretar respuesta').first().json.meta.mes, mimeType: 'application/vnd.google-apps.folder', parents: [$('Interpretar respuesta').first().json.meta.carpeta_padre] }) }}"))
crear_rep = f2.add(http('Crear carpeta del reporte', 'POST', DRIVE_FILES, [4400, 100], auth='gdrive',
                        query=[("supportsAllDrives", "true"), ("fields", "id,name,webViewLink")],
                        body="={{ JSON.stringify({ name: $('Interpretar respuesta').first().json.meta.carpeta_nombre, mimeType: 'application/vnd.google-apps.folder', parents: [ $json.files ? $json.files[0].id : $json.id ] }) }}"))
a_mover = f2.add(code('Archivos a mover', """
const it = $('Interpretar respuesta').first().json;
const r = $('Bucle reportes').first().json;
const cfg = $('Config').first().json;
const carpeta = $input.first().json;
const EXT = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'video/mp4': 'mp4', 'application/pdf': 'pdf' };
const ext = (m) => EXT[String(m || '').split(';')[0]] || (String(m || '').split('/')[1] || 'bin').split(';')[0];
const imgs = r.archivos.filter(a => a.tipo === 'imagen').length;
const faseDe = { 'Antes': 'antes', 'Después': 'despues', 'Única': 'foto' };
let n = 0;
return r.archivos.map((a, i) => {
  let etiqueta = a.tipo;
  if (a.tipo === 'imagen') {
    n++;
    etiqueta = it.fila.Fase_Fotos === 'Antes y después' ? (n <= Math.ceil(imgs / 2) ? 'antes' : 'despues') : (faseDe[it.fila.Fase_Fotos] || 'foto');
  }
  return { json: { fileId: a.id, carpetaId: carpeta.id, entradaId: cfg.CARPETA_ENTRADA_ID,
    nombre: `${r.Fecha}_${String(r.Hora).replace(':', 'h')}_${r.hoja === 'Seguridad' ? 'SEGURIDAD' : 'PRODUCCION'}_${r.ID_Reporte}_${it.meta.zona_slug}_${etiqueta}_${String(i + 1).padStart(2, '0')}.${ext(a.mime)}` } };
});
""", [4620, 100]))
mover = f2.add(http('Mover y renombrar archivo', 'PATCH', "=https://www.googleapis.com/drive/v3/files/{{ $json.fileId }}",
                    [4840, 100], auth='gdrive', continue_on_fail=True,
                    query=[("addParents", "={{ $json.carpetaId }}"), ("removeParents", "={{ $json.entradaId }}"),
                           ("supportsAllDrives", "true"), ("fields", "id,name,webViewLink")],
                    body="={{ JSON.stringify({ name: $json.nombre }) }}"))
componer = f2.add(code('Componer fila', """
const it = $('Interpretar respuesta').first().json;
// Reporte sin archivos: no hay carpeta en Drive
const carpeta = it.meta.sin_archivos ? null : $('Crear carpeta del reporte').first().json;
const enlaces = it.meta.sin_archivos ? [] : $input.all().map(i => i.json.webViewLink).filter(Boolean);
const fila = { ...it.fila,
  Carpeta_Drive: carpeta ? (carpeta.webViewLink || `https://drive.google.com/drive/folders/${carpeta.id}`) : '',
  Enlaces_Fotos: enlaces.join(' | '),
  Registrado_En: DateTime.now().setZone('Europe/Madrid').toFormat('yyyy-LL-dd HH:mm') };
return [{ json: fila }];
""", [5060, 100]))
es_seg = f2.add(if_eq('¿Es de Seguridad?', "={{ $('Interpretar respuesta').first().json.meta.hoja }}", "Seguridad", [5280, 100]))
app_seg = f2.add(gs_append('Añadir a Seguridad', 'Seguridad', cols(SEGURIDAD), [5500, 0]))
app_pro = f2.add(gs_append('Añadir a Producción', 'Producción', cols(PRODUCCION), [5500, 200]))
confirm_txt = f2.add(code('Mensaje de confirmación', """
const it = $('Interpretar respuesta').first().json;
const f = $('Componer fila').first().json;
const r = $('Bucle reportes').first().json;
const L = [`✅ *${f.ID_Reporte}* registrado`];
const donde = [f.Cliente, f.Zona].filter(x => x && x !== 'No consta').join(' · ') || 'Lugar sin indicar';
if (it.meta.hoja === 'Seguridad') {
  L.push(`📍 ${donde} · ${f.Tipo_Hallazgo}${f.Riesgo ? ' · ' + f.Riesgo : ''}`);
  if (f.Nivel_Riesgo) L.push(`🚦 Riesgo: *${f.Nivel_Riesgo}* (${f.Probabilidad} × ${f.Consecuencias})${it.meta.alerta ? ' → aviso enviado a prevención' : ''}`);
  if (f.Medida_Inmediata) L.push(`🛠️ Medida inmediata: ${f.Medida_Inmediata}`);
} else {
  L.push(`📍 ${donde} · ${f.Categoria_Informe}`);
}
if (f.Resumen) L.push(`📝 ${f.Resumen}`);
L.push(it.meta.sin_archivos ? `📝 Sin foto · Estado: ${f.Estado}` : `📷 ${f.Num_Fotos} archivo(s) · ${f.Fase_Fotos} · Estado: ${f.Estado}`);
if (f.ID_Vinculado) L.push(`🔗 Vinculado a ${f.ID_Vinculado}${it.meta.cerrar_vinculo ? ' (se marca como cerrado)' : ''}`);
if (it.meta.cierre_denegado) L.push(`⛔ ${f.ID_Vinculado} sigue abierto: solo puede cerrarlo ${it.meta.vinculo.autor || 'quien lo reportó'} o un responsable autorizado.`);
if (f.Revisar === 'Sí') L.push(`⚠️ Revisar: ${f.Nota_Revision || 'clasificación con poca confianza'}`);
if (f.Estado !== 'Cerrado') L.push(`↩️ Cuando esté resuelto, responde a este mensaje con la foto del DESPUÉS o con «resuelto».`);
return [{ json: { number: r.grupo_jid, text: L.join('\\n') } }];
""", [5720, 100]))
EVO_SEND = "={{ $('Config').first().json.EVOLUTION_URL }}/message/%s/{{ $('Config').first().json.EVOLUTION_INSTANCIA }}"
enviar = f2.add(http('Enviar confirmación', 'POST', EVO_SEND % 'sendText', [5940, 100], auth='evolution',
                     continue_on_fail=True, body="={{ JSON.stringify({ number: $json.number, text: $json.text }) }}"))
anotar = f2.add(gs_update('Anotar ID de confirmación', "={{ $('Interpretar respuesta').first().json.meta.hoja }}",
                          {"ID_Reporte": "={{ $('Componer fila').first().json.ID_Reporte }}",
                           "ID_Msg_Confirmacion": "={{ ($json.key && $json.key.id) || '' }}"}, 'ID_Reporte', [6160, 100]))
proc_msgs = f2.add(code('Mensajes procesados', """
const r = $('Bucle reportes').first().json;
const ahora = DateTime.now().setZone('Europe/Madrid').toFormat('yyyy-LL-dd HH:mm:ss');
return String(r.IDs_Mensajes).split(',').filter(Boolean).map(id =>
  ({ json: { ID_Mensaje: id, Estado: 'PROCESADO', ID_Reporte: r.ID_Reporte, Actualizado_En: ahora } }));
""", [6380, 100]))
proc_upd = f2.add(gs_update('Marcar mensajes procesados', 'Mensajes', MSG_UPD, 'ID_Mensaje', [6600, 100]))
pendiente = f2.add(code('Qué falta', """
const it = $('Interpretar respuesta').first().json;
const r = $('Bucle reportes').first().json;
return [{ json: { cerrar: it.meta.cerrar_vinculo, alerta: it.meta.alerta,
  vinculo_hoja: it.meta.vinculo ? it.meta.vinculo.hoja : '', vinculo_id: it.meta.vinculo ? it.meta.vinculo.id : '',
  fecha: r.Fecha, id: r.ID_Reporte } }];
""", [6820, 100]))
hay_cierre = f2.add(if_true('¿Cerrar el reporte vinculado?', "={{ $json.cerrar }}", [7040, 100]))
cerrar = f2.add(gs_update('Cerrar reporte vinculado', "={{ $json.vinculo_hoja }}",
                          {"ID_Reporte": "={{ $json.vinculo_id }}", "Estado": "Cerrado",
                           "Fecha_Cierre": "={{ $json.fecha }}"}, 'ID_Reporte', [7260, 0]))
hay_alerta = f2.add(if_true('¿Aviso de seguridad?', "={{ $('Qué falta').first().json.alerta }}", [7480, 100]))
dest = f2.add(code('Preparar aviso', """
const cfg = $('Config').first().json;
const f = $('Componer fila').first().json;
const ia = $('Preparar petición a Claude').first().json;
const txt = [`🚨 *AVISO DE SEGURIDAD · ${f.ID_Reporte}*`, `Riesgo *${f.Nivel_Riesgo}* (${f.Probabilidad} × ${f.Consecuencias})`,
  `📍 ${[f.Cliente, f.Zona].filter(x => x && x !== 'No consta').join(' · ')} · ${f.Tipo_Hallazgo} · ${f.Riesgo}`, `📝 ${f.Resumen}`,
  f.Medida_Inmediata ? `🛠️ Medida inmediata: ${f.Medida_Inmediata}` : '', `👤 Reporta: ${f.Reportado_Por} · ${f.Fecha} ${f.Hora}`,
  `📁 ${f.Carpeta_Drive}`].filter(Boolean).join('\\n');
return (cfg.ALERTA_NUMEROS || []).map(n => {
  const numero = String(n).replace(/\\D/g, '');
  if (ia.foto_alerta) return { json: { endpoint: 'sendMedia', body: { number: numero, mediatype: 'image',
    mimetype: ia.foto_alerta_mime || 'image/jpeg', caption: txt, media: ia.foto_alerta, fileName: `${f.ID_Reporte}.jpg` } } };
  return { json: { endpoint: 'sendText', body: { number: numero, text: txt } } };
});
""", [7700, 0]))
aviso = f2.add(http('Enviar aviso a prevención', 'POST',
                    "={{ $('Config').first().json.EVOLUTION_URL }}/message/{{ $json.endpoint }}/{{ $('Config').first().json.EVOLUTION_INSTANCIA }}",
                    [7920, 0], auth='evolution', continue_on_fail=True, body="={{ JSON.stringify($json.body) }}"))
fin = f2.add(code('Siguiente reporte', "return [{ json: { ok: true } }];", [8140, 100]))
# --- nuevas bifurcaciones ---
registrar_if = f2.add(if_true('¿Registrar?', "={{ $json.meta.registrar }}", [3630, 300]))
desc_msgs = f2.add(code('Mensajes descartados', """
// Solo texto que la IA considera conversación: los mensajes quedan como IGNORADO
const r = $('Bucle reportes').first().json;
const ahora = DateTime.now().setZone('Europe/Madrid').toFormat('yyyy-LL-dd HH:mm:ss');
return String(r.IDs_Mensajes).split(',').filter(Boolean).map(id =>
  ({ json: { ID_Mensaje: id, Estado: 'IGNORADO', ID_Reporte: '', Actualizado_En: ahora } }));
""", [3850, 400]))
desc_upd = f2.add(gs_update('Marcar descartados', 'Mensajes', MSG_UPD, 'ID_Mensaje', [4070, 400]))
desc_fin = f2.add(code('Descartado', "return [{ json: { ok: true } }];", [4290, 400], executeOnce=True))
archivos_if = f2.add(if_true('¿Tiene archivos?', "={{ !$('Interpretar respuesta').first().json.meta.sin_archivos }}", [3700, 100]))
confirmar_if = f2.add(if_true('¿Confirmar en el grupo?', "={{ !$('Interpretar respuesta').first().json.meta.silencioso }}", [5830, 100]))

f2.chain(sch, cfg2, leer_cfg, leer_cat, leer_cli, leer_zon, leer_ctg, cfg_merge, leer_msg, leer_pro, leer_seg, leer_per, agrupar, reclamar_code, reclamar, recuperar, es_reporte)
f2.link(es_reporte, bucle, 0)
f2.link(es_reporte, es_coment, 1)
f2.link(es_coment, add_coment, 0)
f2.chain(add_coment, coment_msgs, coment_upd, coment_aviso, coment_env)
f2.link(es_coment, ign_msgs, 1)
f2.link(ign_msgs, ign_upd)
f2.link(bucle, fotos_ia, 1)                    # salida 1 = "loop" (salida 0 = "done")
f2.link(fotos_ia, sin_fotos)
f2.link(sin_fotos, prep_ia, 0)
f2.link(sin_fotos, desc_foto, 1)
f2.link(desc_foto, prep_ia)
f2.chain(prep_ia, claude, interpretar, registrar_if)
f2.link(registrar_if, archivos_if, 0)
f2.link(registrar_if, desc_msgs, 1)
f2.chain(desc_msgs, desc_upd, desc_fin, bucle)
f2.link(archivos_if, buscar_mes, 0)
f2.link(archivos_if, componer, 1)
f2.chain(buscar_mes, existe_mes)
f2.link(existe_mes, crear_rep, 0)
f2.link(existe_mes, crear_mes, 1)
f2.link(crear_mes, crear_rep)
f2.chain(crear_rep, a_mover, mover, componer, es_seg)
f2.link(es_seg, app_seg, 0)
f2.link(es_seg, app_pro, 1)
f2.link(app_seg, confirm_txt)
f2.link(app_pro, confirm_txt)
f2.link(confirm_txt, confirmar_if)
f2.link(confirmar_if, enviar, 0)
f2.link(confirmar_if, proc_msgs, 1)
f2.chain(enviar, anotar, proc_msgs, proc_upd, pendiente, hay_cierre)
f2.link(hay_cierre, cerrar, 0)
f2.link(hay_cierre, hay_alerta, 1)
f2.link(cerrar, hay_alerta)
f2.link(hay_alerta, dest, 0)
f2.link(hay_alerta, fin, 1)
f2.link(dest, aviso)
f2.link(aviso, fin)
f2.link(fin, bucle)
f2.add(node('Nota', 'n8n-nodes-base.stickyNote', 1, {"content": (
    "## Flujo 2 · Procesar reportes\nCada 2 min: agrupa los mensajes de la hoja *Mensajes* en reportes, los analiza con "
    "Claude, ordena las fotos en Drive, escribe la fila, confirma en el grupo y avisa a prevención si el riesgo es alto.\n\n"
    "Credenciales: *Google Sheets*, *Google Drive* (OAuth2), *Anthropic* (Header Auth `x-api-key`) y *Evolution API* "
    "(Header Auth `apikey`).\nRellena **Config** igual que en el flujo 1."),
    "height": 280, "width": 460, "color": 4}, [-40, -40]))
d2 = f2.save(os.path.join(OUT, '02_procesar_reportes.json'))

# ---- exportar el código JS de los nodos para comprobar la sintaxis con node --check ----
os.makedirs(os.path.join(OUT, '..', '_fuentes', '_check'), exist_ok=True)
for fl, d in (('f1', d1), ('f2', d2)):
    for i, n in enumerate(d['nodes']):
        if n['type'] == 'n8n-nodes-base.code':
            with open(os.path.join(OUT, '..', '_fuentes', '_check', f'{fl}_{i:02d}.js'), 'w', encoding='utf8') as fh:
                fh.write('(async function(){\n' + n['parameters']['jsCode'] + '\n});\n')
print('n8n ok', len(d1['nodes']), len(d2['nodes']))
