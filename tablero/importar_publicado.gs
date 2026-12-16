/**
 * Piloto medallón · trae lo publicado (CSV en una carpeta de Drive) a esta hoja de cálculo.
 *
 * Cada CSV de la carpeta queda en una pestaña con su nombre (oro_metrica_deuda_vencida,
 * _estado_publicacion, etc.). Looker Studio lee estas pestañas.
 *
 * Cómo instalarlo (una sola vez), en la hoja de cálculo:
 *   1. Extensiones → Apps Script. Borrá lo que haya y pegá este archivo.
 *   2. Cambiá CARPETA_ID por el ID de la carpeta "publicado" de Drive (lo que viene
 *      después de /folders/ en la dirección de la carpeta).
 *   3. Guardá, elegí la función `actualizar` y tocá Ejecutar. La primera vez Google pide
 *      permiso para leer Drive y escribir en la hoja: es tu cuenta, sobre tus archivos.
 *   4. Opcional: ejecutá `instalarActualizacionDiaria` para que se actualice sola a las 8.
 * Después aparece un menú "Piloto" en la hoja con "Actualizar desde Drive".
 *
 * Los números se guardan como números (aunque la hoja esté en castellano, que usa coma
 * decimal) y las fechas como fechas, así Looker los entiende sin configurar nada.
 * No borra pestañas: si un CSV deja de publicarse, su pestaña queda como estaba.
 */
const CARPETA_ID = 'PEGAR_ACA_EL_ID_DE_LA_CARPETA_publicado';

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Piloto').addItem('Actualizar desde Drive', 'actualizar').addToUi();
}

function actualizar() {
  const carpeta = DriveApp.getFolderById(CARPETA_ID);
  const libro = SpreadsheetApp.getActive();
  const hechos = [];
  const archivos = carpeta.getFiles();
  while (archivos.hasNext()) {
    const archivo = archivos.next();
    const nombre = archivo.getName();
    if (!/\.csv$/i.test(nombre)) continue;
    const filas = Utilities.parseCsv(archivo.getBlob().getDataAsString('UTF-8'));
    if (!filas.length) continue;
    const ancho = filas[0].length;
    const valores = filas.map((fila, i) => {
      const completa = fila.concat(Array(Math.max(0, ancho - fila.length)).fill('')).slice(0, ancho);
      return i === 0 ? completa : completa.map(convertir);
    });
    const pestaña = nombre.replace(/\.csv$/i, '');
    const hoja = libro.getSheetByName(pestaña) || libro.insertSheet(pestaña);
    hoja.clearContents();
    hoja.getRange(1, 1, valores.length, ancho).setValues(valores);
    hechos.push(`${pestaña}: ${valores.length - 1} filas`);
  }
  console.log('Actualizado: ' + hechos.join(' · '));
  try { SpreadsheetApp.getActive().toast(hechos.join('\n'), 'Piloto: actualizado', 8); } catch (e) { console.log(e); }
}

// "301368097.36" → número; "2025-12-31" → fecha; "2026-12-16 10:50:26-03" → fecha y hora.
function convertir(v) {
  if (v === '') return '';
  if (/^-?\d+(\.\d+)?$/.test(v) && v.length < 16) return Number(v);
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) {
    const [a, m, d] = v.split('-').map(Number);
    return new Date(a, m - 1, d);
  }
  if (/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}/.test(v)) {
    const iso = v.replace(' ', 'T').replace(/([+-]\d{2})$/, '$1:00');
    const f = new Date(iso);
    return isNaN(f) ? v : f;
  }
  return v;
}

function instalarActualizacionDiaria() {
  ScriptApp.getProjectTriggers().filter((t) => t.getHandlerFunction() === 'actualizar')
    .forEach((t) => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('actualizar').timeBased().everyDays(1).atHour(8).create();
}
