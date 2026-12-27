// extract_sch.js — Run via: lceda-pro invoke --session <id> --code-file extract_sch.js
// Extracts schematic components, pins, footprints, values, and full netlist as JSON.

const args = (typeof __CLI__ !== 'undefined' && __CLI__?.args) ? __CLI__.args : {};
const safeCall = (obj, fn, fallback = null) => {
  try {
    if (obj && typeof obj[fn] === 'function') return obj[fn]();
  } catch (_) {}
  return fallback;
};

try { await eda.dmt_Project.waitForReady(undefined, 30000); } catch (_) {}
let projectInfo = await eda.dmt_Project.getCurrentProjectInfo();
for (let attempt = 0; !projectInfo && attempt < 10; attempt++) {
  await new Promise(r => setTimeout(r, 500));
  try { await eda.dmt_Project.waitForReady(undefined, 10000); } catch (_) {}
  projectInfo = await eda.dmt_Project.getCurrentProjectInfo();
}
if (!projectInfo) {
  throw new Error('No open project found in current JLCEDA Pro session.');
}

const schematics = (await eda.dmt_Schematic.getAllSchematicsInfo()) || [];
if (schematics.length === 0) {
  throw new Error('No schematic found in current project.');
}

let targetSch = schematics[0];
if (args.schematicName) {
  const found = schematics.find(s => s.name === args.schematicName);
  if (found) targetSch = found;
}

const pages = targetSch.page || [];
if (pages.length === 0) {
  throw new Error(`Schematic "${targetSch.name}" has no pages.`);
}

let targetPage = pages[0];
if (args.pageName) {
  const foundP = pages.find(p => p.name === args.pageName);
  if (foundP) targetPage = foundP;
}

// Open & activate schematic page so canvas/netlist APIs are consistent
const tabId = await eda.dmt_EditorControl.openDocument(targetPage.uuid);
if (tabId) {
  await eda.dmt_EditorControl.waitForDocumentReady(tabId, 30000);
  await eda.dmt_EditorControl.activateDocument(tabId);
}
try {
  await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });
} catch (_) {}

// Read all schematic components across all pages of target schematic
const rawComponents = [];
for (const pg of pages) {
  const t = await eda.dmt_EditorControl.openDocument(pg.uuid);
  if (t) {
    await eda.dmt_EditorControl.waitForDocumentReady(t, 30000);
    await eda.dmt_EditorControl.activateDocument(t);
  }
  const comps = (await eda.sch_PrimitiveComponent.getAll()) || [];
  for (const c of comps) {
    const compType = safeCall(c, 'getState_ComponentType', '');
    const designator = safeCall(c, 'getState_Designator', '') || '';
    const addIntoPcb = safeCall(c, 'getState_AddIntoPcb', true);
    const otherProps = safeCall(c, 'getState_OtherProperty', {}) || {};
    const footprint = safeCall(c, 'getState_Footprint', null);
    const name = safeCall(c, 'getState_Name', '') || '';
    const supplierId = safeCall(c, 'getState_SupplierId', '') || '';
    const manufacturerId = safeCall(c, 'getState_ManufacturerId', '') || '';

    // Skip non-PCB power/ground/net flags unless needed
    const isNetFlag = String(compType).toLowerCase().includes('net') || !addIntoPcb || !designator;
    if (isNetFlag) continue;

    let pins = [];
    try {
      const pList = (await c.getAllPins()) || [];
      pins = pList.map(p => ({
        number: safeCall(p, 'getState_PinNumber', '') || safeCall(p, 'getState_Number', ''),
        name: safeCall(p, 'getState_PinName', '') || safeCall(p, 'getState_Name', ''),
        net: safeCall(p, 'getState_Net', '') || '',
      }));
    } catch (_) {}

    rawComponents.push({
      page: pg.name,
      primitiveId: safeCall(c, 'getState_PrimitiveId', ''),
      designator,
      name,
      value: otherProps['Value'] || otherProps['阻值'] || otherProps['容值'] || name,
      footprint: typeof footprint === 'object' && footprint ? (footprint.name || footprint.uuid || '') : String(footprint || ''),
      supplierId,
      manufacturerId,
      x: safeCall(c, 'getState_X', 0),
      y: safeCall(c, 'getState_Y', 0),
      otherProperties: otherProps,
      pins,
    });
  }
}

// Fetch authoritative JLCEDA JSON netlist
let netlistJson = null;
const netsMap = {};
try {
  const nlText = await eda.sch_Netlist.getNetlist('JLCEDA');
  if (nlText && nlText.trim().startsWith('{')) {
    netlistJson = JSON.parse(nlText);
    const compEntries = Object.values(netlistJson.components || {});
    const compByDes = {};
    for (const rc of rawComponents) compByDes[rc.designator] = rc;

    for (const entry of compEntries) {
      const des = entry?.props?.Designator || entry?.designator || '';
      const pinMap = entry?.pinInfoMap || entry?.pins || {};
      const pinArr = Array.isArray(pinMap) ? pinMap : Object.entries(pinMap).map(([k, v]) => ({ pinKey: k, ...(typeof v === 'object' ? v : { net: v }) }));
      for (const p of pinArr) {
        const netName = (p.net || '').trim();
        const pinNum = String(p.number || p.pinNumber || p.pinKey || '');
        const pinName = String(p.name || p.pinName || '');
        if (netName) {
          if (!netsMap[netName]) netsMap[netName] = [];
          netsMap[netName].push({ designator: des, pin: pinNum, pinName });
        }
        if (des && compByDes[des]) {
          const existing = compByDes[des].pins.find(x => String(x.number) === pinNum);
          if (existing) {
            if (!existing.net && netName) existing.net = netName;
            if (!existing.name && pinName) existing.name = pinName;
          } else {
            compByDes[des].pins.push({ number: pinNum, name: pinName, net: netName });
          }
        }
      }
    }
  }
} catch (err) {
  // Fallback: build netsMap from component pins directly
  for (const rc of rawComponents) {
    for (const p of rc.pins) {
      if (p.net) {
        if (!netsMap[p.net]) netsMap[p.net] = [];
        netsMap[p.net].push({ designator: rc.designator, pin: String(p.number), pinName: p.name });
      }
    }
  }
}

return {
  schemaVersion: '1.0',
  source: 'JLCEDA_PRO_SCHEMATIC',
  project: {
    uuid: projectInfo.uuid,
    name: projectInfo.friendlyName || projectInfo.name || 'Untitled',
  },
  schematic: {
    uuid: targetSch.uuid,
    name: targetSch.name,
    pages: pages.map(p => ({ uuid: p.uuid, name: p.name })),
  },
  componentCount: rawComponents.length,
  netCount: Object.keys(netsMap).length,
  components: rawComponents,
  nets: netsMap,
};
