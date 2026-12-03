// Sube/actualiza los workflows 01 y 02 en n8n, asigna las credenciales y los deja activos.
// Uso (desde _fuentes):  python gen_n8n.py ../n8n  &&  node desplegar.js [archivo.json ...]
//   sin argumentos: 01 y 02. Los flujos de ejecución manual (04_…) se suben sin activar.
// Lee N8N_URL y N8N_API_KEY de ../.secrets.env. No muestra ninguna clave.
const fs = require('fs');
const path = require('path');
const DIR = path.join(__dirname, '..', 'n8n');
const env = {};
const texto = fs.readFileSync(path.join(__dirname, '..', '.secrets.env'), 'utf8');
for (const m of texto.matchAll(/^([A-Z0-9_]+)\s*=\s*"([^"]*)"/gm)) env[m[1]] = m[2].replace(/\s+/g, '');
const N8N_URL = (env.N8N_URL || '').replace(/\/$/, ''), N8N_API_KEY = env.N8N_API_KEY;
// IDs de las credenciales creadas en n8n (no son secretos)
const CRED_EVO = 'RELLENAR_CRED_EVOLUTION', CRED_ANT = 'RELLENAR_CRED_ANTHROPIC', CRED_GSHEETS = 'RELLENAR_CRED_SHEETS', CRED_GDRIVE = 'RELLENAR_CRED_DRIVE';
const api = async (method, p, body) => {
  const r = await fetch(N8N_URL + '/api/v1' + p, {
    method, headers: { 'X-N8N-API-KEY': N8N_API_KEY, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const t = await r.text();
  if (!r.ok) throw new Error(`${method} ${p} -> ${r.status} ${t.slice(0, 400)}`);
  return t ? JSON.parse(t) : {};
};
const cred = {
  evo: { httpHeaderAuth: { id: CRED_EVO, name: 'Evolution API · Inspecciones' } },
  ant: { httpHeaderAuth: { id: CRED_ANT, name: 'Anthropic (Claude) · Inspecciones' } },
  gs: { googleSheetsOAuth2Api: { id: CRED_GSHEETS, name: 'Google Sheets · Ferronol' } },
  gd: { googleDriveOAuth2Api: { id: CRED_GDRIVE, name: 'Google Drive · Ferronol' } },
};
function asignar(wf) {
  for (const n of wf.nodes) {
    let c = null;
    const p = n.parameters || {};
    if (n.type === 'n8n-nodes-base.httpRequest') {
      if (p.genericAuthType === 'httpHeaderAuth') c = /anthropic/.test(p.url) ? cred.ant : cred.evo;
      else if (p.nodeCredentialType === 'googleDriveOAuth2Api') c = cred.gd;
    } else if (n.type === 'n8n-nodes-base.googleDrive') c = cred.gd;
    else if (n.type === 'n8n-nodes-base.googleSheets') c = cred.gs;
    if (c) n.credentials = c;
  }
}
(async () => {
  const existentes = (await api('GET', '/workflows?limit=250')).data;
  const archivos = process.argv.slice(2).length ? process.argv.slice(2) : ['01_entrada_whatsapp.json', '02_procesar_reportes.json'];
  for (const file of archivos) {
    const wf = JSON.parse(fs.readFileSync(path.join(DIR, file), 'utf8'));
    asignar(wf);
    const body = { name: wf.name, nodes: wf.nodes, connections: wf.connections, settings: wf.settings || { executionOrder: 'v1' } };
    const mismos = existentes.filter(w => w.name === wf.name && !w.isArchived);
    let id;
    if (mismos.length) {
      id = mismos[0].id;
      if (mismos[0].active) await api('POST', `/workflows/${id}/deactivate`);
      await api('PUT', `/workflows/${id}`, body);
      console.log('actualizado', id, wf.name);
    } else {
      id = (await api('POST', '/workflows', body)).id;
      console.log('creado', id, wf.name);
    }
    if (wf.nodes.some(n => n.type === 'n8n-nodes-base.manualTrigger')) { console.log('  manual: no se activa'); continue; }
    const act = await api('POST', `/workflows/${id}/activate`);
    console.log('  activo:', act.active);
  }
})().catch(e => { console.error('ERROR', e.message); process.exit(1); });
