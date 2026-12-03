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
const out = {};
try { out.layout = await eda.pcb_Document.autoLayout(); } catch (e) { out.layoutError = String(e); }
try { out.route = await eda.pcb_Document.autoRouting(); } catch (e) { out.routeError = String(e); }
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
