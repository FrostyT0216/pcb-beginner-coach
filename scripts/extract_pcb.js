// extract_pcb.js — Run via: lceda-pro invoke --session <id> --code-file extract_pcb.js
// Extracts complete PCB geometry (board outline, components, pads, tracks, arcs, vias,
// pours, keepout/constraint regions) and live JLCEDA Pro DRC violations in mil units.

const args = (typeof __CLI__ !== 'undefined' && __CLI__?.args) ? __CLI__.args : {};
const safeCall = (obj, fn, fallback = null) => {
  try {
    if (obj && typeof obj[fn] === 'function') return obj[fn]();
  } catch (_) {}
  return fallback;
};

// Helper: convert JLCEDA IPCB_Polygon / IPCB_ComplexPolygon / raw array into list of [[x,y], ...]
function extractPolygons(polyObj) {
  const result = [];
  if (!polyObj) return result;

  const parseFlatOrNested = (raw) => {
    if (!Array.isArray(raw) || raw.length === 0) return;
    if (Array.isArray(raw[0])) {
      if (typeof raw[0][0] === 'number' && raw[0].length === 2) {
        result.push(raw.map(pt => [Number(pt[0]), Number(pt[1])]));
      } else {
        for (const sub of raw) parseFlatOrNested(sub);
      }
      return;
    }
    // Rectangle shorthand: ['R', x, y, width, height, rotation?, cornerRadius?]
    if (raw[0] === 'R' && raw.length >= 5) {
      const rx = Number(raw[1]), ry = Number(raw[2]), rw = Number(raw[3]), rh = Number(raw[4]);
      // Note: in JLCEDA Pro, ['R', x, y, w, h] y can grow up or down depending on sign of h
      const x1 = Math.min(rx, rx + rw), x2 = Math.max(rx, rx + rw);
      const y1 = Math.min(ry, ry + rh), y2 = Math.max(ry, ry + rh);
      result.push([[x1, y1], [x2, y1], [x2, y2], [x1, y2]]);
      return;
    }
    // Circle shorthand: ['CIRCLE', cx, cy, r]
    if (raw[0] === 'CIRCLE' && raw.length >= 4) {
      const cx = Number(raw[1]), cy = Number(raw[2]), r = Math.abs(Number(raw[3]));
      const pts = [];
      for (let k = 0; k < 24; k++) {
        const a = (k / 24) * Math.PI * 2;
        pts.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]);
      }
      result.push(pts);
      return;
    }
    // Flat polyline array: [x0, y0, 'L', x1, y1, x2, y2, ...] or ['L', x0, y0, ...]
    const pts = [];
    let i = 0;
    while (i < raw.length) {
      const v = raw[i];
      if (typeof v === 'number' && i + 1 < raw.length && typeof raw[i + 1] === 'number') {
        pts.push([Number(v), Number(raw[i + 1])]);
        i += 2;
      } else if (typeof v === 'string') {
        if ((v === 'L' || v === 'M') && i + 2 < raw.length && typeof raw[i + 1] === 'number') {
          pts.push([Number(raw[i + 1]), Number(raw[i + 2])]);
          i += 3;
        } else if (v === 'ARC' && i + 3 < raw.length) {
          // ARC, angle, endX, endY
          if (typeof raw[i + 2] === 'number' && typeof raw[i + 3] === 'number') {
            pts.push([Number(raw[i + 2]), Number(raw[i + 3])]);
          }
          i += 4;
        } else {
          i += 1;
        }
      } else {
        i += 1;
      }
    }
    if (pts.length >= 2) result.push(pts);
  };

  // Always try getSource() first (discretize() may throw "Not implemented" in some JLCEDA Pro builds)
  try {
    if (typeof polyObj.getSource === 'function') {
      parseFlatOrNested(polyObj.getSource());
      if (result.length > 0) return result;
    }
  } catch (_) {}
  try {
    if (typeof polyObj.toPolygon === 'function') {
      const singles = polyObj.toPolygon() || [];
      for (const s of singles) {
        try {
          if (typeof s.getSource === 'function') parseFlatOrNested(s.getSource());
        } catch (_) {}
      }
      if (result.length > 0) return result;
    }
  } catch (_) {}
  try {
    if (Array.isArray(polyObj)) parseFlatOrNested(polyObj);
  } catch (_) {}
  return result;
}

// Parse pad geometry descriptor from getState_Pad() -> { shape, width, height }
function parsePadSize(padDesc) {
  let shape = 'RECT';
  let width = 30;
  let height = 30;
  try {
    if (Array.isArray(padDesc)) {
      shape = String(padDesc[0] || 'RECT').toUpperCase();
      if (typeof padDesc[1] === 'number') width = padDesc[1];
      if (typeof padDesc[2] === 'number') height = padDesc[2];
      else height = width;
    } else if (padDesc && typeof padDesc === 'object') {
      shape = String(padDesc.shape || padDesc.type || 'RECT').toUpperCase();
      width = Number(padDesc.width || padDesc.diameter || padDesc.sizeX || 30);
      height = Number(padDesc.height || padDesc.diameter || padDesc.sizeY || width);
    }
  } catch (_) {}
  return { shape, width, height };
}

function parseHoleSize(holeDesc) {
  try {
    if (typeof holeDesc === 'number') return holeDesc;
    if (Array.isArray(holeDesc)) {
      const nums = holeDesc.filter(v => typeof v === 'number');
      return nums.length > 0 ? nums[0] : 0;
    }
    if (holeDesc && typeof holeDesc === 'object') {
      return Number(holeDesc.diameter || holeDesc.width || 0);
    }
  } catch (_) {}
  return 0;
}

let projectInfo = null;
let pcbs = [];
for (let attempt = 0; attempt < 20; attempt++) {
  try { await eda.dmt_Project.waitForReady(undefined, 10000); } catch (_) {}
  projectInfo = await eda.dmt_Project.getCurrentProjectInfo();
  pcbs = (await eda.dmt_Pcb.getAllPcbsInfo()) || [];
  if (projectInfo && pcbs.length > 0) break;
  await new Promise(r => setTimeout(r, 400));
}
if (!projectInfo) {
  throw new Error('No open project found in current JLCEDA Pro session.');
}
if (pcbs.length === 0) {
  throw new Error('No PCB document found in current project.');
}

let targetPcb = pcbs[0];
if (args.pcbName) {
  const found = pcbs.find(p => p.name === args.pcbName)
    || pcbs.find(p => String(p.name || '').toLowerCase().includes(String(args.pcbName).toLowerCase()));
  if (found) targetPcb = found;
} else {
  // Prefer currently active PCB tab if open, else prefer Main/主控 board in multi-board projects
  let activeUuid = null;
  try {
    const curDoc = await eda.dmt_SelectControl?.getCurrentDocumentInfo?.();
    if (curDoc && curDoc.uuid) activeUuid = curDoc.uuid;
  } catch (_) {}
  const activeMatch = activeUuid ? pcbs.find(p => p.uuid === activeUuid) : null;
  if (activeMatch) {
    targetPcb = activeMatch;
  } else if (pcbs.length > 1) {
    const mainMatch = pcbs.find(p => /(main|主控|主板|core|ctrl)/i.test(String(p.name || '')));
    if (mainMatch) targetPcb = mainMatch;
  }
}

const tabId = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
if (tabId) {
  await eda.dmt_EditorControl.waitForDocumentReady(tabId, 30000);
  await eda.dmt_EditorControl.activateDocument(tabId);
}

// 1. Components and their pads
const rawComps = (await eda.pcb_PrimitiveComponent.getAll()) || [];
const components = [];
const componentPadIds = new Set();

for (const c of rawComps) {
  const pid = safeCall(c, 'getState_PrimitiveId', '');
  const designator = safeCall(c, 'getState_Designator', '') || '';
  const name = safeCall(c, 'getState_Name', '') || '';
  const footprint = safeCall(c, 'getState_Footprint', null);
  const otherProps = safeCall(c, 'getState_OtherProperty', {}) || {};
  const cx = Number(safeCall(c, 'getState_X', 0));
  const cy = Number(safeCall(c, 'getState_Y', 0));
  const rot = Number(safeCall(c, 'getState_Rotation', 0));
  const layer = Number(safeCall(c, 'getState_Layer', 1));

  let compPads = [];
  try {
    const pObjs = (typeof c.getAllPins === 'function' ? await c.getAllPins() : null)
      || (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(pid))
      || [];
    for (const p of pObjs) {
      const ppid = safeCall(p, 'getState_PrimitiveId', '');
      if (ppid) componentPadIds.add(ppid);
      const sz = parsePadSize(safeCall(p, 'getState_Pad', null));
      const hole = parseHoleSize(safeCall(p, 'getState_Hole', null));
      compPads.push({
        primitiveId: ppid,
        number: String(safeCall(p, 'getState_PadNumber', '')),
        net: String(safeCall(p, 'getState_Net', '') || ''),
        x: Number(safeCall(p, 'getState_X', cx)),
        y: Number(safeCall(p, 'getState_Y', cy)),
        rotation: Number(safeCall(p, 'getState_Rotation', 0)),
        layer: Number(safeCall(p, 'getState_Layer', layer)),
        shape: sz.shape,
        width: sz.width,
        height: sz.height,
        holeDiameter: hole,
      });
    }
  } catch (_) {}

  // Compute approximate bounding box from pads
  let bbox = null;
  if (compPads.length > 0) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const p of compPads) {
      const hw = Math.max(p.width, p.height) / 2;
      if (p.x - hw < minX) minX = p.x - hw;
      if (p.x + hw > maxX) maxX = p.x + hw;
      if (p.y - hw < minY) minY = p.y - hw;
      if (p.y + hw > maxY) maxY = p.y + hw;
    }
    bbox = [minX - 15, minY - 15, maxX + 15, maxY + 15];
  } else {
    bbox = [cx - 40, cy - 40, cx + 40, cy + 40];
  }

  const rawVal = otherProps['Value'] || otherProps['阻值'] || otherProps['容值'] || '';
  const mpn = String(safeCall(c, 'getState_ManufacturerId', '') || '').trim();
  const lcsc = String(safeCall(c, 'getState_SupplierId', '') || '').trim();
  const resolvedVal = (rawVal && !String(rawVal).startsWith('={'))
    ? String(rawVal)
    : (mpn || (name && !String(name).startsWith('={') ? name : lcsc));

  components.push({
    primitiveId: pid,
    designator,
    name: (name && !String(name).startsWith('={')) ? name : (mpn || resolvedVal),
    value: resolvedVal,
    manufacturerId: mpn,
    supplierId: lcsc,
    footprint: typeof footprint === 'object' && footprint ? (footprint.name || footprint.uuid || '') : String(footprint || ''),
    x: cx,
    y: cy,
    rotation: rot,
    layer,
    bbox,
    pads: compPads,
  });
}

// 2. Standalone pads / mounting holes
const allPads = (await eda.pcb_PrimitivePad.getAll()) || [];
const freePads = [];
const mountingHoles = [];
for (const p of allPads) {
  const ppid = safeCall(p, 'getState_PrimitiveId', '');
  if (componentPadIds.has(ppid)) continue;
  const sz = parsePadSize(safeCall(p, 'getState_Pad', null));
  const hole = parseHoleSize(safeCall(p, 'getState_Hole', null));
  const net = String(safeCall(p, 'getState_Net', '') || '');
  const padNum = String(safeCall(p, 'getState_PadNumber', '') || '');
  const entry = {
    primitiveId: ppid,
    padNumber: padNum,
    net,
    x: Number(safeCall(p, 'getState_X', 0)),
    y: Number(safeCall(p, 'getState_Y', 0)),
    layer: Number(safeCall(p, 'getState_Layer', 12)),
    shape: sz.shape,
    width: sz.width,
    height: sz.height,
    holeDiameter: hole,
  };
  freePads.push(entry);
  if (hole >= 70 || /^MH/i.test(padNum)) {
    mountingHoles.push({
      name: /^MH/i.test(padNum) ? padNum : `MH${mountingHoles.length + 1}`,
      x: entry.x,
      y: entry.y,
      holeDiameter: hole || sz.width * 0.65,
      outerDiameter: Math.max(sz.width, hole * 1.45),
    });
  }
}

// 3. Tracks (Lines & Arcs) and Board Outline segments
const allLines = (await eda.pcb_PrimitiveLine.getAll()) || [];
const tracks = [];
const outlineSegments = [];

for (const ln of allLines) {
  const layer = Number(safeCall(ln, 'getState_Layer', 1));
  const seg = {
    primitiveId: safeCall(ln, 'getState_PrimitiveId', ''),
    type: 'line',
    net: String(safeCall(ln, 'getState_Net', '') || ''),
    layer,
    width: Number(safeCall(ln, 'getState_LineWidth', 10)),
    x1: Number(safeCall(ln, 'getState_StartX', 0)),
    y1: Number(safeCall(ln, 'getState_StartY', 0)),
    x2: Number(safeCall(ln, 'getState_EndX', 0)),
    y2: Number(safeCall(ln, 'getState_EndY', 0)),
  };
  if (layer === 11) {
    outlineSegments.push([[seg.x1, seg.y1], [seg.x2, seg.y2]]);
  } else if (layer === 1 || layer === 2 || (layer >= 15 && layer <= 44)) {
    tracks.push(seg);
  }
}

try {
  const allArcs = (await eda.pcb_PrimitiveArc.getAll()) || [];
  for (const arc of allArcs) {
    const layer = Number(safeCall(arc, 'getState_Layer', 1));
    const entry = {
      primitiveId: safeCall(arc, 'getState_PrimitiveId', ''),
      type: 'arc',
      net: String(safeCall(arc, 'getState_Net', '') || ''),
      layer,
      width: Number(safeCall(arc, 'getState_LineWidth', 10)),
      x1: Number(safeCall(arc, 'getState_StartX', 0)),
      y1: Number(safeCall(arc, 'getState_StartY', 0)),
      x2: Number(safeCall(arc, 'getState_EndX', 0)),
      y2: Number(safeCall(arc, 'getState_EndY', 0)),
      arcAngle: Number(safeCall(arc, 'getState_ArcAngle', 0)),
    };
    if (layer === 1 || layer === 2 || (layer >= 15 && layer <= 44)) {
      tracks.push(entry);
    }
  }
} catch (_) {}

// 4. Polylines on BOARD_OUTLINE (layer 11)
const boardOutlines = [];
try {
  const allPolylines = (await eda.pcb_PrimitivePolyline.getAll()) || [];
  for (const pl of allPolylines) {
    const layer = Number(safeCall(pl, 'getState_Layer', 0));
    if (layer === 11) {
      const polys = extractPolygons(safeCall(pl, 'getState_Polygon', null));
      for (const pts of polys) boardOutlines.push(pts);
    }
  }
} catch (_) {}

// 5. Vias
const rawVias = (await eda.pcb_PrimitiveVia.getAll()) || [];
const vias = rawVias.map(v => ({
  primitiveId: safeCall(v, 'getState_PrimitiveId', ''),
  net: String(safeCall(v, 'getState_Net', '') || ''),
  x: Number(safeCall(v, 'getState_X', 0)),
  y: Number(safeCall(v, 'getState_Y', 0)),
  holeDiameter: Number(safeCall(v, 'getState_HoleDiameter', 12)),
  diameter: Number(safeCall(v, 'getState_Diameter', 24)),
}));

// 6. Copper Pours
const pours = [];
try {
  const rawPours = (await eda.pcb_PrimitivePour.getAll()) || [];
  for (const pr of rawPours) {
    pours.push({
      primitiveId: safeCall(pr, 'getState_PrimitiveId', ''),
      name: String(safeCall(pr, 'getState_PourName', '') || ''),
      net: String(safeCall(pr, 'getState_Net', '') || ''),
      layer: Number(safeCall(pr, 'getState_Layer', 1)),
      polygons: extractPolygons(safeCall(pr, 'getState_ComplexPolygon', null)),
    });
  }
} catch (_) {}

// 7. Keepout / Constraint Regions
const regions = [];
try {
  const rawRegions = (await eda.pcb_PrimitiveRegion.getAll()) || [];
  for (const rg of rawRegions) {
    regions.push({
      primitiveId: safeCall(rg, 'getState_PrimitiveId', ''),
      name: String(safeCall(rg, 'getState_RegionName', '') || ''),
      layer: Number(safeCall(rg, 'getState_Layer', 12)),
      ruleType: safeCall(rg, 'getState_RuleType', null),
      polygons: extractPolygons(safeCall(rg, 'getState_ComplexPolygon', null)),
    });
  }
} catch (_) {}

// 8. Live DRC Check
let drc = { ok: true, count: 0, violations: [], error: null };
try {
  const res = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
  const viols = (res && Array.isArray(res.violations)) ? res.violations : (Array.isArray(res) ? res : []);
  drc = {
    ok: viols.length === 0,
    count: viols.length,
    violations: viols.map(v => ({
      ruleName: v.ruleName || '',
      errorType: v.errorType || '',
      layerIds: v.layerIds || [],
      x: v.position ? Number(v.position.x) : 0,
      y: v.position ? Number(v.position.y) : 0,
      obj1: v.obj1 || '',
      obj1Type: v.obj1Type || '',
      obj2: v.obj2 || '',
      obj2Type: v.obj2Type || '',
      explanation: v.explanation || '',
      minDistanceMil: typeof v.minDistance === 'number' ? v.minDistance * 10 : null,
      clearanceMil: typeof v.clearance === 'number' ? v.clearance * 10 : null,
    })),
    error: null,
  };
} catch (err) {
  drc = { ok: false, count: -1, violations: [], error: String(err?.message || err) };
}

return {
  schemaVersion: '1.1',
  source: 'JLCEDA_PRO_PCB',
  units: 'mil',
  project: {
    uuid: projectInfo.uuid,
    name: projectInfo.friendlyName || projectInfo.name || 'Untitled',
  },
  allPcbs: pcbs.map(p => ({ uuid: p.uuid, name: p.name })),
  pcb: {
    uuid: targetPcb.uuid,
    name: targetPcb.name,
  },
  boardOutlines,
  outlineSegments,
  mountingHoles,
  components,
  freePads,
  tracks,
  vias,
  pours,
  regions,
  drc,
};
