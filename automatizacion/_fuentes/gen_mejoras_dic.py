"""Workflow de n8n «Inspecciones · Mejoras diciembre 2026 (ejecutar una vez)».

Se ejecuta A MANO desde n8n (botón «Execute workflow»). Hace, en este orden:
  1. Copia de seguridad de la hoja completa en la misma carpeta de Drive.
  2. Crea las pestañas Inicio, Clientes, Zonas y Categorías (copiando lo que hay en «Catálogo»).
  3. Personal: añade las columnas Clientes y Puede_Cerrar (Persona → cliente fijo; administrador → puede cerrar).
  4. Recupera los dos mensajes de texto de María del 02/12 (11:53-11:54) que se descartaron: Estado → REPROCESAR
     (el flujo 2 los registra sin enviar nada al grupo).
  5. Producción: los reportes de María con cliente «No consta» pasan a «Bio Oils».
  6. Formato: colores por estado/riesgo, columnas técnicas plegadas, pestañas internas ocultas, desplegables y avisos
     al editar cabeceras o la pestaña Mensajes.
Se puede repetir sin duplicar nada: lo que ya existe no se vuelve a crear.

Uso:  python gen_mejoras_dic.py ../n8n/04_mejoras_diciembre.json
"""
import json
import sys
import uuid

SID = 'RELLENAR_SHEET_ID'
CRED_S = {"googleSheetsOAuth2Api": {"id": "RELLENAR_CRED_SHEETS", "name": "Google Sheets · Ferronol"}}
CRED_D = {"googleDriveOAuth2Api": {"id": "RELLENAR_CRED_DRIVE", "name": "Google Drive · Ferronol"}}
API = "https://sheets.googleapis.com/v4/spreadsheets/"
IGNORADOS = ['ID_MENSAJE_1', 'ID_MENSAJE_2']
IDS = {'Inicio': 91000, 'Clientes': 91001, 'Zonas': 91002, 'Categorías': 91003}

PLANIFICAR = r"""
const IDS = __IDS__;
const IGNORADOS = __IGN__;
const libro = $('Leer pestañas').first().json;
const props = libro.sheets.map(s => s.properties);
const tit = props.map(p => p.title);
const val = {};
for (const vr of ($input.first().json.valueRanges || [])) val[vr.range.split('!')[0].replace(/^'|'$/g, '')] = vr.values || [];
const norm = x => String(x || '').normalize('NFD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
const letra = n => { let s = ''; n++; while (n > 0) { const m = (n - 1) % 26; s = String.fromCharCode(65 + m) + s; n = Math.floor((n - 1) / 26); } return s; };
const locale = String((libro.properties || {}).locale || 'es_ES');
const SEP = /^(en|ja|zh|ko|he|th|hi)/i.test(locale) ? ',' : ';';
const struct = [], data = [], hechos = [];
// --- 1) pestañas nuevas ---
const nuevas = ['Inicio', 'Clientes', 'Zonas', 'Categorías'].filter(t => !tit.includes(t));
for (const t of nuevas) struct.push({ addSheet: { properties: { title: t, sheetId: IDS[t] } } });
const gid = {}; for (const p of props) gid[p.title] = p.sheetId; for (const t of nuevas) gid[t] = IDS[t];
// --- 2) catálogo → Clientes / Zonas / Categorías (solo si se crean ahora) ---
const cat = (val['Catálogo'] || []).slice(1);
const cli = [['Cliente', 'Descripción']], zon = [['Cliente', 'Zona']], ctg = [['Categoría', 'Descripción', 'Solo para el cliente']];
for (const r of cat) {
  const [tipo, c, v, d] = [r[0], r[1] || '', r[2] || '', r[3] || ''];
  if (!v) continue;
  if (norm(tipo).startsWith('cliente')) cli.push([v, d]);
  else if (norm(tipo).startsWith('zona')) zon.push([c, v]);
  else if (norm(tipo).startsWith('categor')) ctg.push([v, d, c]);
}
if (nuevas.includes('Clientes')) { data.push({ range: 'Clientes!A1', values: cli }); hechos.push(`Clientes: ${cli.length - 1}`); }
if (nuevas.includes('Zonas')) { data.push({ range: 'Zonas!A1', values: zon }); hechos.push(`Zonas: ${zon.length - 1}`); }
if (nuevas.includes('Categorías')) { data.push({ range: "'Categorías'!A1", values: ctg }); hechos.push(`Categorías: ${ctg.length - 1}`); }
// --- 3) Personal ---
const per = val['Personal'] || [[]];
const ph = per[0] || [];
let cCli = ph.findIndex(h => norm(h).startsWith('cliente')), cCer = ph.findIndex(h => norm(h).startsWith('puede'));
const anchoPer = Math.max(ph.length, 3);
if (cCli < 0) { cCli = anchoPer; data.push({ range: `Personal!${letra(cCli)}1`, values: [['Clientes']] }); hechos.push('Personal: columna Clientes'); }
if (cCer < 0) { cCer = Math.max(anchoPer, cCli + 1); data.push({ range: `Personal!${letra(cCer)}1`, values: [['Puede_Cerrar']] }); hechos.push('Personal: columna Puede_Cerrar'); }
const cNom = ph.findIndex(h => norm(h).startsWith('nombre')), cPue = ph.findIndex(h => norm(h).startsWith('puesto'));
const cTel = ph.findIndex(h => norm(h).startsWith('telefono'));
let telMaria = '';
for (let i = 1; i < per.length; i++) {
  const fila = per[i] || [];
  const nombre = norm(fila[cNom]), puesto = norm(fila[cPue]);
  if (nombre === 'nombre apellido') {
    telMaria = String(fila[cTel] || '').replace(/\D/g, '');
    if (!fila[cCli]) { data.push({ range: `Personal!${letra(cCli)}${i + 1}`, values: [['Bio Oils']] }); hechos.push('Persona → cliente fijo'); }
  }
  if (fila[cCer] === undefined || fila[cCer] === '') data.push({ range: `Personal!${letra(cCer)}${i + 1}`, values: [[puesto.startsWith('admin')]] });
}
// --- 4) mensajes de María a recuperar ---
const ms = val['Mensajes'] || [[]];
const mh = ms[0] || [];
const cId = mh.indexOf('ID_Mensaje'), cEst = mh.indexOf('Estado');
let recuperados = 0;
for (let i = 1; i < ms.length; i++) {
  const f = ms[i] || [];
  if (IGNORADOS.includes(f[cId]) && f[cEst] === 'IGNORADO') { data.push({ range: `Mensajes!${letra(cEst)}${i + 1}`, values: [['REPROCESAR']] }); recuperados++; }
}
hechos.push(`Mensajes a recuperar: ${recuperados}`);
// --- 5) reportes de María sin cliente ---
const pr = val['Producción'] || [[]];
const prh = pr[0] || [];
const pTel = prh.indexOf('Telefono'), pCli = prh.indexOf('Cliente'), pId = prh.indexOf('ID_Reporte');
const corregidos = [];
if (telMaria && pTel >= 0 && pCli >= 0) for (let i = 1; i < pr.length; i++) {
  const f = pr[i] || [];
  if (String(f[pTel] || '').replace(/\D/g, '') === telMaria && (!f[pCli] || f[pCli] === 'No consta')) {
    data.push({ range: `'Producción'!${letra(pCli)}${i + 1}`, values: [['Bio Oils']] }); corregidos.push(f[pId]);
  }
}
hechos.push(`Cliente corregido a Bio Oils: ${corregidos.join(', ') || 'ninguno'}`);
// --- 6) pestaña Inicio ---
const fx = v => { if (typeof v !== 'string' || !v.startsWith('=') || SEP === ',') return v; let o = '', t = false; for (const ch of v) { if (ch === '"') t = !t; o += (ch === ',' && !t) ? SEP : ch; } return o; };
const ir = (t, txt) => fx(`=HYPERLINK("#gid=${gid[t]}","${txt || 'Abrir ' + t + ' →'}")`);
const I = [
  ['T', 'REGISTRO DE INSPECCIONES · FERRONOL'],
  ['s', 'La automatización de WhatsApp rellena esta hoja sola. Aquí tienes dónde está cada cosa y cómo cambiar lo que necesites.'],
  ['', ''],
  ['R', __AVISO3__],
  ['', ''],
  ['H', 'DÓNDE ESTÁ CADA COSA'],
  ['L', 'Resumen', 'Cifras del mes: reportes, abiertos, cerrados, por cliente y por categoría.'],
  ['L', 'Producción', 'Un reporte por fila del grupo de producción. Filtra por Estado o por Revisar.'],
  ['L', 'Seguridad', 'Un reporte por fila del grupo de seguridad, con su nivel de riesgo.'],
  ['L', 'Personal', 'Quién reporta: teléfono, nombre, cliente donde trabaja y si puede cerrar reportes de otros.'],
  ['L', 'Clientes', 'Clientes o centros de trabajo (Bio Oils, Impala…).'],
  ['L', 'Zonas', 'Zonas de cada cliente (Refino 1, Depuradora…).'],
  ['L', 'Categorías', 'Tipos de inspección de producción (los puntos del informe mensual).'],
  ['L', 'Configuración', 'Teléfonos que reciben los avisos de seguridad graves.'],
  ['', ''],
  ['H', 'CÓMO AÑADIR…'],
  ['A', '➕ Una persona', 'En Personal, una fila nueva: Teléfono con prefijo y sin espacios ni «+» (ej. 34600111222), Nombre y Puesto. '
    + 'En «Clientes» elige el centro donde trabaja siempre: sus reportes se asignarán a ese cliente sin que lo diga. Si trabaja en varios, escríbelos '
    + 'separados por comas (Bio Oils, Impala); si va cambiando, déjalo vacío. Marca «Puede_Cerrar» solo si debe poder cerrar reportes de otras personas.'],
  ['A', '➕ Un cliente o centro', 'En Clientes, una fila nueva con el nombre y una descripción. Pon en la descripción cómo lo suelen escribir en WhatsApp '
    + '(ej. «Bio Oil», «Biooil»): ayuda a la IA a reconocerlo. Después añade sus zonas en Zonas.'],
  ['A', '➕ Una zona', 'En Zonas, una fila nueva: elige el cliente en el desplegable y escribe el nombre de la zona.'],
  ['A', '➕ Un tipo de inspección', 'En Categorías, una fila nueva con el nombre y cuándo se usa. Si solo vale para un cliente, elígelo en la tercera '
    + 'columna; si vale para todos, déjala vacía.'],
  ['n', 'Los cambios se aplican solos en unos 2 minutos. No hace falta avisar a nadie ni tocar n8n.'],
  ['', ''],
  ['H', 'CÓMO SE CIERRA UNA INCIDENCIA'],
  ['A', 'Por WhatsApp', 'Mantener pulsado el mensaje de confirmación del bot → Responder, y enviar la foto del después o escribir «resuelto».'],
  ['A', 'Quién puede', 'Quien la reportó, o una persona con «Puede_Cerrar» marcado en Personal. Si lo intenta otra persona, no se cierra: '
    + 'su mensaje queda como comentario y el bot avisa en el grupo.'],
  ['A', 'A mano', 'En Producción o Seguridad: cambia Estado a «Cerrado» y escribe la Fecha_Cierre (AAAA-MM-DD).'],
  ['', ''],
  ['H', 'CÓMO LEER LOS REGISTROS'],
  ['A', 'Colores', 'Estado: rojo = Abierto · amarillo = Pendiente · verde = Cerrado. Revisar = «Sí» en amarillo: la IA no estaba segura o '
    + 'falta algo (lee la Nota_Revision).'],
  ['A', 'Sin foto', 'Reportes enviados solo con texto. Se registran igual; en Fase_Fotos pone «Sin foto».'],
  ['A', 'Columnas plegadas', 'Las columnas con «+» encima son técnicas (teléfono, IDs de mensajes…). Se abren con el «+» si hace falta.'],
  ['', ''],
  ['H', 'NO TOCAR'],
  ['n', 'No cambies el nombre de las pestañas ni las cabeceras (fila 1): la automatización escribe por nombre. Las pestañas ocultas '
    + '(Mensajes, Listas, Catálogo antiguo) son internas.'],
];
const filasI = [];
I.forEach((x, i) => {
  if (x[0] === 'L') filasI.push([x[1], x[2], ir(x[1])]);
  else if (x[0] === 'A') filasI.push([x[1], x[2], '']);
  else filasI.push([x[1], '', '']);
});
if (nuevas.includes('Inicio')) data.push({ range: 'Inicio!B2', values: filasI });
return [{ json: { struct: { requests: struct }, hay_struct: struct.length > 0, values: { valueInputOption: 'USER_ENTERED', data },
  hechos, nuevas, tiposInicio: I.map(x => x[0]), cCli, cCer, cTelPer: cTel } }];
"""

FORMATO = r"""
const plan = $('Planificar').first().json;
const libro = $input.first().json;
const sh = {}; for (const s of libro.sheets) sh[s.properties.title] = s;
const id = t => sh[t] && sh[t].properties.sheetId;
const val = {};
for (const vr of ($('Leer valores').first().json.valueRanges || [])) val[vr.range.split('!')[0].replace(/^'|'$/g, '')] = vr.values || [];
const rgb = h => ({ red: parseInt(h.slice(0, 2), 16) / 255, green: parseInt(h.slice(2, 4), 16) / 255, blue: parseInt(h.slice(4, 6), 16) / 255 });
const R = [];
const ancho = (t, i, px) => R.push({ updateDimensionProperties: { range: { sheetId: id(t), dimension: 'COLUMNS', startIndex: i, endIndex: i + 1 }, properties: { pixelSize: px }, fields: 'pixelSize' } });
const fmt = (t, r1, r2, c1, c2, f, fields) => R.push({ repeatCell: { range: { sheetId: id(t), startRowIndex: r1, endRowIndex: r2, startColumnIndex: c1, endColumnIndex: c2 }, cell: { userEnteredFormat: f }, fields: fields || 'userEnteredFormat' } });
const cab = { backgroundColor: rgb('A20000'), textFormat: { bold: true, foregroundColor: rgb('FFFFFF') }, verticalAlignment: 'MIDDLE' };
// --- Inicio ---
if (plan.nuevas.includes('Inicio')) {
  R.push({ updateSheetProperties: { properties: { sheetId: id('Inicio'), gridProperties: { hideGridlines: true } }, fields: 'gridProperties.hideGridlines' } });
  ancho('Inicio', 0, 24); ancho('Inicio', 1, 210); ancho('Inicio', 2, 640); ancho('Inicio', 3, 170);
  fmt('Inicio', 1, 2 + plan.tiposInicio.length, 1, 4, { wrapStrategy: 'WRAP', verticalAlignment: 'TOP', textFormat: { fontSize: 10 } });
  plan.tiposInicio.forEach((k, i) => {
    const r = i + 1;
    if (k === 'T') fmt('Inicio', r, r + 1, 1, 4, { textFormat: { bold: true, fontSize: 16, foregroundColor: rgb('A20000') } });
    if (k === 's' || k === 'n') { fmt('Inicio', r, r + 1, 1, 4, { textFormat: { italic: true, fontSize: 10, foregroundColor: rgb('595959') }, wrapStrategy: 'OVERFLOW_CELL' }); }
    if (k === 'R') { R.push({ mergeCells: { range: { sheetId: id('Inicio'), startRowIndex: r, endRowIndex: r + 1, startColumnIndex: 1, endColumnIndex: 4 }, mergeType: 'MERGE_ALL' } });
      fmt('Inicio', r, r + 1, 1, 4, { backgroundColor: rgb('FCE4E4'), wrapStrategy: 'WRAP', verticalAlignment: 'MIDDLE', textFormat: { bold: true, fontSize: 11, foregroundColor: rgb('A20000') } });
      R.push({ updateDimensionProperties: { range: { sheetId: id('Inicio'), dimension: 'ROWS', startIndex: r, endIndex: r + 1 }, properties: { pixelSize: 96 }, fields: 'pixelSize' } }); }
    if (k === 'H') fmt('Inicio', r, r + 1, 1, 4, { backgroundColor: rgb('A20000'), textFormat: { bold: true, foregroundColor: rgb('FFFFFF') }, verticalAlignment: 'MIDDLE' });
    if (k === 'L' || k === 'A') fmt('Inicio', r, r + 1, 1, 2, { textFormat: { bold: true, fontSize: 10 }, verticalAlignment: 'TOP', wrapStrategy: 'WRAP' });
    if (k === 'L' || k === 'A') R.push({ updateBorders: { range: { sheetId: id('Inicio'), startRowIndex: r, endRowIndex: r + 1, startColumnIndex: 1, endColumnIndex: 4 }, bottom: { style: 'SOLID', color: rgb('E0E0E0') } } });
  });
}
// --- Clientes / Zonas / Categorías ---
for (const [t, ws] of [['Clientes', [200, 560]], ['Zonas', [200, 280]], ['Categorías', [320, 560, 200]]]) {
  if (!plan.nuevas.includes(t)) continue;
  R.push({ updateSheetProperties: { properties: { sheetId: id(t), gridProperties: { frozenRowCount: 1 }, tabColor: rgb('1F497D') }, fields: 'gridProperties.frozenRowCount,tabColor' } });
  ws.forEach((px, i) => ancho(t, i, px));
  fmt(t, 0, 1, 0, ws.length, cab);
  fmt(t, 1, 500, 0, ws.length, { wrapStrategy: 'WRAP', verticalAlignment: 'TOP' });
}
const listaClientes = { condition: { type: 'ONE_OF_RANGE', values: [{ userEnteredValue: '=Clientes!$A$2:$A$200' }] }, strict: false, showCustomUi: true,
  inputMessage: 'Elige un cliente de la pestaña Clientes' };
if (plan.nuevas.includes('Zonas')) R.push({ setDataValidation: { range: { sheetId: id('Zonas'), startRowIndex: 1, endRowIndex: 1000, startColumnIndex: 0, endColumnIndex: 1 }, rule: listaClientes } });
if (plan.nuevas.includes('Categorías')) R.push({ setDataValidation: { range: { sheetId: id('Categorías'), startRowIndex: 1, endRowIndex: 1000, startColumnIndex: 2, endColumnIndex: 3 }, rule: listaClientes } });
// --- Personal ---
fmt('Personal', 0, 1, 0, Math.max(plan.cCli, plan.cCer) + 1, cab);
ancho('Personal', plan.cCli, 220); ancho('Personal', plan.cCer, 110);
R.push({ setDataValidation: { range: { sheetId: id('Personal'), startRowIndex: 1, endRowIndex: 500, startColumnIndex: plan.cCli, endColumnIndex: plan.cCli + 1 },
  rule: { ...listaClientes, inputMessage: 'Cliente donde trabaja siempre. Varios: escríbelos separados por comas. Vacío si va cambiando.' } } });
R.push({ setDataValidation: { range: { sheetId: id('Personal'), startRowIndex: 1, endRowIndex: 500, startColumnIndex: plan.cCer, endColumnIndex: plan.cCer + 1 },
  rule: { condition: { type: 'BOOLEAN' }, inputMessage: 'Marcado = puede cerrar reportes de otras personas' } } });
if (plan.cTelPer >= 0) fmt('Personal', 1, 500, plan.cTelPer, plan.cTelPer + 1, { numberFormat: { type: 'TEXT' } }, 'userEnteredFormat.numberFormat');
// --- Producción / Seguridad: colores, columnas técnicas plegadas, Fase_Fotos con «Sin foto» ---
const TECNICAS = ['Semana', 'Mes', 'Telefono', 'Origen_Texto', 'Enlaces_Fotos', 'Confianza_IA', 'IDs_Mensajes', 'ID_Msg_Confirmacion', 'Registrado_En'];
const COLOR_ESTADO = { Abierto: 'F4CCCC', Pendiente: 'FFF2CC', Cerrado: 'D9EAD3' };
const COLOR_NIVEL = { Trivial: 'C6EFCE', Tolerable: 'E2EFDA', Moderado: 'FFEB9C', Importante: 'F8CBAD', Intolerable: 'FF7C80' };
for (const t of ['Producción', 'Seguridad']) {
  const h = (val[t] || [[]])[0] || [];
  const col = n => h.indexOf(n);
  const s = sh[t];
  if (!s) continue;
  const regla = (c, txt, color) => c >= 0 && R.push({ addConditionalFormatRule: { index: 0, rule: { ranges: [{ sheetId: id(t), startRowIndex: 1, endRowIndex: 5000, startColumnIndex: c, endColumnIndex: c + 1 }],
    booleanRule: { condition: { type: 'TEXT_EQ', values: [{ userEnteredValue: txt }] }, format: { backgroundColor: rgb(color) } } } } });
  if (!(s.conditionalFormats || []).length) {
    for (const [k, c] of Object.entries(COLOR_ESTADO)) regla(col('Estado'), k, c);
    regla(col('Revisar'), 'Sí', 'FFE599');
    if (t === 'Seguridad') for (const [k, c] of Object.entries(COLOR_NIVEL)) regla(col('Nivel_Riesgo'), k, c);
  }
  if (!(s.columnGroups || []).length) {
    const idx = TECNICAS.map(col).filter(i => i >= 0).sort((a, b) => a - b);
    const tramos = []; for (const i of idx) { const u = tramos[tramos.length - 1]; if (u && u[1] === i) u[1] = i + 1; else tramos.push([i, i + 1]); }
    for (const [a, b] of tramos) R.push({ addDimensionGroup: { range: { sheetId: id(t), dimension: 'COLUMNS', startIndex: a, endIndex: b } } });
    for (const [a, b] of tramos) R.push({ updateDimensionGroup: { dimensionGroup: { range: { sheetId: id(t), dimension: 'COLUMNS', startIndex: a, endIndex: b }, depth: 1, collapsed: true }, fields: 'collapsed' } });
  }
  const cf = col('Fase_Fotos');
  if (cf >= 0) R.push({ setDataValidation: { range: { sheetId: id(t), startRowIndex: 1, endRowIndex: 5000, startColumnIndex: cf, endColumnIndex: cf + 1 },
    rule: { condition: { type: 'ONE_OF_LIST', values: ['Antes', 'Después', 'Antes y después', 'Única', 'Sin foto'].map(v => ({ userEnteredValue: v })) }, strict: false, showCustomUi: true } } });
  if (!(s.protectedRanges || []).length) R.push({ addProtectedRange: { protectedRange: { range: { sheetId: id(t), startRowIndex: 0, endRowIndex: 1 },
    description: 'Cabeceras: la automatización escribe por nombre de columna', warningOnly: true } } });
}
if (sh['Mensajes'] && !(sh['Mensajes'].protectedRanges || []).length) R.push({ addProtectedRange: { protectedRange: { range: { sheetId: id('Mensajes') },
  description: 'Registro técnico de la automatización: no editar', warningOnly: true } } });
// --- orden, colores y pestañas ocultas ---
const orden = ['Inicio', 'Resumen', 'Producción', 'Seguridad', 'Personal', 'Clientes', 'Zonas', 'Categorías', 'Configuración'];
const ocultas = ['Mensajes', 'Listas', 'Catálogo', 'Instrucciones'];
const color = { Inicio: 'A20000', Resumen: 'A20000', 'Producción': 'C0504D', Seguridad: '1F497D', Personal: '4F6228', Configuración: '7F7F7F' };
let i = 0;
for (const t of orden) if (sh[t]) {
  const p = { sheetId: id(t), index: i++ }; let fields = 'index';
  if (color[t]) { p.tabColor = rgb(color[t]); fields += ',tabColor'; }
  R.push({ updateSheetProperties: { properties: p, fields } });
}
for (const t of ocultas) if (sh[t]) R.push({ updateSheetProperties: { properties: { sheetId: id(t), hidden: true }, fields: 'hidden' } });
return [{ json: { requests: R } }];
"""

RESUMEN = r"""
const plan = $('Planificar').first().json;
const fallos = [];
for (const n of ['Copia de seguridad', 'Crear pestañas', 'Escribir contenido', 'Dar formato']) {
  try { const j = $(n).first().json; if (j && j.error) fallos.push(`${n}: ${JSON.stringify(j.error).slice(0, 300)}`); } catch (e) { /* no se ejecutó */ }
}
const copia = $('Copia de seguridad').first().json;
return [{ json: { resultado: fallos.length ? 'CON ERRORES' : 'OK', copia_de_seguridad: copia.name || '', hechos: plan.hechos, fallos } }];
"""


def nd(name, typ, ver, params, pos, **extra):
    n = {"id": str(uuid.uuid4()), "name": name, "type": typ, "typeVersion": ver, "position": pos, "parameters": params}
    n.update(extra)
    return n


def http(name, method, url, pos, body=None, drive=False):
    p = {"method": method, "url": url, "authentication": "predefinedCredentialType",
         "nodeCredentialType": "googleDriveOAuth2Api" if drive else "googleSheetsOAuth2Api", "options": {}}
    if body:
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body})
    return nd(name, "n8n-nodes-base.httpRequest", 4.2, p, pos, credentials=CRED_D if drive else CRED_S)


def build():
    plan_js = PLANIFICAR.replace('__IDS__', json.dumps(IDS, ensure_ascii=False)).replace('__IGN__', json.dumps(IGNORADOS))
    from gen_inicio_3min import TEXTO as AVISO3
    plan_js = plan_js.replace('__AVISO3__', json.dumps(AVISO3, ensure_ascii=False))
    rangos = ['Cat%C3%A1logo!A1:D500', 'Personal!A1:Z500', 'Mensajes!A1:Z5000', '%27Producci%C3%B3n%27!A1:BZ5000', 'Seguridad!A1:BZ1']
    nodes = [
        nd("Ejecutar", "n8n-nodes-base.manualTrigger", 1, {}, [0, 0]),
        http("Copia de seguridad", "POST", f"=https://www.googleapis.com/drive/v3/files/{SID}/copy?supportsAllDrives=true&fields=id,name",
             [200, 0], drive=True,
             body="={{ JSON.stringify({ name: 'COPIA DE SEGURIDAD ' + $now.setZone('Europe/Madrid').toFormat('yyyy-LL-dd HH.mm') + ' · Registro inspecciones (antes de mejoras)' }) }}"),
        http("Leer pestañas", "GET", f"={API}{SID}?fields=properties.locale,sheets(properties,conditionalFormats,protectedRanges,columnGroups)", [400, 0]),
        http("Leer valores", "GET", f"={API}{SID}/values:batchGet?" + '&'.join('ranges=' + r for r in rangos), [600, 0]),
        nd("Planificar", "n8n-nodes-base.code", 2, {"jsCode": plan_js}, [800, 0]),
        nd("¿Pestañas nuevas?", "n8n-nodes-base.if", 2, {
            "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
                           "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.hay_struct }}", "rightValue": "",
                                           "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                           "combinator": "and"}, "options": {}}, [1000, 0]),
        http("Crear pestañas", "POST", f"={API}{SID}:batchUpdate", [1200, -120],
             body="={{ JSON.stringify($('Planificar').first().json.struct) }}"),
        http("Escribir contenido", "POST", f"={API}{SID}/values:batchUpdate", [1400, 0],
             body="={{ JSON.stringify($('Planificar').first().json.values) }}"),
        http("Releer pestañas", "GET", f"={API}{SID}?fields=sheets(properties,conditionalFormats,protectedRanges,columnGroups)", [1600, 0]),
        nd("Preparar formato", "n8n-nodes-base.code", 2, {"jsCode": FORMATO}, [1800, 0]),
        http("Dar formato", "POST", f"={API}{SID}:batchUpdate", [2000, 0], body="={{ JSON.stringify($json) }}"),
        nd("Resultado", "n8n-nodes-base.code", 2, {"jsCode": RESUMEN}, [2200, 0]),
    ]
    con = {}
    for a, b in zip(nodes, nodes[1:]):
        con[a["name"]] = {"main": [[{"node": b["name"], "type": "main", "index": 0}]]}
    lk = lambda n: {"node": n, "type": "main", "index": 0}
    con["¿Pestañas nuevas?"] = {"main": [[lk("Crear pestañas")], [lk("Escribir contenido")]]}
    nodes.append(nd("Nota", "n8n-nodes-base.stickyNote", 1, {"content": (
        "## Mejoras diciembre 2026 · ejecutar UNA vez\n"
        "Pulsa **Execute workflow**. Primero hace una copia de seguridad de la hoja en Drive y luego la reorganiza.\n\n"
        "Al terminar, abre el nodo **Resultado**: debe decir *OK*."), "height": 220, "width": 420, "color": 4}, [-40, -280]))
    return {"name": "Inspecciones · Mejoras diciembre 2026 (ejecutar una vez)", "nodes": nodes, "connections": con,
            "settings": {"executionOrder": "v1", "timezone": "Europe/Madrid"}}


if __name__ == '__main__':
    wf = build()
    with open(sys.argv[1], 'w', encoding='utf8') as f:
        json.dump(wf, f, ensure_ascii=False, indent=2)
    import os
    os.makedirs('_check', exist_ok=True)
    for n in wf['nodes']:
        if n['type'] == 'n8n-nodes-base.code':
            with open(os.path.join('_check', 'mej_' + n['name'].replace(' ', '_') + '.js'), 'w', encoding='utf8') as fh:
                fh.write('(async function(){\n' + n['parameters']['jsCode'] + '\n});\n')
    print('mejoras ok', sys.argv[1], len(wf['nodes']), 'nodos')
