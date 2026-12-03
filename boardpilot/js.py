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
