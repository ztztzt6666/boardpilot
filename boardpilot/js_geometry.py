"""Pure geometry helpers shared by the EDA snippets and Node tests.

The EDA side cannot import modules; every snippet is an independent function
body.  These helpers are therefore prepended verbatim to the snippet that needs
them, while the same source is executed by Node in ``test_js_geometry.py``.
Keep this file dependency-free and free of ``eda``/``a`` references.
"""

SOURCE = r"""
function bpBoxOverlap(a, b) {
  return Math.min(a.maxX, b.maxX) > Math.max(a.minX, b.minX) &&
         Math.min(a.maxY, b.maxY) > Math.max(a.minY, b.minY);
}

function unionBox(a, b) {
  if (!a) return b;
  if (!b) return a;
  return {
    minX: Math.min(a.minX, b.minX),
    maxX: Math.max(a.maxX, b.maxX),
    minY: Math.min(a.minY, b.minY),
    maxY: Math.max(a.maxY, b.maxY)
  };
}

function bpEstimateLength(placed, netRefs) {
  const positions = new Map(placed.map((part) => [part.designator, part]));
  let total = 0;
  for (const refs of netRefs) {
    const points = refs.filter((ref) => positions.has(ref)).map((ref) => positions.get(ref));
    if (points.length < 2) continue;
    const xs = points.map((point) => point.x);
    const ys = points.map((point) => point.y);
    total += (Math.max.apply(null, xs) - Math.min.apply(null, xs))
      + (Math.max.apply(null, ys) - Math.min.apply(null, ys));
  }
  return Math.round(total);
}

function bpPlanPack(order, boardW, boardH, cfgMargin, cfgGap) {
  const left = cfgMargin;
  const right = boardW - cfgMargin;
  const bottom = cfgMargin;
  const top = boardH - cfgMargin;
  const placed = [];
  const skipped = [];
  let cursorX = left;
  let cursorY = top;
  let rowHeight = 0;

  for (const item of order) {
    const cellW = item.w + cfgGap;
    const cellH = item.h + cfgGap;
    if (cursorX > left && cursorX + cellW > right) {
      cursorX = left;
      cursorY -= rowHeight;
      rowHeight = 0;
    }
    if (!item.measurable || cursorX + cellW > right || cursorY - cellH < bottom) {
      skipped.push(item.designator);
      continue;
    }
    placed.push({
      designator: item.designator,
      x: cursorX + item.w / 2 + cfgGap / 2,
      y: cursorY - item.h / 2 - cfgGap / 2
    });
    cursorX += cellW;
    rowHeight = Math.max(rowHeight, cellH);
  }
  return { placed, skipped, margin: cfgMargin, gap: cfgGap };
}

function bpAxisSign(delta, measuredShift) {
  if (Math.abs(measuredShift) <= 1) return 1;
  return measuredShift >= 0 ? 1 : -1;
}

function bpModifyCoordinate(origin, delta, sign) {
  // The EDA handle keeps its pre-move state.  If the axis is inverted, one
  // visual +delta needs a -2*delta command so the accumulated origin lands on
  // the intended coordinate.
  return origin + delta + (sign < 0 ? -2 * delta : 0);
}

function bpRectDistance(box, x, y) {
  const dx = Math.max(box.minX - x, 0, x - box.maxX);
  const dy = Math.max(box.minY - y, 0, y - box.maxY);
  return Math.hypot(dx, dy);
}

function bpOutlineNudge(pos, boardW, boardH, edge) {
  let dx = 0;
  let dy = 0;
  if (pos.y <= edge + 2) dy = 80;
  else if (pos.y >= boardH - edge - 2) dy = -80;
  if (pos.x <= edge + 2) dx = 80;
  else if (pos.x >= boardW - edge - 2) dx = -80;
  return { dx, dy };
}

function bpPushVector(aBox, bBox, amount) {
  const ax = (aBox.minX + aBox.maxX) / 2;
  const ay = (aBox.minY + aBox.maxY) / 2;
  const bx = (bBox.minX + bBox.maxX) / 2;
  const by = (bBox.minY + bBox.maxY) / 2;
  const horizontal = Math.abs(ax - bx) >= Math.abs(ay - by);
  const aDx = horizontal ? (ax >= bx ? amount : -amount) : 0;
  const aDy = horizontal ? 0 : (ay >= by ? amount : -amount);
  return {
    aDx,
    aDy,
    bDx: aDx === 0 ? 0 : -aDx,
    bDy: aDy === 0 ? 0 : -aDy
  };
}

function bpPickSmaller(a, b) {
  const areaA = (a.bbox.maxX - a.bbox.minX) * (a.bbox.maxY - a.bbox.minY);
  const areaB = (b.bbox.maxX - b.bbox.minX) * (b.bbox.maxY - b.bbox.minY);
  return areaA <= areaB ? a : b;
}

function bpPickRelocateTarget(a, b) {
  // Edge connectors (USB, battery holder) should stay on their edge.  Move the
  // non-connector first; if both are connectors, move the larger one (usually
  // the holder) and keep the small edge connector pinned.
  if (!!a.connector !== !!b.connector) return a.connector ? b : a;
  if (a.connector && b.connector) {
    const areaA = (a.bbox.maxX - a.bbox.minX) * (a.bbox.maxY - a.bbox.minY);
    const areaB = (b.bbox.maxX - b.bbox.minX) * (b.bbox.maxY - b.bbox.minY);
    return areaA >= areaB ? a : b;
  }
  return bpPickSmaller(a, b);
}

function bpRelocateCandidates(box, boardW, boardH, edge, step, limit) {
  const candidates = [];
  for (let x = edge; x <= boardW - edge; x += step) {
    for (let y = edge; y <= boardH - edge; y += step) {
      const dx = x - box.minX;
      const dy = y - box.minY;
      candidates.push([dx, dy, Math.abs(dx) + Math.abs(dy)]);
    }
  }
  candidates.sort((p, q) => p[2] - q[2]);
  return candidates.slice(0, limit);
}

function bpAuditParts(parts, boardW, boardH, componentCount) {
  const outside = parts.filter((part) =>
    boardW > 0 && boardH > 0 &&
    (part.minX < 0 || part.minY < 0 || part.maxX > boardW || part.maxY > boardH)
  ).length;
  let overlaps = 0;
  for (let i = 0; i < parts.length; i++) {
    for (let j = i + 1; j < parts.length; j++) {
      if (bpBoxOverlap(parts[i], parts[j])) overlaps += 1;
    }
  }
  const missing = Math.max(0, componentCount - parts.length);
  return { parts, overlaps, outside, missing };
}

// Not every designator that starts with J/SW/DC has a mechanical cavity.  A 2.54
// pin header or a tactile switch sits entirely inside its pad envelope; a Type-C
// receptacle or a battery holder does not, because the plug or cell enters a
// slot outside the pads.  Classify from the footprint/device name when possible
// and keep the designator only as a fallback signal.
function bpConnectorKind(designator, footprint, device) {
  const text = String(footprint || '') + ' ' + String(device || '');
  const upper = text.toUpperCase();
  const slot = /(TYPE[-_ ]?C|MICRO[-_ ]?USB|MINI[-_ ]?USB|USB|DC[-_ ]?(JACK|POWER|SOCKET)|DC0|BATTERY|BAT[-_ ]?HOLDER|18650|CR2032|CR1220|CR2477|SD[-_ ]?CARD|TF[-_ ]?CARD|MICRO[-_ ]?SD|SIM[-_ ]?CARD|HDMI|RJ[-_ ]?45|SMA|BNC|PJ[-_ ]?\d)/;
  if (slot.test(upper)) return 'slot';
  // A pitch like 2.54 or 1.27 appears in plenty of non-connector footprints
  // (LED-TH-2.54, SOP-8 P1.27), so a lead token only counts when the designator
  // itself says connector/switch. Otherwise an LED would be treated as an edge
  // connector and the whole board would stop being centred.
  const named = /^(J|BT|USB|SW|DC|CON|CN|PJ)\d/i.test(String(designator || ''));
  const lead = /(HDR|HEADER|PIN[-_ ]?HEADER|PINHD|2\.54|1\.27|1\.0[-_ ]?MM|PZ[-_ ]?|TACT|PUSH[-_ ]?BUTTON|KEY[-_ ]?SW|SW[-_ ]?SMD|SW[-_ ]?\d)/;
  if (named && lead.test(upper)) return 'lead';
  return named ? 'unknown' : 'part';
}

// Reserve is the extra board area a part needs beyond its measured box.  A
// cavity (or a connector we cannot classify) keeps the conservative 700 that
// earlier runs were tuned with; only a part whose footprint/device text proves
// it is a plain through-hole lead or a tactile switch gets the small allowance.
function bpConnectorReserve(kinds, opts) {
  const cfg = opts || {};
  const has = (kind) => kinds.indexOf(kind) >= 0;
  const height = {
    slot: Number(cfg.slotHeight != null ? cfg.slotHeight : 700),
    unknown: Number(cfg.unknownHeight != null ? cfg.unknownHeight : 700),
    lead: Number(cfg.leadHeight != null ? cfg.leadHeight : 100)
  };
  let reserve = 0;
  let driver = null;
  for (const kind of ['slot', 'unknown', 'lead']) {
    if (has(kind) && height[kind] > reserve) {
      reserve = height[kind];
      driver = kind;
    }
  }
  return {
    height: reserve,
    driver: driver,
    width: Number(cfg.width != null ? cfg.width : 200)
  };
}

function bpConnectorPad(kind, opts) {
  const cfg = opts || {};
  if (kind === 'slot') return Number(cfg.slotPad != null ? cfg.slotPad : 400);
  if (kind === 'unknown') return Number(cfg.unknownPad != null ? cfg.unknownPad : 400);
  if (kind === 'lead') return Number(cfg.leadPad != null ? cfg.leadPad : 100);
  return 0;
}

// Board-size recommendation.  This decides where someone spends money, so it is
// a pure function with fixed inputs in Node: boxes in, a rounded size out.
// Returns null when the current board already fits.
function bpPlanAdvice(boxes, boardW, boardH, cfg) {
  const c = cfg || {};
  const edge = Number(c.edge != null ? c.edge : 150);
  const growth = Number(c.areaGrowth != null ? c.areaGrowth : 1.25);
  const pad = Number(c.areaPad != null ? c.areaPad : 60);
  if (!boxes || !boxes.length || boardW <= 0 || boardH <= 0) return null;

  let maxW = 0;
  let maxH = 0;
  let totalArea = 0;
  const oversize = [];
  let wideOversize = false;
  for (const box of boxes) {
    const w = Math.max(60, box.maxX - box.minX);
    const h = Math.max(60, box.maxY - box.minY);
    maxW = Math.max(maxW, w);
    maxH = Math.max(maxH, h);
    totalArea += (w + pad) * (h + pad);
    const tooWide = w + 2 * edge > boardW;
    const tooTall = h + 2 * edge > boardH;
    if (tooWide || tooTall) {
      oversize.push(box.designator);
      if (tooWide) wideOversize = true;
    }
  }
  const innerW = boardW - 2 * edge;
  const innerH = boardH - 2 * edge;
  const usable = Math.max(1, innerW * innerH);
  const needArea = totalArea * growth;
  if (!oversize.length && needArea <= usable) return null;

  const ratio = boardW / boardH;
  let areaW;
  let areaH;
  if (innerW <= 0 || innerH <= 0) {
    // Degenerate board: the margin alone eats the whole board, so "area
    // shortfall" is meaningless (usable clamps to 1 and the sqrt explodes to
    // hundreds of thousands of mils). Fall back to the area the parts need.
    areaW = Math.sqrt(needArea * ratio);
    areaH = areaW / ratio;
  } else if (needArea > usable && !c.hasCavity) {
    // No cavity part, so nothing constrains the aspect ratio: grow both sides
    // by the area shortfall plus 10% for rounding and routing.
    const scale = Math.sqrt(needArea / usable) * 1.1;
    areaW = boardW * scale;
    areaH = boardH * scale;
  } else {
    areaW = Math.sqrt(needArea * ratio);
    areaH = areaW / ratio;
  }
  const baseW = Math.ceil(Math.max(maxW + 2 * edge, areaW, boardW) / 100) * 100;
  const baseH = Math.ceil(Math.max(maxH + 2 * edge, areaH, boardH) / 100) * 100;
  const reserveW = c.hasCavity && wideOversize
    ? Number(c.reserveWidth != null ? c.reserveWidth : 200)
    : 0;
  const reserveH = Number(c.reserveHeight != null ? c.reserveHeight : 0);
  return {
    reason: oversize.length ? 'oversize' : 'density',
    min_width: baseW + reserveW,
    min_height: baseH + reserveH,
    base_width: baseW,
    base_height: baseH,
    reserve_width: reserveW,
    reserve_height: reserveH,
    oversize: oversize.slice(),
    needed_area: Math.round(needArea),
    usable_area: Math.round(usable)
  };
}
"""
