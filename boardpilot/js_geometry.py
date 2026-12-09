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
"""
