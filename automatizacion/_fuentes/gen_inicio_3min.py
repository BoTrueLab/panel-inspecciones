"""Workflow manual «Inspecciones · Aviso 3 minutos en Inicio (ejecutar una vez)».

Inserta en la pestaña Inicio de la hoja, justo antes de «DÓNDE ESTÁ CADA COSA», un aviso en rojo con la regla de
los 3 minutos. Si el aviso ya está, no hace nada (se puede repetir sin duplicarlo).

Uso:  python gen_inicio_3min.py ../n8n/05_aviso_3min_inicio.json
"""
import json
import sys
import uuid

SID = 'RELLENAR_SHEET_ID'
CRED_S = {"googleSheetsOAuth2Api": {"id": "RELLENAR_CRED_SHEETS", "name": "Google Sheets · Ferronol"}}
API = "https://sheets.googleapis.com/v4/spreadsheets/"
MARCA = 'REGLA DE LOS 3 MINUTOS'
TEXTO = ('⚠️ IMPORTANTE · REGLA DE LOS 3 MINUTOS\n'
         'Todo lo que una persona envía con menos de 3 minutos entre un mensaje y otro (fotos y textos) se junta en UN SOLO '
         'reporte. Para dos asuntos distintos hay que esperar la confirmación ✅ del primero antes de enviar el segundo.\n'
         'Si ves dos asuntos mezclados en una fila: corrígela y pasa el segundo asunto a Comentarios o a una fila nueva.')

PLAN = r"""
const MARCA = __MARCA__, TEXTO = __TEXTO__;
const libro = $('Leer pestañas').first().json;
const ini = libro.sheets.map(s => s.properties).find(p => p.title === 'Inicio');
if (!ini) return [{ json: { hacer: false, motivo: 'No existe la pestaña Inicio' } }];
const filas = ($input.first().json.values || []).map(r => String(r[0] || ''));
if (filas.some(t => t.includes(MARCA))) return [{ json: { hacer: false, motivo: 'El aviso ya estaba en Inicio' } }];
let h = filas.findIndex(t => t.startsWith('DÓNDE ESTÁ'));        // índice 0 = fila 1
if (h < 0) h = 3;
const sid = ini.sheetId;
const rgb = x => ({ red: parseInt(x.slice(0, 2), 16) / 255, green: parseInt(x.slice(2, 4), 16) / 255, blue: parseInt(x.slice(4, 6), 16) / 255 });
const borde = { style: 'SOLID_THICK', color: rgb('A20000') };
const requests = [
  { insertDimension: { range: { sheetId: sid, dimension: 'ROWS', startIndex: h, endIndex: h + 2 }, inheritFromBefore: false } },
  { updateCells: { range: { sheetId: sid, startRowIndex: h, endRowIndex: h + 2, startColumnIndex: 1, endColumnIndex: 4 },
      rows: [{ values: [{}, {}, {}] }, { values: [{}, {}, {}] }], fields: 'userEnteredValue,userEnteredFormat' } },
  { mergeCells: { range: { sheetId: sid, startRowIndex: h, endRowIndex: h + 1, startColumnIndex: 1, endColumnIndex: 4 }, mergeType: 'MERGE_ALL' } },
  { updateCells: { range: { sheetId: sid, startRowIndex: h, endRowIndex: h + 1, startColumnIndex: 1, endColumnIndex: 2 },
      rows: [{ values: [{ userEnteredValue: { stringValue: TEXTO },
        textFormatRuns: [{ startIndex: 0, format: { bold: true, fontSize: 12, foregroundColor: rgb('A20000') } },
                         { startIndex: TEXTO.indexOf('\n') + 1, format: { bold: false, fontSize: 11, foregroundColor: rgb('000000') } }],
        userEnteredFormat: { backgroundColor: rgb('FCE4E4'), wrapStrategy: 'WRAP', verticalAlignment: 'MIDDLE',
          padding: { top: 8, bottom: 8, left: 10, right: 10 } } }] }],
      fields: 'userEnteredValue,textFormatRuns,userEnteredFormat' } },
  { updateBorders: { range: { sheetId: sid, startRowIndex: h, endRowIndex: h + 1, startColumnIndex: 1, endColumnIndex: 4 },
      top: borde, bottom: borde, left: borde, right: borde } },
  { updateDimensionProperties: { range: { sheetId: sid, dimension: 'ROWS', startIndex: h, endIndex: h + 1 }, properties: { pixelSize: 96 }, fields: 'pixelSize' } },
];
return [{ json: { hacer: true, fila: h + 1, body: { requests } } }];
"""

RESULTADO = r"""
const p = $('Planificar').first().json;
if (!p.hacer) return [{ json: { resultado: 'SIN CAMBIOS', motivo: p.motivo } }];
const r = $input.first().json;
return [{ json: { resultado: r.error ? 'ERROR' : 'OK', fila_del_aviso: p.fila, error: r.error || '' } }];
"""


def nd(name, typ, ver, params, pos, **extra):
    n = {"id": str(uuid.uuid4()), "name": name, "type": typ, "typeVersion": ver, "position": pos, "parameters": params}
    n.update(extra)
    return n


def http(name, method, url, pos, body=None):
    p = {"method": method, "url": url, "authentication": "predefinedCredentialType",
         "nodeCredentialType": "googleSheetsOAuth2Api", "options": {}}
    if body:
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body})
    return nd(name, "n8n-nodes-base.httpRequest", 4.2, p, pos, credentials=CRED_S)


def build():
    plan = PLAN.replace('__MARCA__', json.dumps(MARCA)).replace('__TEXTO__', json.dumps(TEXTO, ensure_ascii=False))
    nodes = [
        nd("Ejecutar", "n8n-nodes-base.manualTrigger", 1, {}, [0, 0]),
        http("Leer pestañas", "GET", f"={API}{SID}?fields=sheets.properties", [200, 0]),
        http("Leer Inicio", "GET", f"={API}{SID}/values/Inicio!B1:B60", [400, 0]),
        nd("Planificar", "n8n-nodes-base.code", 2, {"jsCode": plan}, [600, 0]),
        nd("¿Añadir?", "n8n-nodes-base.if", 2, {
            "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
                           "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.hacer }}", "rightValue": "",
                                           "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                           "combinator": "and"}, "options": {}}, [800, 0]),
        http("Insertar aviso", "POST", f"={API}{SID}:batchUpdate", [1000, -100], body="={{ JSON.stringify($json.body) }}"),
        nd("Resultado", "n8n-nodes-base.code", 2, {"jsCode": RESULTADO}, [1200, 0]),
    ]
    lk = lambda n: {"node": n, "type": "main", "index": 0}
    con = {"Ejecutar": {"main": [[lk("Leer pestañas")]]}, "Leer pestañas": {"main": [[lk("Leer Inicio")]]},
           "Leer Inicio": {"main": [[lk("Planificar")]]}, "Planificar": {"main": [[lk("¿Añadir?")]]},
           "¿Añadir?": {"main": [[lk("Insertar aviso")], [lk("Resultado")]]}, "Insertar aviso": {"main": [[lk("Resultado")]]}}
    nodes.append(nd("Nota", "n8n-nodes-base.stickyNote", 1, {"content": (
        "## Aviso de los 3 minutos en Inicio\nPulsa **Execute workflow**. Añade el aviso en rojo en la pestaña Inicio de la hoja. "
        "Si ya está, no hace nada.\n\nAl terminar, el nodo **Resultado** debe decir *OK*."), "height": 200, "width": 400, "color": 4},
        [-40, -260]))
    return {"name": "Inspecciones · Aviso 3 minutos en Inicio (ejecutar una vez)", "nodes": nodes, "connections": con,
            "settings": {"executionOrder": "v1", "timezone": "Europe/Madrid"}}


if __name__ == '__main__':
    wf = build()
    with open(sys.argv[1], 'w', encoding='utf8') as f:
        json.dump(wf, f, ensure_ascii=False, indent=2)
    import os
    os.makedirs('_check', exist_ok=True)
    for n in wf['nodes']:
        if n['type'] == 'n8n-nodes-base.code':
            with open(os.path.join('_check', 'ini_' + n['name'] + '.js'), 'w', encoding='utf8') as fh:
                fh.write('(async function(){\n' + n['parameters']['jsCode'] + '\n});\n')
    print('aviso 3 min ok', sys.argv[1])
