// ─────────────────────────────────────────────────────────────────────────────
// Interview Flowchart — FigJam Plugin (main thread)
//
// Runs inside FigJam's sandboxed plugin environment.
// Receives flowchart data from the UI (which connects to the backend)
// and creates/updates shapes and connectors on the FigJam canvas.
// ─────────────────────────────────────────────────────────────────────────────

figma.showUI(__html__, { width: 380, height: 520, title: 'Interview Flowchart' });

// Track FigJam nodes by our flowchart ID
// { flowchartId -> figma node id }
const nodeIdMap = {};   // flowchart node id  -> figma ShapeWithText id
const edgeIdMap = {};   // flowchart edge id  -> figma Connector id

// Layout constants (px)
const NODE_W    = 220;
const NODE_H    = 80;
const DEC_SIZE  = 110;  // decision diamond size
const V_GAP     = 70;
const H_GAP     = 80;

// ─────────────────────────────────────────────
// Message handler
// ─────────────────────────────────────────────
figma.ui.onmessage = async (msg) => {
  if (msg.type === 'UPDATE_FLOWCHART') {
    await updateFlowchart(msg.flowchart);
  } else if (msg.type === 'CLEAR') {
    clearAll();
  } else if (msg.type === 'CLOSE') {
    figma.closePlugin();
  }
};

// ─────────────────────────────────────────────
// Main update function
// ─────────────────────────────────────────────
async function updateFlowchart(flowchart) {
  await figma.loadFontAsync({ family: 'Inter', style: 'Regular' });
  await figma.loadFontAsync({ family: 'Inter', style: 'Medium' });

  const positions = computeLayout(flowchart.nodes, flowchart.edges);

  // ── 1. Update / create nodes ──────────────────
  const newNodeIds = new Set(flowchart.nodes.map(n => n.id));

  for (const node of flowchart.nodes) {
    const pos = positions[node.id];
    if (!pos) continue;

    const existingFigmaId = nodeIdMap[node.id];
    let shape = existingFigmaId
      ? figma.getNodeById(existingFigmaId)
      : null;

    if (shape && shape.removed) shape = null;

    if (shape) {
      // Update existing shape
      shape.x = pos.x;
      shape.y = pos.y;
      shape.resize(pos.w, pos.h);
      shape.text.characters = node.label;
      applyNodeStyle(shape, node.type);
    } else {
      // Create new shape
      shape = figma.createShapeWithText();
      shape.x = pos.x;
      shape.y = pos.y;
      shape.resize(pos.w, pos.h);
      shape.text.characters = node.label;
      applyNodeStyle(shape, node.type);
      shape.name = `[flowchart] ${node.id}`;
      // Tooltip / description via setPluginData
      shape.setPluginData('flowchartId', node.id);
      shape.setPluginData('description', node.description || '');
      nodeIdMap[node.id] = shape.id;
    }
  }

  // Remove deleted nodes
  for (const fcId of Object.keys(nodeIdMap)) {
    if (!newNodeIds.has(fcId)) {
      const n = figma.getNodeById(nodeIdMap[fcId]);
      if (n && !n.removed) n.remove();
      delete nodeIdMap[fcId];
    }
  }

  // ── 2. Update / create edges ──────────────────
  const newEdgeIds = new Set(flowchart.edges.map(e => e.id));

  for (const edge of flowchart.edges) {
    const fromFigmaId = nodeIdMap[edge.from];
    const toFigmaId   = nodeIdMap[edge.to];
    if (!fromFigmaId || !toFigmaId) continue;

    const fromNode = figma.getNodeById(fromFigmaId);
    const toNode   = figma.getNodeById(toFigmaId);
    if (!fromNode || !toNode || fromNode.removed || toNode.removed) continue;

    const existingConnId = edgeIdMap[edge.id];
    let connector = existingConnId ? figma.getNodeById(existingConnId) : null;
    if (connector && connector.removed) connector = null;

    if (!connector) {
      connector = figma.createConnector();
      connector.connectorStart = { endpointNodeId: fromNode.id, magnet: 'BOTTOM' };
      connector.connectorEnd   = { endpointNodeId: toNode.id,   magnet: 'TOP'    };
      connector.connectorStartStrokeCap = 'NONE';
      connector.connectorEndStrokeCap   = 'ARROW_LINES';
      connector.strokeWeight = 2;
      connector.strokes = [{ type: 'SOLID', color: { r: 0.42, g: 0.46, b: 0.53 } }];
      connector.name = `[flowchart] edge ${edge.id}`;
      connector.setPluginData('flowchartEdgeId', edge.id);
      edgeIdMap[edge.id] = connector.id;

      // Edge label
      if (edge.label) {
        connector.text.characters = edge.label;
      }
    }
  }

  // Remove deleted edges
  for (const fcEdgeId of Object.keys(edgeIdMap)) {
    if (!newEdgeIds.has(fcEdgeId)) {
      const c = figma.getNodeById(edgeIdMap[fcEdgeId]);
      if (c && !c.removed) c.remove();
      delete edgeIdMap[fcEdgeId];
    }
  }

  // ── 3. Scroll viewport to show the flowchart ──
  const allNodes = [
    ...Object.values(nodeIdMap).map(id => figma.getNodeById(id)),
    ...Object.values(edgeIdMap).map(id => figma.getNodeById(id)),
  ].filter(n => n && !n.removed);

  if (allNodes.length) {
    figma.viewport.scrollAndZoomIntoView(allNodes);
  }
}

// ─────────────────────────────────────────────
// Clear everything this plugin created
// ─────────────────────────────────────────────
function clearAll() {
  for (const id of Object.values(nodeIdMap)) {
    const n = figma.getNodeById(id);
    if (n && !n.removed) n.remove();
  }
  for (const id of Object.values(edgeIdMap)) {
    const n = figma.getNodeById(id);
    if (n && !n.removed) n.remove();
  }
  // Clear maps
  for (const k of Object.keys(nodeIdMap)) delete nodeIdMap[k];
  for (const k of Object.keys(edgeIdMap)) delete edgeIdMap[k];
}

// ─────────────────────────────────────────────
// Apply fill colours / shape type per node type
// ─────────────────────────────────────────────
function applyNodeStyle(shape, type) {
  const colorMap = {
    start:    { r: 0.30, g: 0.69, b: 0.31 },  // green
    end:      { r: 0.96, g: 0.26, b: 0.21 },  // red
    process:  { r: 0.13, g: 0.59, b: 0.95 },  // blue
    decision: { r: 1.00, g: 0.60, b: 0.00 },  // orange
  };
  const shapeTypeMap = {
    start:    'ROUNDED_RECTANGLE',
    end:      'ROUNDED_RECTANGLE',
    process:  'SQUARE',
    decision: 'DIAMOND',
  };

  const color = colorMap[type] || colorMap.process;
  shape.fills = [{ type: 'SOLID', color }];
  shape.shapeType = shapeTypeMap[type] || 'SQUARE';

  // Text colour
  shape.text.fills = [{ type: 'SOLID', color: { r: 1, g: 1, b: 1 } }];
  try {
    shape.text.fontSize = 13;
    shape.text.fontName = { family: 'Inter', style: 'Medium' };
    shape.text.textAlignHorizontal = 'CENTER';
    shape.text.textAlignVertical   = 'CENTER';
  } catch (_) {}
}

// ─────────────────────────────────────────────
// Layout algorithm (Kahn's BFS → levels → positions)
// ─────────────────────────────────────────────
function computeLayout(nodes, edges) {
  if (!nodes.length) return {};

  const adj   = {};
  const inDeg = {};
  nodes.forEach(n => { adj[n.id] = []; inDeg[n.id] = 0; });
  edges.forEach(e => {
    if (adj[e.from]) adj[e.from].push(e.to);
    if (e.to in inDeg) inDeg[e.to]++;
    else inDeg[e.to] = 0;
  });

  // BFS to assign levels
  const level = {};
  const queue = nodes.filter(n => inDeg[n.id] === 0).map(n => n.id);
  queue.forEach(id => (level[id] = 0));

  let qi = 0;
  while (qi < queue.length) {
    const cur = queue[qi++];
    (adj[cur] || []).forEach(next => {
      level[next] = Math.max(level[next] !== undefined ? level[next] : 0, (level[cur] !== undefined ? level[cur] : 0) + 1);
      inDeg[next]--;
      if (inDeg[next] <= 0 && !(next in level)) {
        level[next] = (level[cur] !== undefined ? level[cur] : 0) + 1;
        queue.push(next);
      }
    });
  }
  // Fallback for cyclic nodes
  nodes.forEach(n => { if (!(n.id in level)) level[n.id] = 0; });

  // Group by level
  const byLevel = {};
  nodes.forEach(n => {
    const lvl = level[n.id] !== undefined ? level[n.id] : 0;
    if (!byLevel[lvl]) byLevel[lvl] = [];
    byLevel[lvl].push(n);
  });

  const sortedLevels = Object.keys(byLevel).map(Number).sort((a, b) => a - b);

  // Determine canvas width from widest level
  const maxInLevel = Math.max(...sortedLevels.map(lvl => byLevel[lvl].length));
  const canvasW = Math.max(600, maxInLevel * (NODE_W + H_GAP) - H_GAP + 100);

  const positions = {};
  let y = 100;

  sortedLevels.forEach(lvl => {
    const grp = byLevel[lvl];
    const totalW = grp.length * NODE_W + (grp.length - 1) * H_GAP;
    let x = (canvasW - totalW) / 2;

    grp.forEach(n => {
      const h = n.type === 'decision' ? DEC_SIZE : NODE_H;
      const w = n.type === 'decision' ? DEC_SIZE : NODE_W;
      positions[n.id] = { x, y, w, h };
      x += NODE_W + H_GAP;
    });

    const maxH = Math.max(...grp.map(n => n.type === 'decision' ? DEC_SIZE : NODE_H));
    y += maxH + V_GAP;
  });

  return positions;
}
