"""JavaScript snippets executed inside the JLCEDA Pro editor.

Every snippet is an async function body. Input is read from ``__CLI__.args``.
"""

from .js_geometry import SOURCE as GEOMETRY_SOURCE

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
  // Copper-layer count is a board decision, not a default: a four-layer stack
  // only exists if the caller asked for one. It has to run with the PCB document
  // open — called straight after createPcb() the editor just answers false.
  if (a.layers && Number(a.layers) > 2 && out.docReady) {
    try {
      out.layersSet = await eda.pcb_Layer.setTheNumberOfCopperLayers(Number(a.layers));
    } catch (e) { out.layersError = String(e); }
  }
  try { out.copperLayers = await eda.pcb_Layer.getTheNumberOfCopperLayers(); } catch (e) { out.layersReadError = String(e); }
  try { out.imported = await eda.pcb_Document.importChanges(a.schematicUuid, true); } catch (e) { out.importError = String(e); }
  try {
    const poly = eda.pcb_MathPolygon.createPolygon([
      0, 0, 'L', a.width, 0, a.width, a.height, 0, a.height, 0, 0
    ]);
    const outline = await eda.pcb_PrimitivePolyline.create('', 11, poly, 10, false);
    out.outline = outline ? outline.getState_PrimitiveId() : null;
  } catch (e) { out.outlineError = String(e); }
  try {
    // Mechanical mounting holes are free, non-plated pads.  They are not in
    // the schematic netlist, so they are added after importChanges.  Coordinates
    // are in mil and measured from the board origin, matching the outline above.
    out.mountingHoles = [];
    for (let i = 0; i < (a.mountingHoles || []).length; i++) {
      const h = a.mountingHoles[i];
      const pad = await eda.pcb_PrimitivePad.create(
        12, 'H' + (i + 1), h.x, h.y, 0,
        ['ELLIPSE', h.diameter, h.diameter], '',
        ['ROUND', h.diameter], 0, 0, 0, false, 0
      );
      if (pad) out.mountingHoles.push(pad.getState_PrimitiveId());
    }
    out.mountingHoleCount = out.mountingHoles.length;
  } catch (e) { out.mountingHoleError = String(e); }
  try { await eda.pcb_Document.zoomToBoardOutline(); } catch (e) { out.zoomError = String(e); }
  try { out.saved = await eda.pcb_Document.save(); } catch (e) { out.saveError = String(e); }
}
return out;
"""

PCB_PLACE = GEOMETRY_SOURCE + r"""
const a = __CLI__.args || {};
const target = a.placements || [];

async function bpBodyBox(comp) {
  const id = comp.getState_PrimitiveId();
  // The primitive bbox covers the drawn body, not just pad centres: a pad-only
  // box is zero-height on a 0603 whose pads report no width, and the geometry
  // check then (correctly) refuses the report.
  try {
    const box = await eda.pcb_Primitive.getPrimitivesBBox([id]);
    if (box && box.maxX > box.minX && box.maxY > box.minY) {
      return { minX: box.minX, maxX: box.maxX, minY: box.minY, maxY: box.maxY };
    }
  } catch (e) { /* fall back to pads below */ }
  const xs = [];
  const ys = [];
  try {
    const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id);
    for (const pad of pads || []) {
      const x = pad.getState_X();
      const y = pad.getState_Y();
      const w = Number(pad.getState_Width ? pad.getState_Width() : 0) || 0;
      const h = Number(pad.getState_Height ? pad.getState_Height() : 0) || 0;
      const half = Math.max(w, h) / 2;
      xs.push(x - half, x + half);
      ys.push(y - half, y + half);
    }
  } catch (e) { return null; }
  if (!xs.length) return null;
  return {
    minX: Math.min.apply(null, xs),
    maxX: Math.max.apply(null, xs),
    minY: Math.min.apply(null, ys),
    maxY: Math.max.apply(null, ys)
  };
}

async function bpIndex() {
  const map = new Map();
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  for (const comp of comps) {
    const designator = String(comp.getState_Designator() || '');
    if (designator) map.set(designator, comp);
  }
  return map;
}

const out = { placed: [], missing: [], body: [] };
let byRef = await bpIndex();
for (const req of target) {
  const ref = String(req.ref);
  const comp = byRef.get(ref);
  if (!comp) { out.missing.push(ref); continue; }
  const before = await bpBodyBox(comp);
  const originX = comp.getState_X();
  const originY = comp.getState_Y();
  const centerX = before ? (before.minX + before.maxX) / 2 : originX;
  const centerY = before ? (before.minY + before.maxY) / 2 : originY;
  await eda.pcb_PrimitiveComponent.modify(comp.getState_PrimitiveId(), {
    x: originX + (req.x - centerX),
    y: originY + (req.y - centerY),
    rotation: req.rotation
  });
  await new Promise((resolve) => setTimeout(resolve, 80));
  byRef = await bpIndex();
  const fresh = byRef.get(ref);
  const after = fresh ? await bpBodyBox(fresh) : null;
  const cx = after ? (after.minX + after.maxX) / 2 : null;
  const cy = after ? (after.minY + after.maxY) / 2 : null;
  out.placed.push({
    ref: ref,
    requested: { x: req.x, y: req.y },
    center: cx === null ? null : { x: cx, y: cy },
    deviation: cx === null ? null : { x: cx - req.x, y: cy - req.y },
    rotation: fresh ? fresh.getState_Rotation() : null
  });
}
for (const [ref, comp] of byRef) {
  const box = await bpBodyBox(comp);
  if (box) {
    out.body.push({
      designator: ref,
      minX: box.minX,
      maxX: box.maxX,
      minY: box.minY,
      maxY: box.maxY
    });
  }
}
return out;
"""

PCB_AUTO = GEOMETRY_SOURCE + r"""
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

// Deterministic shelf placement: pack components by their full body + pad
// extent inside the board outline instead of trusting the built-in auto layout.
async function fullBBox(comp) {
  // Pad-only boxes miss the body/silk/courtyard, which lets two parts look
  // "non-overlapping" while their packages visibly collide. The primitive bbox
  // covers the component's own drawing as well.
  try {
    const id = comp.getState_PrimitiveId();
    const box = await eda.pcb_Primitive.getPrimitivesBBox([id]);
    if (box) return { minX: box.minX, maxX: box.maxX, minY: box.minY, maxY: box.maxY };
  } catch (e) { /* fall back to pads below */ }
  return null;
}

async function measure(comps) {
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
          const x = pad.getState_X();
          const y = pad.getState_Y();
          // Pad origin is the centre; copper extends beyond it. Without the
          // half-size a part "inside the outline" can still touch the edge and
          // fail Safe Spacing, so grow the box by the pad radius.
          let half = 0;
          try {
            const pw = Number(pad.getState_Width ? pad.getState_Width() : 0) || 0;
            const ph = Number(pad.getState_Height ? pad.getState_Height() : 0) || 0;
            half = Math.max(pw, ph) / 2;
          } catch (e) { half = 0; }
          xs.push(x - half, x + half);
          ys.push(y - half, y + half);
        }
        bbox = {
          minX: Math.min.apply(null, xs),
          maxX: Math.max.apply(null, xs),
          minY: Math.min.apply(null, ys),
          maxY: Math.max.apply(null, ys)
        };
      }
    } catch (e) { bbox = null; }
    bbox = unionBox(bbox, await fullBBox(comp));
    const w = bbox ? Math.max(60, bbox.maxX - bbox.minX) : 200;
    const h = bbox ? Math.max(60, bbox.maxY - bbox.minY) : 200;
    // A Type-C receptacle or a battery holder has a cavity the pad envelope
    // cannot see; a 2.54 header or a tactile switch does not.  Prefer the
    // footprint/device name, allow a spec override, and fall back to designator.
    const designator = String(comp.getState_Designator() || '');
    // getState_Footprint() returns {name, uuid, libraryUuid}, not a string;
    // String(obj) would be "[object Object]" and silently classify nothing.
    let footprint = '';
    let deviceName = '';
    try {
      const fp = comp.getState_Footprint();
      footprint = fp && typeof fp === 'object' ? String(fp.name || '') : String(fp || '');
    } catch (e) { footprint = ''; }
    try { deviceName = String(comp.getState_Name() || ''); } catch (e) { deviceName = ''; }
    const label = (footprint + ' ' + deviceName).trim();
    const overrides = a.connectorKinds || {};
    const kind = overrides[designator] || bpConnectorKind(designator, footprint, deviceName);
    const isConnector = kind !== 'part';
    const pad = bpConnectorPad(kind, a);
    // Keep origin->pad-center offset so a re-placement can be computed from the
    // live origin without re-measuring the footprint after every move.
    const originX = comp.getState_X();
    const originY = comp.getState_Y();
    const centerX = bbox ? (bbox.minX + bbox.maxX) / 2 : originX;
    const centerY = bbox ? (bbox.minY + bbox.maxY) / 2 : originY;
    items.push({
      id,
      comp,
      designator,
      footprint,
      device: deviceName,
      label,
      connectorKind: kind,
      w: w + pad,
      h: h + pad,
      bbox,
      // The as-imported box. The recommendation must not depend on where the
      // optimiser happened to drag a part: a rotation can change the union of
      // pads/text by hundreds of mils, which made the same spec recommend 1900
      // in one run and 2500 in another.
      bbox0: bbox ? { minX: bbox.minX, maxX: bbox.maxX, minY: bbox.minY, maxY: bbox.maxY } : null,
      connector: isConnector,
      offsetX: originX - centerX,
      offsetY: originY - centerY,
      originX,
      originY,
      measurable: !!bbox
    });
  }
  return items;
}

async function liveBoxes(comps) {
  const map = new Map();
  for (const comp of comps) {
    const id = comp.getState_PrimitiveId();
    let bbox = await fullBBox(comp);
    if (!bbox) {
      try {
        const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id);
        if (pads && pads.length) {
          const xs = [];
          const ys = [];
          for (const pad of pads) {
            const x = pad.getState_X();
            const y = pad.getState_Y();
            let half = 0;
            try {
              const pw = Number(pad.getState_Width ? pad.getState_Width() : 0) || 0;
              const ph = Number(pad.getState_Height ? pad.getState_Height() : 0) || 0;
              half = Math.max(pw, ph) / 2;
            } catch (e) { half = 0; }
            xs.push(x - half, x + half);
            ys.push(y - half, y + half);
          }
          bbox = {
            minX: Math.min.apply(null, xs),
            maxX: Math.max.apply(null, xs),
            minY: Math.min.apply(null, ys),
            maxY: Math.max.apply(null, ys)
          };
        }
      } catch (e) { bbox = null; }
    }
    map.set(id, bbox);
  }
  return map;
}

async function auditBodies() {
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  if (!comps || !comps.length) return { parts: [], overlaps: 0, outside: 0, missing: 0 };
  const boxes = await liveBoxes(comps);
  const parts = [];
  for (const comp of comps) {
    const box = boxes.get(comp.getState_PrimitiveId());
    if (!box) continue;
    parts.push({
      designator: String(comp.getState_Designator() || ''),
      minX: Math.round(box.minX * 100) / 100,
      maxX: Math.round(box.maxX * 100) / 100,
      minY: Math.round(box.minY * 100) / 100,
      maxY: Math.round(box.maxY * 100) / 100
    });
  }
  // missing counts components for which liveBoxes could not produce a real
  // two-dimensional box.  A dropped part must fail the completeness check;
  // otherwise all() over the remaining boxes is a false green.
  return bpAuditParts(parts, Number(a.boardWidth || 0), Number(a.boardHeight || 0), comps.length);
}

async function autocorrectPlacement() {
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  if (!comps || !comps.length) return { strategy: 'autocorrect', moved: [], iterations: 0 };
  const items = await measure(comps);
  for (const item of items) {
    if (!item.bbox) {
      item.bbox = {
        minX: item.comp.getState_X() - 100,
        maxX: item.comp.getState_X() + 100,
        minY: item.comp.getState_Y() - 100,
        maxY: item.comp.getState_Y() + 100
      };
    }
  }

  // Calibrate the sign of PCB_PrimitiveComponent.modify against measured pad
  // motion. On some boards/imports the y axis grows the other way, and nudging
  // in the wrong direction silently pins footprints to the outline edge.
  let signX = 1;
  let signY = 1;
  const probe = items.find((item) => item.measurable);
  if (probe) {
    const originX = probe.comp.getState_X();
    const originY = probe.comp.getState_Y();
    const before = await liveBoxes(comps);
    const b0 = before.get(probe.id);
    try {
      await eda.pcb_PrimitiveComponent.modify(probe.id, { x: originX + 100, y: originY + 100, rotation: probe.comp.getState_Rotation() });
      const after = await liveBoxes(await eda.pcb_PrimitiveComponent.getAll());
      const b1 = after.get(probe.id);
      if (b0 && b1) {
        signX = bpAxisSign(100, b1.minX - b0.minX);
        signY = bpAxisSign(100, b1.minY - b0.minY);
      }
    } catch (e) { /* keep default sign */ }
    await eda.pcb_PrimitiveComponent.modify(probe.id, { x: originX, y: originY, rotation: probe.comp.getState_Rotation() });
    if (b0) probe.bbox = { minX: b0.minX, maxX: b0.maxX, minY: b0.minY, maxY: b0.maxY };
    probe.originX = originX;
    probe.originY = originY;
  }

  const boardW = a.boardWidth || 0;
  const boardH = a.boardHeight || 0;
  const edge = a.containMargin || 150;
  const clearance = a.overlapClearance || 30;
  const maxIterations = Math.min(40, a.autocorrectIterations || 24);
  const moves = [];
  let iterations = 0;
  let unresolved = 0;
  const oversize = [];
  for (const item of items) {
    // A battery holder or long connector can be wider than the board itself;
    // pushing it "inside" is impossible, so surface it instead of pretending.
    if ((item.bbox.maxX - item.bbox.minX) + 2 * edge > boardW ||
        (item.bbox.maxY - item.bbox.minY) + 2 * edge > boardH) {
      item.oversize = true;
      oversize.push(item.designator);
    }
  }

  let boardAdvice = null;
  {
    // Recommendation input is the as-imported geometry, not the optimised one:
    // otherwise the same spec can recommend a different board just because the
    // repair pass rotated a part. Pure math lives in bpPlanAdvice so Node can
    // pin it; this block only supplies the boxes and the connector reserve.
    const adviceBoxes = items
      .map((item) => (item.bbox0 ? Object.assign({ designator: item.designator }, item.bbox0) : null))
      .filter((box) => !!box);
    const kinds = items.map((item) => item.connectorKind || 'part');
    const hasCavity = kinds.indexOf('slot') >= 0 || kinds.indexOf('unknown') >= 0;
    const reserve = bpConnectorReserve(kinds, a);
    const plan = bpPlanAdvice(adviceBoxes, boardW, boardH, {
      edge: edge,
      areaGrowth: 1.25,
      areaPad: 60,
      hasCavity: hasCavity,
      reserveWidth: reserve.width,
      reserveHeight: reserve.height
    });
    if (plan) {
      const kindMap = {};
      const labelMap = {};
      items.forEach((item) => {
        if (!item.connector) return;
        kindMap[item.designator] = item.connectorKind;
        labelMap[item.designator] = String(item.label || '').slice(0, 160);
      });
      boardAdvice = {
        reason: plan.reason,
        min_width: plan.min_width,
        min_height: plan.min_height,
        base_width: plan.base_width,
        base_height: plan.base_height,
        connector_reserve: hasCavity || reserve.height > 0
          ? { width: plan.reserve_width, height: plan.reserve_height, driver: reserve.driver }
          : null,
        connector_kinds: kindMap,
        connector_labels: labelMap,
        oversize: plan.oversize,
        needed_area: plan.needed_area,
        usable_area: plan.usable_area,
        current_width: boardW,
        current_height: boardH,
        basis: 'as_imported_body_box',
        note: '按导入时的器件本体 + 焊盘完整包围盒 + 1.25 倍面积计算（不随优化后的摆放变化）；连接器按封装分类留余量：槽区件（Type-C/USB/DC 座/电池座/卡座）700、排针/按键 100、认不出封装的连接器维持 700 并在 connector_labels 里给出原始封装，可在 mechanical.connector_kinds 覆盖；仍建议先小批量试跑确认'
      };
    }
  }

  async function shift(item, dx, dy) {
    if (!dx && !dy) return;
    // The component handle keeps its pre-move state, so accumulate the origin
    // ourselves; reading getState_X() again would undo every earlier nudge.
    item.originX += dx;
    item.originY += dy;
    await eda.pcb_PrimitiveComponent.modify(item.id, {
      x: bpModifyCoordinate(item.originX, dx, signX),
      y: bpModifyCoordinate(item.originY, dy, signY),
      rotation: item.comp.getState_Rotation()
    });
    item.bbox.minX += dx;
    item.bbox.maxX += dx;
    item.bbox.minY += dy;
    item.bbox.maxY += dy;
    moves.push({ designator: item.designator, dx: Math.round(dx * 100) / 100, dy: Math.round(dy * 100) / 100 });
  }

  for (iterations = 1; iterations <= maxIterations; iterations++) {
    let changed = false;

    // 1. Pull every footprint back inside the outline.
    for (const item of items) {
      if (item.oversize) continue;
      let dx = 0;
      let dy = 0;
      if (item.bbox.minX < edge) dx = edge - item.bbox.minX;
      if (item.bbox.maxX + dx > boardW - edge) dx = boardW - edge - item.bbox.maxX;
      if (item.bbox.minY < edge) dy = edge - item.bbox.minY;
      if (item.bbox.maxY + dy > boardH - edge) dy = boardH - edge - item.bbox.maxY;
      if (dx || dy) {
        await shift(item, dx, dy);
        changed = true;
      }
    }

    // 2. Separate overlapping footprints along the cheaper axis.
    for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        const p = items[i];
        const q = items[j];
        if (p.oversize || q.oversize) continue;
        const overlapX = Math.min(p.bbox.maxX + clearance, q.bbox.maxX + clearance) - Math.max(p.bbox.minX - clearance, q.bbox.minX - clearance);
        const overlapY = Math.min(p.bbox.maxY + clearance, q.bbox.maxY + clearance) - Math.max(p.bbox.minY - clearance, q.bbox.minY - clearance);
        if (overlapX <= 0 || overlapY <= 0) continue;
        const push = Math.min(overlapX, overlapY) / 2 + 4;
        if (overlapX <= overlapY) {
          const dir = (p.bbox.minX + p.bbox.maxX) <= (q.bbox.minX + q.bbox.maxX) ? -1 : 1;
          await shift(p, dir * push, 0);
          await shift(q, -dir * push, 0);
        } else {
          const dir = (p.bbox.minY + p.bbox.maxY) <= (q.bbox.minY + q.bbox.maxY) ? -1 : 1;
          await shift(p, 0, dir * push);
          await shift(q, 0, -dir * push);
        }
        changed = true;
      }
    }

    // 3. Final containment after separation.
    for (const item of items) {
      if (item.oversize) continue;
      let dx = 0;
      let dy = 0;
      if (item.bbox.minX < edge) dx = edge - item.bbox.minX;
      if (item.bbox.maxX + dx > boardW - edge) dx = boardW - edge - item.bbox.maxX;
      if (item.bbox.minY < edge) dy = edge - item.bbox.minY;
      if (item.bbox.maxY + dy > boardH - edge) dy = boardH - edge - item.bbox.maxY;
      if (dx || dy) await shift(item, dx, dy);
    }

    if (!changed) break;
  }

  function span(list) {    if (!list.length) return { width: 0, height: 0 };
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    for (const item of list) {
      minX = Math.min(minX, item.bbox.minX);
      minY = Math.min(minY, item.bbox.minY);
      maxX = Math.max(maxX, item.bbox.maxX);
      maxY = Math.max(maxY, item.bbox.maxY);
    }
    return { width: Math.round(maxX - minX), height: Math.round(maxY - minY) };
  }

  // Component-centre HPWL is a cheap wire-length proxy: it ignores pin offsets
  // and routing detours but moves monotonically with them, so it is fair for
  // before/after comparisons of placement changes.
  function estimateHpwl(list) {
    const byRef = new Map();
    for (const item of list) byRef.set(item.designator, item);
    let total = 0;
    for (const net of (Array.isArray(a.nets) ? a.nets : [])) {
      const points = [];
      for (const pin of (net.pins || [])) {
        const item = byRef.get(String(pin).split('.')[0]);
        if (!item) continue;
        points.push([
          (item.bbox.minX + item.bbox.maxX) / 2,
          (item.bbox.minY + item.bbox.maxY) / 2
        ]);
      }
      if (points.length < 2) continue;
      let minX = Infinity;
      let maxX = -Infinity;
      let minY = Infinity;
      let maxY = -Infinity;
      for (const [x, y] of points) {
        minX = Math.min(minX, x);
        maxX = Math.max(maxX, x);
        minY = Math.min(minY, y);
        maxY = Math.max(maxY, y);
      }
      total += (maxX - minX) + (maxY - minY);
    }
    return Math.round(total);
  }

  function boxFits(item, dx, dy) {
    if (item.oversize) return false;
    const minX = item.bbox.minX + dx;
    const maxX = item.bbox.maxX + dx;
    const minY = item.bbox.minY + dy;
    const maxY = item.bbox.maxY + dy;
    if (minX < edge || minY < edge || maxX > boardW - edge || maxY > boardH - edge) return false;
    for (const other of items) {
      if (other === item) continue;
      const overlapX = Math.min(maxX, other.bbox.maxX) - Math.max(minX, other.bbox.minX);
      const overlapY = Math.min(maxY, other.bbox.maxY) - Math.max(minY, other.bbox.minY);
      if (overlapX > 0 && overlapY > 0) return false;
    }
    return true;
  }

  function overlapsBox(box, other) {
    const overlapX = Math.min(box.maxX, other.bbox.maxX) - Math.max(box.minX, other.bbox.minX);
    const overlapY = Math.min(box.maxY, other.bbox.maxY) - Math.max(box.minY, other.bbox.minY);
    return overlapX > 0 && overlapY > 0;
  }

  // A DRC fix on a crowded board often has no legal single step: the part is
  // boxed in by neighbours. Temporarily shift up to two blockers sideways, take
  // the move, and roll the blockers back if it still does not fit.
  async function tryMoveWithEscort(item, dx, dy) {
    if (item.oversize || (!dx && !dy)) return false;
    if (boxFits(item, dx, dy)) {
      await shift(item, dx, dy);
      return true;
    }
    const target = {
      minX: item.bbox.minX + dx,
      maxX: item.bbox.maxX + dx,
      minY: item.bbox.minY + dy,
      maxY: item.bbox.maxY + dy
    };
    const pad = 80;
    const near = {
      minX: target.minX - pad,
      maxX: target.maxX + pad,
      minY: target.minY - pad,
      maxY: target.maxY + pad
    };
    const blockers = items
      .filter((other) => other !== item && !other.oversize && overlapsBox(near, other))
      .slice(0, 2);
    if (!blockers.length) return false;

    const horizontal = Math.abs(dx) >= Math.abs(dy);
    const itemCx = (item.bbox.minX + item.bbox.maxX) / 2;
    const itemCy = (item.bbox.minY + item.bbox.maxY) / 2;
    const undone = [];
    for (const blocker of blockers) {
      const bcx = (blocker.bbox.minX + blocker.bbox.maxX) / 2;
      const bcy = (blocker.bbox.minY + blocker.bbox.maxY) / 2;
      const step = horizontal
        ? Math.max(60, blocker.bbox.maxY - blocker.bbox.minY)
        : Math.max(60, blocker.bbox.maxX - blocker.bbox.minX);
      const sx = horizontal ? 0 : (bcx >= itemCx ? 1 : -1) * step;
      const sy = horizontal ? (bcy >= itemCy ? 1 : -1) * step : 0;
      if (boxFits(blocker, sx, sy)) {
        await shift(blocker, sx, sy);
        undone.push([blocker, -sx, -sy]);
      }
    }
    if (boxFits(item, dx, dy)) {
      await shift(item, dx, dy);
      escortMoves += undone.length;
      return true;
    }
    for (const [blocker, sx, sy] of undone) await shift(blocker, sx, sy);
    return false;
  }

  // Last resort for a part that is wedged between neighbours: scan the board
  // for the nearest free slot and relocate it there. This trades wire length
  // for legality, which is the right call when DRC is otherwise stuck.
  async function relocate(item) {
    if (item.oversize) return false;
    const candidates = bpRelocateCandidates(item.bbox, boardW, boardH, edge, 200, 200);
    for (const [dx, dy] of candidates) {
      if (dx === 0 && dy === 0) continue;
      if (boxFits(item, dx, dy)) {
        await shift(item, dx, dy);
        relocationMoves += 1;
        return true;
      }
    }
    return false;
  }

  // Compaction: the separation pass only pushes parts apart, so a dirty import
  // can end up spread thin across the whole board. Pull large parts toward the
  // centre in small steps, accepting only moves that keep every box legal.
  const spanBefore = span(items);
  const hpwlBefore = estimateHpwl(items);
  let compactMoves = 0;
  let escortMoves = 0;
  let relocationMoves = 0;
  if (a.autocorrectCompact !== false && items.length > 1) {
    const step = Math.max(10, a.compactStep || 40);
    const maxRounds = Math.min(8, a.compactRounds || 3);
    const order = items.slice().sort((p, q) =>
      (q.bbox.maxX - q.bbox.minX) * (q.bbox.maxY - q.bbox.minY) -
      (p.bbox.maxX - p.bbox.minX) * (p.bbox.maxY - p.bbox.minY));
    const cx = boardW / 2;
    const cy = boardH / 2;
    for (let round = 0; round < maxRounds; round++) {
      let moved = false;
      for (const item of order) {
        const deltaX = (item.bbox.minX + item.bbox.maxX) / 2 - cx;
        const deltaY = (item.bbox.minY + item.bbox.maxY) / 2 - cy;
        const dirX = deltaX > 0 ? -1 : 1;
        const dirY = deltaY > 0 ? -1 : 1;
        const axes = Math.abs(deltaX) >= Math.abs(deltaY)
          ? [[dirX * step, 0], [0, dirY * step]]
          : [[0, dirY * step], [dirX * step, 0]];
        for (const [dx, dy] of axes) {
          if (!dx && !dy) continue;
          if (boxFits(item, dx, dy)) {
            await shift(item, dx, dy);
            compactMoves += 1;
            moved = true;
            break;
          }
        }
      }
      if (!moved) break;
    }
  }
  const spanAfter = span(items);
  // If the whole cluster still sits in one corner, centring it is a rigid
  // translation: it cannot create an overlap, and every part keeps its
  // orientation. Do this only when no connector is present, because a
  // connector may be intentionally pinned to an edge (USB, battery holder).
  let centerShift = null;
  if (a.autocorrectCenter !== false && items.length > 1 && !items.some((item) => item.connector)) {
    const minX = Math.min.apply(null, items.map((item) => item.bbox.minX));
    const maxX = Math.max.apply(null, items.map((item) => item.bbox.maxX));
    const minY = Math.min.apply(null, items.map((item) => item.bbox.minY));
    const maxY = Math.max.apply(null, items.map((item) => item.bbox.maxY));
    const dx = boardW / 2 - (minX + maxX) / 2;
    const dy = boardH / 2 - (minY + maxY) / 2;
    const inside = items.every((item) =>
      item.bbox.minX + dx >= edge && item.bbox.maxX + dx <= boardW - edge &&
      item.bbox.minY + dy >= edge && item.bbox.maxY + dy <= boardH - edge
    );
    if (inside && (Math.abs(dx) > 1 || Math.abs(dy) > 1)) {
      for (const item of items) await shift(item, dx, dy);
      centerShift = { dx: Math.round(dx * 100) / 100, dy: Math.round(dy * 100) / 100 };
    }
  }
  const hpwlCompact = estimateHpwl(items);
  await clearResidualOverlaps(3);

  // 4. DRC-guided spacing: even the body + pad box cannot see copper size or slot
  // regions, so let the checker name the actual offenders and nudge them apart.
  const padOwners = new Map();
  for (const item of items) {
    // A slot or hole often reports the owning footprint itself, so map both the
    // component id and every pad id back to the same item.
    padOwners.set(item.id, item);
    try {
      const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(item.id);
      for (const pad of pads || []) {
        const pid = pad.getState_PrimitiveId ? pad.getState_PrimitiveId() : null;
        if (pid) padOwners.set(pid, item);
      }
    } catch (e) { /* no pad list for this footprint */ }
  }

  let drcPasses = 0;
  let drcStart = null;
  let drcEnd = null;
  const maxDrcPasses = Math.min(5, a.drcRepairPasses || 3);

  async function pushAway(a, b, amount) {
    const vector = bpPushVector(a.bbox, b.bbox, amount);
    let acted = false;
    if (await tryMoveWithEscort(a, vector.aDx, vector.aDy)) acted = true;
    if (await tryMoveWithEscort(b, vector.bDx, vector.bDy)) acted = true;
    return acted;
  }

  // The separation pass is intentionally cheap and can leave a residual
  // overlap when one side is pinned to the board edge (e.g. a Type-C slot and
  // a battery holder).  Try legal pushes first, then relocate the smaller part;
  // never leave an overlap and call it complete.
  async function clearResidualOverlaps(maxPasses) {
    for (let pass = 0; pass < maxPasses; pass++) {
      let acted = 0;
      for (let i = 0; i < items.length; i++) {
        for (let j = i + 1; j < items.length; j++) {
          const p = items[i];
          const q = items[j];
          if (p.oversize || q.oversize) continue;
          if (bpBoxOverlap(p.bbox, q.bbox)) {
            if (await pushAway(p, q, 50)) acted += 1;
            else {
              const target = bpPickRelocateTarget(p, q);
              if (await relocate(target)) acted += 1;
            }
          }
        }
      }
      if (!acted) break;
    }
  }

  function nearestOwners(pos, count) {
    return items
      .slice()
      .sort((p, q) => bpRectDistance(p.bbox, pos.x, pos.y) - bpRectDistance(q.bbox, pos.x, pos.y))
      .slice(0, count);
  }

  for (let pass = 0; pass < maxDrcPasses; pass++) {
    let report = null;
    try {
      report = await eda.pcb_Drc.checkDetailed({ includeGroups: false });
    } catch (e) { break; }
    const violations = (report && report.violations) || [];
    const spacing = violations.filter((v) => v.errorType === 'Safe Spacing');
    if (pass === 0) drcStart = spacing.length;
    drcEnd = spacing.length;
    if (!spacing.length) break;

    let acted = 0;
    for (const v of spacing) {
      const pos = v.position || { x: 0, y: 0 };
      let aItem = padOwners.get(v.obj1);
      let bItem = padOwners.get(v.obj2);
      if (!aItem && !bItem) {
        const near = nearestOwners(pos, 2);
        aItem = near[0];
        bItem = near[1];
      }
      const outline = v.obj1Type === 'Board Outline' || v.obj2Type === 'Board Outline';

      if (outline) {
        const target = v.obj1Type === 'Board Outline' ? (bItem || aItem) : (aItem || bItem);
        if (!target || target.oversize) continue;
        // Position sits on the edge that is too close; move along the normal.
        const nudge = bpOutlineNudge(pos, boardW, boardH, edge);
        if ((nudge.dx || nudge.dy) && (await tryMoveWithEscort(target, nudge.dx, nudge.dy))) acted += 1;
        continue;
      }
      if (aItem && bItem && aItem !== bItem) {
        if (await pushAway(aItem, bItem, 50)) { acted += 1; continue; }
        // Neither side can move in place: relocate the smaller part.
        const smaller = bpPickSmaller(aItem, bItem);
        if (await relocate(smaller)) acted += 1;
        continue;
      }
      // Both objects point at the same footprint (pad vs its own hole/slot):
      // moving the part cannot separate them, so do not burn passes on it.
      if (aItem && bItem) continue;
      // A single owned pad against an unowned primitive (slot, hole, track).
      const owner = aItem || bItem;
      if (owner && !owner.oversize) {
        const cx = (owner.bbox.minX + owner.bbox.maxX) / 2;
        const cy = (owner.bbox.minY + owner.bbox.maxY) / 2;
        const horizontal = Math.abs(cx - pos.x) >= Math.abs(cy - pos.y);
        const dx = horizontal ? (cx >= pos.x ? 60 : -60) : 0;
        const dy = horizontal ? 0 : (cy >= pos.y ? 60 : -60);
        if ((dx || dy) && (await tryMoveWithEscort(owner, dx, dy))) acted += 1;
      }
    }
    if (!acted) break;
    drcPasses += 1;
  }

  // Final spacing count after the last nudge, so the report matches reality.
  let drcUnresolved = [];
  if (drcStart !== null) {
    try {
      const finalReport = await eda.pcb_Drc.checkDetailed({ includeGroups: false });
      const spacing = ((finalReport && finalReport.violations) || [])
        .filter((v) => v.errorType === 'Safe Spacing');
      drcEnd = spacing.length;
      drcUnresolved = spacing.slice(0, 8).map((v) => {
        const ownerA = padOwners.get(v.obj1);
        const ownerB = padOwners.get(v.obj2);
        return {
          a: v.obj1Type,
          b: v.obj2Type,
          same_footprint: !!(ownerA && ownerB && ownerA === ownerB)
        };
      });
    } catch (e) { /* keep the previous count */ }
  }

  // Trust the silicon, not the bookkeeping: re-read pad positions after the
  // final nudge so the reported geometry is what DRC will actually see.
  function auditVerified(map) {
    let unresolved = 0;
    let outside = 0;
    const list = [];
    for (const item of items) {
      const real = map.get(item.id);
      if (!real) continue;
      const box = { minX: real.minX, maxX: real.maxX, minY: real.minY, maxY: real.maxY };
      list.push({ designator: item.designator, bbox: box });
      if (box.minX < 0 || box.minY < 0 || box.maxX > boardW || box.maxY > boardH) outside += 1;
    }
    for (let i = 0; i < list.length; i++) {
      for (let j = i + 1; j < list.length; j++) {
        if (bpBoxOverlap(list[i].bbox, list[j].bbox)) unresolved += 1;
      }
    }
    return { boxes: list, unresolved, outside };
  }

  let verified = await liveBoxes(await eda.pcb_PrimitiveComponent.getAll());
  let verifiedAudit = auditVerified(verified);
  // Internal boxes are updated incrementally; the live primitive box can differ
  // after a rotation or a footprint with a shield. If the authoritative read
  // still sees a collision, sync that truth back and run the same legal-move
  // repair again instead of reporting a false pass.
  for (let extra = 0; extra < 2 && verifiedAudit.unresolved > 0; extra++) {
    for (const item of items) {
      const real = verified.get(item.id);
      if (!real) continue;
      item.bbox.minX = real.minX;
      item.bbox.maxX = real.maxX;
      item.bbox.minY = real.minY;
      item.bbox.maxY = real.maxY;
    }
    await clearResidualOverlaps(3);
    verified = await liveBoxes(await eda.pcb_PrimitiveComponent.getAll());
    verifiedAudit = auditVerified(verified);
  }
  const boxes = verifiedAudit.boxes;
  const unresolvedVerified = verifiedAudit.unresolved;
  const outsideVerified = verifiedAudit.outside;
  const hpwlEnd = estimateHpwl(items);

  return {
    strategy: 'autocorrect',
    moved: moves.length,
    parts: boxes.map((entry) => ({
      designator: entry.designator,
      minX: Math.round(entry.bbox.minX * 100) / 100,
      maxX: Math.round(entry.bbox.maxX * 100) / 100,
      minY: Math.round(entry.bbox.minY * 100) / 100,
      maxY: Math.round(entry.bbox.maxY * 100) / 100
    })),
    iterations: iterations - 1,
    compact_moves: compactMoves,
    hpwl_before: hpwlBefore,
    hpwl_after_compact: hpwlCompact,
    hpwl_after: hpwlEnd,
    hpwl_delta_pct: hpwlBefore
      ? Math.round(((hpwlEnd - hpwlBefore) / hpwlBefore) * 1000) / 10
      : 0,
    escort_moves: escortMoves,
    relocation_moves: relocationMoves,
    span_before: spanBefore,
    span_after: spanAfter,
    center_shift: centerShift,
    drc_passes: drcPasses,
    drc_spacing_before: drcStart,
    drc_spacing_after: drcEnd,
    drc_unresolved: drcUnresolved,
    oversize,
    board_advice: boardAdvice,
    remaining_overlaps: unresolvedVerified,
    outside_board: outsideVerified,
    axis_sign: { x: signX, y: signY },
    edge_clearance: edge,
    moves: moves.slice(0, 60)
  };
}

async function placeComponents() {
  if (!a.placement || a.placement === 'none') return null;
  if (a.placement === 'auto') {
    const job = await eda.pcb_Document.startAutoLayout();
    const result = await waitJob(job.jobId, a.layoutBudgetMs || 180000);
    const body = await auditBodies();
    return { strategy: 'auto', ...result, body };
  }
  if (a.placement === 'autocorrect') {
    return await autocorrectPlacement();
  }
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  if (!comps || !comps.length) return { strategy: 'shelf', placed: 0, skipped: ['no components'] };

  const margin = a.boardMargin || 100;
  const gap = a.boardGap || 150;

  const items = await measure(comps);

  // Connectivity-aware order: pack parts that share nets next to each other so
  // the router has short runs instead of a purely geometric shelf.
  const adjacency = new Map();
  for (const item of items) adjacency.set(item.designator, new Set());
  for (const net of (Array.isArray(a.nets) ? a.nets : [])) {
    const refs = (net.pins || [])
      .map((pin) => String(pin).split('.')[0])
      .filter((ref) => adjacency.has(ref));
    for (const from of refs) {
      for (const to of refs) {
        if (from !== to) adjacency.get(from).add(to);
      }
    }
  }
  const degree = (item) => adjacency.get(item.designator).size;
  const ordered = [];
  const visited = new Set();
  const seeds = [...items].sort(
    (p, q) => degree(q) - degree(p) || q.h - p.h ||
      p.designator.localeCompare(q.designator)
  );
  for (const seed of seeds) {
    if (visited.has(seed.designator)) continue;
    const queue = [seed];
    visited.add(seed.designator);
    while (queue.length) {
      const current = queue.shift();
      ordered.push(current);
      const neighbours = items
        .filter((item) => adjacency.get(current.designator).has(item.designator))
        .sort((p, q) => degree(q) - degree(p) || q.h - p.h);
      for (const neighbour of neighbours) {
        if (visited.has(neighbour.designator)) continue;
        visited.add(neighbour.designator);
        queue.push(neighbour);
      }
    }
  }

  function planPack(order, cfgMargin, cfgGap) {
    return bpPlanPack(order, a.boardWidth || 0, a.boardHeight || 0, cfgMargin, cfgGap);
  }

  // Half-perimeter estimate of the net length a placement implies. It is only
  // used to choose between candidate orders before routing.
  const netRefs = (Array.isArray(a.nets) ? a.nets : [])
    .map((net) => (net.pins || []).map((pin) => String(pin).split('.')[0]))
    .filter((refs) => refs.length >= 2);

  function estimateLength(plan) {
    return bpEstimateLength(plan.placed, netRefs);
  }

  const tallFirst = [...items].sort((p, q) =>
    (q.connector ? 1 : 0) - (p.connector ? 1 : 0) ||
    q.h - p.h ||
    p.designator.localeCompare(q.designator)
  );
  const orders = [
    { name: 'connectivity', items: ordered },
    { name: 'height', items: tallFirst }
  ];

  // Never hand a half-placed board to the router: tighten spacing step by step
  // and keep the candidate order with the shortest estimated net length.
  const configs = [
    [margin, gap],
    [Math.max(20, margin * 0.6), Math.max(20, gap * 0.5)],
    [10, 10]
  ];
  let best = null;
  const alternatives = {};
  for (const order of orders) {
    let fitting = null;
    let loosest = null;
    for (const [cfgMargin, cfgGap] of configs) {
      const attempt = planPack(order.items, cfgMargin, cfgGap);
      if (!loosest || attempt.skipped.length < loosest.skipped.length) loosest = attempt;
      if (!attempt.skipped.length) { fitting = attempt; break; }
    }
    if (!fitting) continue;
    const estimate = estimateLength(fitting);
    alternatives[order.name] = estimate;
    if (!best || estimate < best.estimate) {
      best = { ...fitting, estimate, order: order.name, items: order.items };
    }
  }
  if (!best) {
    // No order fits at the tightest spacing; keep the least-bad plan for the
    // fallback record and let the built-in layout take over.
    best = { ...planPack(tallFirst, 10, 10), estimate: null, order: 'height', items: tallFirst };
  }
  if (!best.skipped.length) {
    const byRef = new Map(best.items.map((item) => [item.designator, item]));
    for (const part of best.placed) {
      const item = byRef.get(part.designator);
      await eda.pcb_PrimitiveComponent.modify(item.id, {
        x: part.x + item.offsetX,
        y: part.y + item.offsetY,
        rotation: item.comp.getState_Rotation()
      });
    }
    return {
      strategy: 'shelf',
      placed: best.placed.length,
      margin: best.margin,
      gap: best.gap,
      skipped: [],
      order: best.order,
      order_refs: best.items.map((item) => item.designator),
      estimated_length: best.estimate,
      alternatives,
      parts: best.placed,
      body: await auditBodies()
    };
  }
  try {
    const job = await eda.pcb_Document.startAutoLayout();
    const result = await waitJob(job.jobId, a.layoutBudgetMs || 180000);
    const body = await auditBodies();
    return {
      strategy: 'shelf->auto',
      fallback: true,
      skipped: best.skipped,
      alternatives,
      ...result,
      body
    };
  } catch (e) {
    return {
      strategy: 'shelf',
      placed: best.placed.length,
      margin: best.margin,
      gap: best.gap,
      skipped: best.skipped.length ? best.skipped : ['all'],
      parts: best.placed,
      alternatives,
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

// Write-back is asynchronous: the first DRC read after a route job can still
// see "No Connection" everywhere even though the lines are already queued.
// Poll until two consecutive reads agree before judging the attempt.
async function drcSettled() {
  let last = null;
  for (let i = 0; i < 6; i++) {
    let report = null;
    try { report = await eda.pcb_Drc.checkDetailed({ includeGroups: false }); }
    catch (e) { out.drcError = String(e); }
    if (report) {
      const signature = JSON.stringify({
        state: report.state,
        total: report.totalCount,
        failed: report.failedItems
      });
      if (signature === last) return report;
      last = signature;
    }
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  try { return await eda.pcb_Drc.checkDetailed({ includeGroups: false }); }
  catch (e) { out.drcError = String(e); return null; }
}

function drcOk(report) {
  if (!report) return false;
  if (report.state === 'passed') return true;
  return report.failedItems === 0 && (report.violations || []).length === 0;
}

// Two ways to drive the router. With no `enginePlan`, keep the built-in ladder
// (fast engine, then completion-first with decreasing optimization) so the
// offline pipeline behaves exactly as before. With an `enginePlan`, execute the
// caller's steps verbatim: the harness then does not choose engines at all.
const enginePlan = Array.isArray(a.enginePlan) && a.enginePlan.length ? a.enginePlan : null;
const stopOnPass = a.stopOnPass === undefined ? true : !!a.stopOnPass;
out.routeAttempts = [];

if (enginePlan) {
  out.enginePlan = enginePlan;
  for (const step of enginePlan) {
    const optimization = Number(step.optimization);
    const engine = String(step.engine);
    try {
      if (step.clearBefore) {
        try { await eda.pcb_Document.clearRouting(); } catch (e) { out.clearError = String(e); }
      }
      const run = await routeWith(optimization, engine);
      out.route = run.result;
      out.jobId = run.result.jobId;
      const report = await drcSettled();
      out.drcReport = report;
      const passed = drcOk(report);
      out.drcAfterRoute = passed;
      out.routeAttempts.push({ engine, optimization, drcPassed: passed });
      if (passed && stopOnPass) break;
    } catch (e) {
      out.routeError = String(e);
      out.routeAttempts.push({ engine, optimization, error: String(e) });
    }
  }
  try { out.saved = await eda.pcb_Document.save(); } catch (e) { out.saveError = String(e); }
  return out;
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
// connector slots). Route once, check DRC, then retry with the completion-first
// engine. A single retry can still leave an open net on a hard board, so keep
// trying with decreasing optimization and record every attempt; the caller
// only accepts the board when DRC actually passes.
out.drcReport = await drcSettled();
out.drcAfterRoute = drcOk(out.drcReport);
out.routeAttempts.push({
  engine: 'ultra-fast',
  optimization: 2,
  drcPassed: out.drcAfterRoute
});
if (out.drcAfterRoute === false) {
  // The retry clears routing first, so a retry that dies halfway leaves the
  // board worse than the first attempt.  Remember the first attempt's DRC
  // count and restore the fast route afterwards when every retry failed.
  const firstCount = out.drcReport ? out.drcReport.totalCount : null;
  let retryWorked = false;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      await eda.pcb_Document.clearRouting();
      const retry = await routeWith(attempt === 0 ? 1 : 0, 'completion-first');
      out.routeRetry = retry.result;
      out.drcReportAfterRetry = await drcSettled();
      out.drcAfterRetry = drcOk(out.drcReportAfterRetry);
      out.routeAttempts.push({
        engine: 'completion-first',
        optimization: attempt === 0 ? 1 : 0,
        drcPassed: out.drcAfterRetry
      });
      if (out.drcAfterRetry === true) { retryWorked = true; break; }
    } catch (e) {
      out.routeRetryError = String(e);
      out.routeAttempts.push({
        engine: 'completion-first',
        optimization: attempt === 0 ? 1 : 0,
        error: String(e)
      });
    }
  }
  if (!retryWorked) {
    try {
      await eda.pcb_Document.clearRouting();
      const restore = await routeWith(2, 'ultra-fast');
      out.routeRestore = { engine: 'ultra-fast', jobId: restore.result.jobId, completed: restore.completed };
      out.drcReportRestored = await drcSettled();
      out.routeAttempts.push({
        engine: 'ultra-fast',
        optimization: 2,
        restored: true,
        drcPassed: drcOk(out.drcReportRestored)
      });
      out.drcAfterRetry = drcOk(out.drcReportRestored);
      out.restoredFromFailedRetry = true;
    } catch (e) { out.routeRestoreError = String(e); }
  }
  if (firstCount !== null) out.firstAttemptDrcCount = firstCount;
}

try { out.saved = await eda.pcb_Document.save(); } catch (e) { out.saveError = String(e); }
return out;
"""

PCB_DRC = r"""
const out = {};
// Same two-read rule as the exporter: a single read right after a route job can
// still see stale "No Connection" markers.
async function stableDrc() {
  let last = null;
  for (let i = 0; i < 5; i++) {
    const report = await eda.pcb_Drc.checkDetailed({ includeGroups: false });
    const signature = JSON.stringify({
      state: report && report.state,
      total: report && report.totalCount,
      failed: report && report.failedItems
    });
    if (signature === last) return report;
    last = signature;
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  return await eda.pcb_Drc.checkDetailed({ includeGroups: false });
}
const report = await stableDrc();
out.state = report && report.state;
out.totalCount = report && report.totalCount;
out.failedItems = report && report.failedItems;
out.violations = (report && report.violations) || [];
return out;
"""

PCB_EXPORT = r"""
const a = __CLI__.args;
const out = { exports: {} };
// Write-back is async; two identical consecutive reads before exporting keeps
// the recorded DRC honest instead of racing the canvas.
async function stableDrc() {
  let last = null;
  for (let i = 0; i < 5; i++) {
    const report = await eda.pcb_Drc.checkDetailed({ includeGroups: false });
    const signature = JSON.stringify({
      state: report && report.state,
      total: report && report.totalCount,
      failed: report && report.failedItems
    });
    if (signature === last) return report;
    last = signature;
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  return await eda.pcb_Drc.checkDetailed({ includeGroups: false });
}
try { out.drc = await stableDrc(); } catch (e) { out.drcError = String(e); }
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
    // 'merged' (SINGLE_PAGE_PDF) hands back a zip of per-layer PDFs; 'paged'
    // (MULTI_PAGE_PDF) is the real single multi-page PDF we promise in the
    // manifest, so the file we save is a PDF and not a mislabelled archive.
    'paged',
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
  if (a.skip3d) {
    out.exports.step = false;
    out.stepSkipped = true;
  } else {
    const step = await eda.pcb_ManufactureData.get3DFile(
      a.name + '_3D', 'step', ['Component Model'], 'Outfit', true
    );
    out.exports.step = step
      ? await eda.sys_FileSystem.saveFileToFileSystem(a.projectDir + a.stepFile, step)
      : false;
  }
} catch (e) { out.stepError = String(e); }
try {
  if (!a.pcb3dFile) {
    out.pcb3dSkipped = 'no pcb3dFile';
  } else if (!a.pcbUuid) {
    out.pcb3dSkipped = 'no pcbUuid';
  } else {
    const pcbTab = await eda.dmt_EditorControl.openDocument(a.pcbUuid);
    try { await eda.dmt_EditorControl.waitForDocumentReady(pcbTab); } catch (e) {}
    // openPcb3DPreview resolves the PCB tab into a read-only 3D preview tab;
    // it returns undefined when the PCB tab is not a PCB document.
    let tab3d = await eda.dmt_EditorControl.openPcb3DPreview(pcbTab);
    out.pcb3dTab = tab3d || null;
    if (tab3d) {
      try { await eda.dmt_EditorControl.waitForDocumentReady(tab3d); } catch (e) {}
      // waitForDocumentReady only waits for the tab, not for the 3D assets,
      // so poll the rendered frame until it is a real render instead of an
      // empty viewport, with a hard cap so a missing model cannot hang us.
      let frame = null;
      for (let i = 0; i < 40; i++) {
        await new Promise(r => setTimeout(r, 500));
        try {
          frame = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab3d);
        } catch (e) { frame = null; }
        if (frame && frame.size > 20000) break;
      }
      out.exports.pcb3d = frame
        ? await eda.sys_FileSystem.saveFileToFileSystem(a.projectDir + a.pcb3dFile, frame)
        : false;
      if (!frame) out.pcb3dError = '3D preview did not render a frame';
    } else {
      out.pcb3dError = 'openPcb3DPreview returned no tab';
    }
  }
} catch (e) { out.pcb3dError = String(e); }
try {
  const orderUrl = await eda.pcb_ManufactureData.getComponentsOrderUrl();
  out.orderUrl = orderUrl || null;
  if (!orderUrl) {
    // Silent per API contract: returns undefined when the order checks are not
    // met.  Typically means offline mode has no live BOM pricing/stock data.
    out.orderUrlUnavailable = 'getComponentsOrderUrl returned undefined';
  }
  out.exports.orderUrl = orderUrl
    ? await eda.sys_FileSystem.saveFileToFileSystem(
        a.projectDir + a.orderUrlFile,
        new Blob([orderUrl], { type: 'text/plain' })
      )
    : false;
} catch (e) { out.orderUrlError = String(e); }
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
