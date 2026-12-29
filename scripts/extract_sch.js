// extract_sch.js — Run via: lceda-pro invoke --session <id> --code-file extract_sch.js
// Extracts deep schematic data: all schematics index, resolved component identities
// (MPN, LCSC C-number, manufacturer, value), rich pin metadata (pinType, noConnected, net),
// full netlist, power/GND rails, schematic annotations, and live JLCEDA Pro Schematic ERC/DRC.
//
// Optional --args JSON:
//   { "schematicName": "Schematic_Main", "pageName": "Page1", "allSchematics": false }

const args = (typeof __CLI__ !== 'undefined' && __CLI__?.args) ? __CLI__.args : {};
const safeCall = (obj, fn, fallback = null) => {
  try {
    if (obj && typeof obj[fn] === 'function') return obj[fn]();
  } catch (_) {}
  return fallback;
};

// Resolve JLCEDA Pro template placeholders such as "={Manufacturer Part}", "={Value}", "={Name}"
function resolvePlaceholder(rawText, ctx) {
  const s = String(rawText || '').trim();
  if (!s) return '';
  const m = s.match(/^=\{\s*([^}]+)\s*\}$/);
  if (!m) return s;
  const key = m[1].trim();
  const keyLower = key.toLowerCase();
  const op = ctx.otherProps || {};

  // Direct key match in otherProps (case-insensitive)
  for (const [k, v] of Object.entries(op)) {
    if (k.toLowerCase() === keyLower && v && !String(v).trim().startsWith('={')) {
      return String(v).trim();
    }
  }
  if (keyLower.includes('manufacturer part') || keyLower === 'mpn') {
    if (ctx.manufacturerId) return ctx.manufacturerId;
  }
  if (keyLower === 'value' || keyLower === '阻值' || keyLower === '容值' || keyLower === '感值') {
    for (const k of ['Value', '阻值', '容值', '感值', 'Resistance', 'Capacitance', 'Inductance']) {
      if (op[k] && !String(op[k]).trim().startsWith('={')) return String(op[k]).trim();
    }
  }
  if (keyLower.includes('supplier part') || keyLower === 'lcsc') {
    if (ctx.supplierId) return ctx.supplierId;
  }
  if (keyLower === 'device' || keyLower === 'name') {
    if (ctx.manufacturerId) return ctx.manufacturerId;
    if (op['Device'] && !String(op['Device']).startsWith('={')) return String(op['Device']).trim();
  }
  return ctx.manufacturerId || ctx.supplierId || s;
}

function pickResolvedValue(nameRaw, manufacturerId, supplierId, otherProps) {
  const ctx = { manufacturerId, supplierId, otherProps };
  const valKeys = ['Value', '阻值', '容值', '感值', 'Resistance', 'Capacitance', 'Inductance', 'Nominal Voltage'];
  for (const k of valKeys) {
    const v = otherProps[k];
    if (v != null && String(v).trim() !== '') {
      const resolved = resolvePlaceholder(v, ctx);
      if (resolved && !resolved.startsWith('={')) return resolved;
    }
  }
  const fromName = resolvePlaceholder(nameRaw, ctx);
  if (fromName && !fromName.startsWith('={')) return fromName;
  return manufacturerId || supplierId || String(nameRaw || '');
}

function pickCanonicalPart(nameRaw, valueResolved, manufacturerId, supplierId, otherProps) {
  const ctx = { manufacturerId, supplierId, otherProps };
  if (manufacturerId && !manufacturerId.startsWith('={')) return manufacturerId;
  for (const k of ['Manufacturer Part', 'Device', 'Model', '型号', '器件型号', 'Name']) {
    const v = otherProps[k];
    if (v && !String(v).trim().startsWith('={')) return String(v).trim();
  }
  const rName = resolvePlaceholder(nameRaw, ctx);
  if (rName && !rName.startsWith('={')) return rName;
  return valueResolved || supplierId || '';
}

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

// Detect active schematic document if user currently has one focused
let activeDocUuid = null;
try {
  const curDoc = await eda.dmt_SelectControl?.getCurrentDocumentInfo?.();
  if (curDoc && curDoc.uuid) activeDocUuid = curDoc.uuid;
} catch (_) {}

// Select target schematic(s)
let targetSchematics = [];
if (args.allSchematics === true) {
  targetSchematics = schematics;
} else if (args.schematicName) {
  const found = schematics.find(s => s.name === args.schematicName)
    || schematics.find(s => String(s.name || '').toLowerCase().includes(String(args.schematicName).toLowerCase()));
  targetSchematics = [found || schematics[0]];
} else {
  // 1. Prefer schematic containing the currently active page
  let picked = null;
  if (activeDocUuid) {
    picked = schematics.find(s => (s.page || []).some(p => p.uuid === activeDocUuid));
  }
  // 2. Otherwise prefer a schematic named Main / 主控 / SCH_Main in multi-board projects
  if (!picked && schematics.length > 1) {
    picked = schematics.find(s => /(main|主控|主板|core|ctrl)/i.test(String(s.name || '')));
  }
  targetSchematics = [picked || schematics[0]];
}

const primarySch = targetSchematics[0];
const rawComponents = [];
const netFlags = [];
const annotations = [];
const ercErrors = [];
const netsMap = {};
const extractedPages = [];

for (const sch of targetSchematics) {
  const pages = sch.page || [];
  if (pages.length === 0) continue;

  const pagesToRead = args.pageName
    ? pages.filter(p => p.name === args.pageName)
    : pages;
  const activePages = pagesToRead.length > 0 ? pagesToRead : [pages[0]];

  // Activate first page of this schematic and ensure consistency
  const firstTab = await eda.dmt_EditorControl.openDocument(activePages[0].uuid);
  if (firstTab) {
    await eda.dmt_EditorControl.waitForDocumentReady(firstTab, 30000);
    await eda.dmt_EditorControl.activateDocument(firstTab);
  }
  try {
    await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });
  } catch (_) {}

  const schComponents = [];

  for (const pg of activePages) {
    extractedPages.push({ schematic: sch.name, uuid: pg.uuid, name: pg.name });
    const t = await eda.dmt_EditorControl.openDocument(pg.uuid);
    if (t) {
      await eda.dmt_EditorControl.waitForDocumentReady(t, 30000);
      await eda.dmt_EditorControl.activateDocument(t);
    }

    // Read schematic text annotations (designer notes, voltage formulas, current budgets)
    try {
      const texts = (await eda.sch_PrimitiveText.getAll()) || [];
      for (const tx of texts) {
        const content = String(safeCall(tx, 'getState_Content', '') || '').trim();
        if (content && content.length >= 2 && content.length <= 240 && annotations.length < 80) {
          annotations.push({
            schematic: sch.name,
            page: pg.name,
            text: content,
            x: Number(safeCall(tx, 'getState_X', 0)),
            y: Number(safeCall(tx, 'getState_Y', 0)),
          });
        }
      }
    } catch (_) {}

    const comps = (await eda.sch_PrimitiveComponent.getAll()) || [];
    for (const c of comps) {
      const compType = String(safeCall(c, 'getState_ComponentType', '') || '');
      const designator = String(safeCall(c, 'getState_Designator', '') || '').trim();
      const addIntoPcb = safeCall(c, 'getState_AddIntoPcb', true);
      const addIntoBom = safeCall(c, 'getState_AddIntoBom', true);
      const otherProps = safeCall(c, 'getState_OtherProperty', {}) || {};
      const footprint = safeCall(c, 'getState_Footprint', null);
      const nameRaw = String(safeCall(c, 'getState_Name', '') || '').trim();
      const manufacturer = String(safeCall(c, 'getState_Manufacturer', '') || '').trim();
      const manufacturerId = String(safeCall(c, 'getState_ManufacturerId', '') || '').trim();
      const supplier = String(safeCall(c, 'getState_Supplier', '') || '').trim();
      const supplierId = String(safeCall(c, 'getState_SupplierId', '') || '').trim();
      const compNet = String(safeCall(c, 'getState_Net', '') || '').trim();

      const isNetFlag = compType.toLowerCase().includes('net') || !addIntoPcb || !designator;
      if (isNetFlag) {
        if (compNet || compType.toLowerCase().includes('net')) {
          netFlags.push({
            schematic: sch.name,
            page: pg.name,
            type: compType,
            net: compNet || nameRaw,
            x: Number(safeCall(c, 'getState_X', 0)),
            y: Number(safeCall(c, 'getState_Y', 0)),
          });
        }
        continue;
      }

      let pins = [];
      try {
        const pList = (await c.getAllPins()) || [];
        pins = pList.map(p => ({
          number: String(safeCall(p, 'getState_PinNumber', '') || safeCall(p, 'getState_Number', '') || ''),
          name: String(safeCall(p, 'getState_PinName', '') || safeCall(p, 'getState_Name', '') || ''),
          net: String(safeCall(p, 'getState_Net', '') || '').trim(),
          pinType: String(safeCall(p, 'getState_pinType', '') || safeCall(p, 'getState_PinType', '') || ''),
          noConnected: Boolean(safeCall(p, 'getState_NoConnected', false)),
          x: Number(safeCall(p, 'getState_X', 0)),
          y: Number(safeCall(p, 'getState_Y', 0)),
        }));
      } catch (_) {}

      const resolvedValue = pickResolvedValue(nameRaw, manufacturerId, supplierId, otherProps);
      const resolvedName = resolvePlaceholder(nameRaw, { manufacturerId, supplierId, otherProps }) || resolvedValue;
      const canonicalPart = pickCanonicalPart(nameRaw, resolvedValue, manufacturerId, supplierId, otherProps);

      const entry = {
        schematic: sch.name,
        page: pg.name,
        primitiveId: String(safeCall(c, 'getState_PrimitiveId', '') || ''),
        designator,
        name: resolvedName,
        rawName: nameRaw,
        value: resolvedValue,
        canonicalPart,
        footprint: typeof footprint === 'object' && footprint ? (footprint.name || footprint.uuid || '') : String(footprint || ''),
        manufacturer,
        manufacturerId,
        supplier,
        supplierId,
        addIntoBom: Boolean(addIntoBom),
        x: Number(safeCall(c, 'getState_X', 0)),
        y: Number(safeCall(c, 'getState_Y', 0)),
        otherProperties: otherProps,
        pins,
      };
      schComponents.push(entry);
      rawComponents.push(entry);
    }
  }

  // Fetch authoritative JLCEDA JSON netlist for this schematic
  try {
    const nlText = await eda.sch_Netlist.getNetlist('JLCEDA');
    if (nlText && nlText.trim().startsWith('{')) {
      const netlistJson = JSON.parse(nlText);
      const compEntries = Object.values(netlistJson.components || {});
      const compByDes = {};
      for (const rc of schComponents) compByDes[rc.designator] = rc;

      for (const entry of compEntries) {
        const des = entry?.props?.Designator || entry?.designator || '';
        const pinMap = entry?.pinInfoMap || entry?.pins || {};
        const pinArr = Array.isArray(pinMap)
          ? pinMap
          : Object.entries(pinMap).map(([k, v]) => ({ pinKey: k, ...(typeof v === 'object' ? v : { net: v }) }));

        for (const p of pinArr) {
          const netName = String(p.net || '').trim();
          const pinNum = String(p.number || p.pinNumber || p.pinKey || '');
          const pinName = String(p.name || p.pinName || '');
          if (netName) {
            const mapKey = targetSchematics.length > 1 ? `${sch.name}::${netName}` : netName;
            if (!netsMap[mapKey]) netsMap[mapKey] = [];
            netsMap[mapKey].push({ designator: des, pin: pinNum, pinName });
          }
          if (des && compByDes[des]) {
            const existing = compByDes[des].pins.find(x => String(x.number) === pinNum);
            if (existing) {
              if (!existing.net && netName) existing.net = netName;
              if (!existing.name && pinName) existing.name = pinName;
            } else {
              compByDes[des].pins.push({
                number: pinNum,
                name: pinName,
                net: netName,
                pinType: '',
                noConnected: false,
                x: compByDes[des].x,
                y: compByDes[des].y,
              });
            }
          }
        }
      }
    }
  } catch (_) {
    for (const rc of schComponents) {
      for (const p of rc.pins) {
        if (p.net) {
          const mapKey = targetSchematics.length > 1 ? `${sch.name}::${p.net}` : p.net;
          if (!netsMap[mapKey]) netsMap[mapKey] = [];
          netsMap[mapKey].push({ designator: rc.designator, pin: String(p.number), pinName: p.name });
        }
      }
    }
  }

  // Run live Schematic ERC/DRC check (non-UI verbose mode)
  try {
    if (eda.sch_Drc && typeof eda.sch_Drc.check === 'function') {
      const viols = await eda.sch_Drc.check(true, false, true);
      if (Array.isArray(viols)) {
        for (const v of viols) {
          if (typeof v === 'string') {
            ercErrors.push({ schematic: sch.name, type: 'warn', rule: 'ERC', net: '', message: v, primitives: [] });
          } else if (v && typeof v === 'object') {
            ercErrors.push({
              schematic: sch.name,
              type: v.type || 'warn',
              rule: v.rule || 'ERC',
              net: v.net || '',
              primitives: Array.isArray(v.primitives) ? v.primitives.slice(0, 8) : [],
            });
          }
        }
      }
    }
  } catch (err) {
    ercErrors.push({ schematic: sch.name, type: 'info', rule: 'ERC_UNAVAILABLE', net: '', message: String(err?.message || err), primitives: [] });
  }
}

// Summarize unique power/GND net flags
const uniqueFlagNets = [...new Set(netFlags.map(f => f.net).filter(Boolean))];

return {
  schemaVersion: '2.0',
  source: 'JLCEDA_PRO_SCHEMATIC',
  project: {
    uuid: projectInfo.uuid,
    name: projectInfo.friendlyName || projectInfo.name || 'Untitled',
  },
  allSchematics: schematics.map(s => ({
    uuid: s.uuid,
    name: s.name,
    pageCount: (s.page || []).length,
    pages: (s.page || []).map(p => ({ uuid: p.uuid, name: p.name })),
  })),
  schematic: {
    uuid: primarySch.uuid,
    name: primarySch.name,
    pages: extractedPages,
  },
  componentCount: rawComponents.length,
  netCount: Object.keys(netsMap).length,
  powerRails: uniqueFlagNets,
  annotations,
  erc: {
    total: ercErrors.length,
    errorCount: ercErrors.filter(e => e.type === 'error' || e.type === 'fatalError').length,
    warnCount: ercErrors.filter(e => e.type === 'warn').length,
    items: ercErrors,
  },
  components: rawComponents,
  nets: netsMap,
};
