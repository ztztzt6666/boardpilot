"""JavaScript snippets executed inside the JLCEDA Pro editor.

Every snippet is an async function body. Input is read from ``__CLI__.args``.
"""

BOOTSTRAP = r"""
const a = __CLI__.args;
function must(v, label) { if (!v) throw new Error(label); return v; }

const projectId = must(
  await eda.dmt_Project.createProject(a.friendlyName, a.projectName, undefined, undefined, a.description),
  'createProject failed'
);
if (!(await eda.dmt_Project.openProject(projectId))) throw new Error('openProject failed');
if (!(await eda.dmt_Project.waitForReady(projectId, 60000))) throw new Error('project not ready');

const schematicUuid = must(await eda.dmt_Schematic.createSchematic(), 'createSchematic failed');
if (!(await eda.dmt_Project.waitForReady(projectId, 60000))) throw new Error('tree not ready');

const info = await eda.dmt_Schematic.getSchematicInfo(schematicUuid);
const page = (info && info.page || [])[0];
if (!page) throw new Error('schematic has no page');

const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
const docReady = tabId ? await eda.dmt_EditorControl.waitForDocumentReady(tabId, 30000) : false;

const projectDir = a.projectsRoot + '/' + a.friendlyName + '/';
return {
  projectId,
  schematicUuid,
  schematicName: info.name,
  pageName: page.name,
  tabId,
  docReady,
  projectDir
};
"""

RESOLVE_PARTS = r"""
const a = __CLI__.args;
const systemLibraryUuid = await eda.lib_LibrariesList.getSystemLibraryUuid();
const out = { systemLibraryUuid, parts: {} };
for (const lcsc of a.lcscIds) {
  try {
    const found = await eda.lib_Device.searchByProperties(
      { supplierId: lcsc }, undefined, undefined, undefined, 1, 1
    );
    const item = found && found[0];
    out.parts[lcsc] = item
      ? { name: item.name, uuid: item.uuid, lcsc, footprint: item.footprintName, value: item.otherProperty && item.otherProperty['Value'] }
      : null;
  } catch (e) {
    out.parts[lcsc] = { error: String(e) };
  }
}
return out;
"""

ADD_PARTS = r"""
const a = __CLI__.args;
function unwrap(r, label) {
  if (r && r.ok === false) throw new Error(label + ': ' + JSON.stringify(r.error));
  return r && Object.prototype.hasOwnProperty.call(r, 'value') ? r.value : r;
}
const out = {};
for (const p of a.parts) {
  const added = unwrap(await eda.sch_SourcePrimitiveComponent.add({
    projectId: a.projectId,
    schematicName: a.schematicName,
    pageName: a.pageName,
    libraryUuid: a.libraryUuid,
    name: p.name,
    x: p.x,
    y: p.y,
    designator: p.ref,
    rotation: p.rotation || 0,
    mirror: false
  }), 'add ' + p.ref);
  out[p.ref] = added;
}
return out;
"""

GET_PINS = r"""
const a = __CLI__.args;
function unwrap(r, label) {
  if (r && r.ok === false) throw new Error(label + ': ' + JSON.stringify(r.error));
  return r && Object.prototype.hasOwnProperty.call(r, 'value') ? r.value : r;
}
const out = {};
for (const ref of a.refs) {
  const primitiveId = a.primitiveIds[ref];
  out[ref] = unwrap(await eda.sch_SourcePin.getGeometry({
    projectId: a.projectId,
    schematicName: a.schematicName,
    pageName: a.pageName,
    primitiveId
  }), 'pins ' + ref);
}
return out;
"""

ADD_WIRES = r"""
const a = __CLI__.args;
function unwrap(r, label) {
  if (r && r.ok === false) throw new Error(label + ': ' + JSON.stringify(r.error));
  return r && Object.prototype.hasOwnProperty.call(r, 'value') ? r.value : r;
}
const out = [];
for (const wire of a.wires) {
  out.push(unwrap(await eda.sch_SourcePrimitiveWire.add({
    projectId: a.projectId,
    schematicName: a.schematicName,
    pageName: a.pageName,
    net: wire.net,
    line: wire.line
  }), 'wire ' + wire.net));
}
return out;
"""

ADD_LABELS = r"""
const a = __CLI__.args;
function unwrap(r, label) {
  if (r && r.ok === false) throw new Error(label + ': ' + JSON.stringify(r.error));
  return r && Object.prototype.hasOwnProperty.call(r, 'value') ? r.value : r;
}
const out = [];
for (const label of a.labels) {
  out.push(unwrap(await eda.sch_SourcePrimitiveAttribute.addNetLabel({
    projectId: a.projectId,
    schematicName: a.schematicName,
    pageName: a.pageName,
    net: label.net,
    x: label.x,
    y: label.y,
    rotation: label.rotation || 0,
    mirror: false
  }), 'label ' + label.net));
}
return out;
"""

ADD_FLAGS = r"""
const a = __CLI__.args;
function unwrap(r, label) {
  if (r && r.ok === false) throw new Error(label + ': ' + JSON.stringify(r.error));
  return r && Object.prototype.hasOwnProperty.call(r, 'value') ? r.value : r;
}
const out = [];
for (const flag of a.flags) {
  out.push(unwrap(await eda.sch_SourcePrimitiveComponent.addNetFlag({
    projectId: a.projectId,
    schematicName: a.schematicName,
    pageName: a.pageName,
    type: flag.type,
    net: flag.net,
    x: flag.x,
    y: flag.y,
    rotation: flag.rotation || 0
  }), 'flag ' + flag.net));
}
return out;
"""

CREATE_PCB = r"""
const a = __CLI__.args;
const out = {};
try { out.pcbUuid = await eda.dmt_Pcb.createPcb(); } catch (e) { out.createError = String(e); }
if (out.pcbUuid) {
  await eda.dmt_Project.waitForReady(a.projectId, 60000);
  try { out.boardName = await eda.dmt_Board.createBoard(a.schematicUuid, out.pcbUuid); } catch (e) { out.boardError = String(e); }
  await eda.dmt_Project.waitForReady(a.projectId, 60000);
  try { out.tabId = await eda.dmt_EditorControl.openDocument(out.pcbUuid); } catch (e) { out.openError = String(e); }
  if (out.tabId) out.docReady = await eda.dmt_EditorControl.waitForDocumentReady(out.tabId, 30000);
  try { out.imported = await eda.pcb_Document.importChanges(a.schematicUuid, true); } catch (e) { out.importError = String(e); }
  try {
    const poly = eda.pcb_MathPolygon.createPolygon([
      0, 0, 'L', a.width, 0, a.width, a.height, 0, a.height, 0, 0
    ]);
    const outline = await eda.pcb_PrimitivePolyline.create('', 11, poly, 10, false);
    out.outline = outline ? outline.getState_PrimitiveId() : null;
  } catch (e) { out.outlineError = String(e); }
  try { await eda.pcb_Document.zoomToBoardOutline(); } catch (e) { out.zoomError = String(e); }
  try { out.saved = await eda.pcb_Document.save(); } catch (e) { out.saveError = String(e); }
}
return out;
"""

PCB_AUTO = r"""
const a = __CLI__.args || {};
const out = { placement: null, layout: null, route: null };

function sleep(ms) {
  return new Promise((resolve, reject) => {
    const token = 'bp-route-' + Math.random().toString(36).slice(2);
    if (!eda.sys_Timer.setTimeoutTimer(token, ms, resolve)) reject(new Error('timer failed'));
  });
}

async function waitJob(jobId, budgetMs) {
  const started = Date.now();
  let last = null;
  while (Date.now() - started < budgetMs) {
    const status = await eda.pcb_Document.getAutoJobStatus(jobId);
    if (!status) return { jobId, missing: true, last };
    last = status;
    if (status.state === 'completed' || status.state === 'failed' || status.state === 'canceled') {
      let log = null;
      try { log = await eda.pcb_Document.getAutoJobLog(jobId); } catch (e) { log = { error: String(e) }; }
      return { jobId, status: summarizeStatus(status), log: summarizeLog(log) };
    }
    await sleep(1000);
  }
  return { jobId, timeout: true, last: summarizeStatus(last) };
}

function summarizeStatus(status) {
  if (!status) return status;
  return {
    jobId: status.jobId,
    state: status.state,
    progress: status.progress,
    partial: status.partial,
    error: status.error
  };
}

// Legacy engines return a large result payload with every placed pad; keep the
// message tail only so result.json stays reviewable.
function summarizeLog(log) {
  if (!log) return null;
  if (log.error) return { error: log.error };
  const entries = log.logs || [];
  const total = entries.length;
  const tail = entries.slice(-120).map((entry) => {
    if (typeof entry === 'string') return entry;
    return String((entry && entry.message) || '');
  }).filter(Boolean);
  return { total, truncated: total > tail.length, tail };
}

// Deterministic shelf placement: pack components by pad extent inside the board
// outline instead of trusting the built-in auto layout. Pad coordinates are the
// only footprint extent the CLI exposes without parsing footprints ourselves.
async function placeComponents() {
  if (!a.placement || a.placement === 'none') return null;
  if (a.placement === 'auto') {
    const job = await eda.pcb_Document.startAutoLayout();
    return { strategy: 'auto', ...(await waitJob(job.jobId, a.layoutBudgetMs || 180000)) };
  }
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  if (!comps || !comps.length) return { strategy: 'shelf', placed: 0, skipped: ['no components'] };

  const margin = a.boardMargin || 100;
  const gap = a.boardGap || 150;

  const items = [];
  for (const comp of comps) {
    const id = comp.getState_PrimitiveId();
    let bbox = null;
    try {
      const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id);
      if (pads && pads.length) {
        const xs = [];
        const ys = [];
        for (const pad of pads) {
          xs.push(pad.getState_X());
          ys.push(pad.getState_Y());
        }
        bbox = {
          minX: Math.min.apply(null, xs),
          maxX: Math.max.apply(null, xs),
          minY: Math.min.apply(null, ys),
          maxY: Math.max.apply(null, ys)
        };
      }
    } catch (e) { bbox = null; }
    const w = bbox ? Math.max(60, bbox.maxX - bbox.minX) : 200;
    const h = bbox ? Math.max(60, bbox.maxY - bbox.minY) : 200;
    // Connectors and battery holders carry mounting slots or a shield that the
    // pad extent does not cover, so reserve extra keep-out around them.
    const isConnector = /^(J|BT|USB|SW|DC|CON)/i.test(String(comp.getState_Designator() || ''));
    const pad = isConnector ? (a.connectorPad || 400) : 0;
    // Keep origin->pad-center offset so a re-placement can be computed from the
    // live origin without re-measuring the footprint after every move.
    const originX = comp.getState_X();
    const originY = comp.getState_Y();
    const centerX = bbox ? (bbox.minX + bbox.maxX) / 2 : originX;
    const centerY = bbox ? (bbox.minY + bbox.maxY) / 2 : originY;
    items.push({
      id,
      comp,
      w: w + pad,
      h: h + pad,
      connector: isConnector,
      offsetX: originX - centerX,
      offsetY: originY - centerY,
      measurable: !!bbox
    });
  }

  // Tall parts first keeps rows compact; connectors lead so their keep-out is
  // reserved before small passives are packed around them.
  items.sort((p, q) =>
    (q.connector ? 1 : 0) - (p.connector ? 1 : 0) ||
    q.h - p.h ||
    String(p.comp.getState_Designator()).localeCompare(String(q.comp.getState_Designator()))
  );

  async function pack(cfgMargin, cfgGap) {
    const left = cfgMargin;
    const right = (a.boardWidth || 0) - cfgMargin;
    const bottom = cfgMargin;
    const top = (a.boardHeight || 0) - cfgMargin;
    const placed = [];
    const skipped = [];
    let cursorX = left;
    let cursorY = top;
    let rowHeight = 0;

    for (const item of items) {
      const cellW = item.w + cfgGap;
      const cellH = item.h + cfgGap;
      if (cursorX > left && cursorX + cellW > right) {
        cursorX = left;
        cursorY -= rowHeight;
        rowHeight = 0;
      }
      if (!item.measurable || cursorX + cellW > right || cursorY - cellH < bottom) {
        skipped.push(item.comp.getState_Designator());
        continue;
      }
      const targetX = cursorX + item.w / 2 + cfgGap / 2;
      const targetY = cursorY - item.h / 2 - cfgGap / 2;
      await eda.pcb_PrimitiveComponent.modify(item.id, {
        x: targetX + item.offsetX,
        y: targetY + item.offsetY,
        rotation: item.comp.getState_Rotation()
      });
      placed.push({ designator: item.comp.getState_Designator(), x: targetX, y: targetY });
      cursorX += cellW;
      rowHeight = Math.max(rowHeight, cellH);
    }
    return { placed, skipped, margin: cfgMargin, gap: cfgGap };
  }

  // Never hand a half-placed board to the router: tighten spacing step by step
  // and fall back to the built-in layout only if nothing fits.
  const configs = [
    [margin, gap],
    [Math.max(20, margin * 0.6), Math.max(20, gap * 0.5)],
    [10, 10]
  ];
  let best = null;
  for (const [cfgMargin, cfgGap] of configs) {
    const attempt = await pack(cfgMargin, cfgGap);
    if (!attempt.skipped.length) { best = attempt; break; }
    if (!best || attempt.skipped.length < best.skipped.length) best = attempt;
  }
  if (best && !best.skipped.length) {
    return {
      strategy: 'shelf',
      placed: best.placed.length,
      margin: best.margin,
      gap: best.gap,
      skipped: [],
      parts: best.placed
    };
  }
  try {
    const job = await eda.pcb_Document.startAutoLayout();
    return {
      strategy: 'shelf->auto',
      fallback: true,
      skipped: best ? best.skipped : [],
      ...(await waitJob(job.jobId, a.layoutBudgetMs || 180000))
    };
  } catch (e) {
    return {
      strategy: 'shelf',
      placed: best ? best.placed.length : 0,
      margin: best ? best.margin : margin,
      gap: best ? best.gap : gap,
      skipped: best ? best.skipped : ['all'],
      parts: best ? best.placed : [],
      fallbackError: String(e)
    };
  }
}

out.placement = null;

// Routing only acts on the active PCB document; re-open it so a stale tab
// cannot leave the job stuck in fan-out.
if (a.pcbUuid) {
  try {
    const tabId = await eda.dmt_EditorControl.openDocument(a.pcbUuid);
    out.docReady = tabId ? await eda.dmt_EditorControl.waitForDocumentReady(tabId, 30000) : false;
    out.tabId = tabId;
  } catch (e) { out.docError = String(e); }
}

out.placement = await placeComponents();

async function routeWith(optimization, engine) {
  const job = await eda.pcb_Document.startAutoRouting({
    optimization,
    existingPrimitiveMode: 'remove'
  });
  const result = { engine, optimization, jobId: job.jobId, ...(await waitJob(job.jobId, a.routeBudgetMs || 600000)) };
  const completed = !!result.status && result.status.state === 'completed';
  return { result, completed };
}

async function drcPassed() {
  try { return await eda.pcb_Drc.check(true, false, false); } catch (e) { out.drcError = String(e); return null; }
}

let routed = false;
try {
  const first = await routeWith(2, 'ultra-fast');
  out.route = first.result;
  out.jobId = first.result.jobId;
  routed = first.completed;
} catch (e) {
  out.route = { engine: 'ultra-fast', error: String(e) };
}

if (!routed) {
  try {
    out.routeFallback = await eda.pcb_Document.autoRouting();
    routed = true;
  } catch (e) { out.routeFallbackError = String(e); }
}

// The fast engine can cross keep-outs the router does not model (for example
// connector slots). Route once, check DRC, and retry with the completion-first
// engine before handing a violating board to the caller.
out.drcAfterRoute = await drcPassed();
if (out.drcAfterRoute === false) {
  try {
    await eda.pcb_Document.clearRouting();
    const retry = await routeWith(1, 'completion-first');
    out.routeRetry = retry.result;
    out.drcAfterRetry = await drcPassed();
  } catch (e) {
    out.routeRetryError = String(e);
  }
}

try { out.saved = await eda.pcb_Document.save(); } catch (e) { out.saveError = String(e); }
return out;
"""

PCB_EXPORT = r"""
const a = __CLI__.args;
const out = { exports: {} };
try { out.drc = await eda.pcb_Drc.checkDetailed({ includeGroups: false }); } catch (e) { out.drcError = String(e); }
try {
  const gerber = await eda.pcb_ManufactureData.getGerberFile(a.name + '_Gerber');
  out.exports.gerber = gerber
    ? await eda.sys_FileSystem.saveFileToFileSystem(a.projectDir + a.gerberFile, gerber)
    : false;
} catch (e) { out.gerberError = String(e); }
try {
  const pnp = await eda.pcb_ManufactureData.getPickAndPlaceFile(a.name + '_PnP', 'csv', 'mm');
  out.exports.pnp = pnp
    ? await eda.sys_FileSystem.saveFileToFileSystem(a.projectDir + a.pnpFile, pnp)
    : false;
} catch (e) { out.pnpError = String(e); }
try {
  const pdf = await eda.pcb_ManufactureData.getPdfFile(
    a.name + '_PCB',
    'merged',
    { displayAttributesAsMenu: true, showOutlineOnly: false }
  );
  out.exports.pdf = pdf
    ? await eda.sys_FileSystem.saveFileToFileSystem(a.projectDir + a.pdfFile, pdf)
    : false;
} catch (e) { out.pdfError = String(e); }
try {
  out.dfmAvailability = await eda.pcb_Dfm.getDfmAvailability();
} catch (e) { out.dfmAvailabilityError = String(e); }
if (out.dfmAvailability && out.dfmAvailability.available) {
  try { out.dfm = await eda.pcb_Dfm.checkDfm(); } catch (e) { out.dfmError = String(e); }
}
try {
  const step = await eda.pcb_ManufactureData.get3DFile(
    a.name + '_3D', 'step', ['Component Model'], 'Outfit', true
  );
  out.exports.step = step
    ? await eda.sys_FileSystem.saveFileToFileSystem(a.projectDir + a.stepFile, step)
    : false;
} catch (e) { out.stepError = String(e); }
return out;
"""

SET_NO_CONNECT = r"""
const a = __CLI__.args;
function unwrap(r, label) {
  if (r && r.ok === false) throw new Error(label + ': ' + JSON.stringify(r.error));
  return r && Object.prototype.hasOwnProperty.call(r, 'value') ? r.value : r;
}
const out = [];
for (const p of a.pins) {
  out.push(unwrap(await eda.sch_SourcePin.setNoConnect({
    projectId: a.projectId,
    schematicName: a.schematicName,
    pageName: a.pageName,
    primitiveId: p.primitiveId,
    pinId: p.pinId,
    noConnect: true
  }), 'no-connect ' + p.pinId));
}
return out;
"""

CHECK_DRC = r"""
const detailed = await eda.sch_Drc.check(true, false, true);
const list = Array.isArray(detailed) ? detailed : [];
const errors = list.filter(v => {
  const t = v && v.type;
  return t === 'fatalError' || t === 'error';
});
return {
  passed: await eda.sch_Drc.check(true, false, false),
  count: list.length,
  errorCount: errors.length,
  violations: list.slice(0, 100)
};
"""

FINALIZE = r"""
const a = __CLI__.args;
const out = { exports: {} };

out.persist = await eda.sch_SourceDocument.waitForPersistReady({
  projectId: a.projectId,
  timeoutMs: 30000
});
out.consistent = await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });

async function save(file, name) {
  if (!file) return false;
  return await eda.sys_FileSystem.saveFileToFileSystem(a.projectDir + name, file, undefined);
}

let netlist = null, bom = null, png = null;
try {
  netlist = await eda.sch_ManufactureData.getNetlistFile(a.netlistName, 'Protel2');
} catch (e) {
  out.exports.netlistError = String(e);
}
try {
  bom = await eda.sch_ManufactureData.getBomFile(a.bomName, 'csv');
} catch (e) {
  out.exports.bomError = String(e);
}
try {
  png = await eda.sch_ManufactureData.getPngFile(a.pngName, { width: 1600 });
} catch (e) {
  out.exports.pngError = String(e);
}

out.exports.netlist = await save(netlist, a.netlistFile);
out.exports.bom = await save(bom, a.bomFile);
out.exports.png = await save(png, a.pngFile);
out.exports.names = {
  netlist: netlist && netlist.name,
  bom: bom && bom.name,
  png: png && png.name
};
return out;
"""
