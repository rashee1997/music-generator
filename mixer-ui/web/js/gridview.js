// gridview.js - Hackable, responsive SVG/HTML node-and-cable Modular Grid editor ("The Grid") with AI commands.
import { h } from './strip.js';
import { command } from './control.js';

export function createGridView(el, cb) {
  let graph = {
    nodes: [
      { id: 'osc1', type: 'osc_saw', p0: 220, p1: 0, x: 80, y: 80 },
      { id: 'flt1', type: 'svf_lp', p0: 900, p1: 0.7, x: 300, y: 80 },
      { id: 'out1', type: 'out', x: 520, y: 80 },
    ],
    edges: [
      { from: 'osc1', to: 'flt1', port: 0 },
      { from: 'flt1', to: 'out1', port: 0 },
    ],
  };

  function draw() {
    const svgNS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(svgNS, 'svg');
    svg.setAttribute('class', 'gr-cables');
    svg.setAttribute('viewBox', '0 0 800 400');
    const byId = Object.fromEntries(graph.nodes.map((n) => [n.id, n]));
    for (const e of graph.edges) {
      const a = byId[e.from], b = byId[e.to];
      if (!a || !b) continue;
      const line = document.createElementNS(svgNS, 'path');
      const x1 = (a.x || 0) + 120, y1 = (a.y || 0) + 28, x2 = b.x || 0, y2 = (b.y || 0) + 28;
      line.setAttribute('d', `M ${x1} ${y1} C ${(x1 + x2) / 2} ${y1}, ${(x1 + x2) / 2} ${y2}, ${x2} ${y2}`);
      line.setAttribute('stroke', '#58a6ff');
      line.setAttribute('stroke-width', '2');
      line.setAttribute('fill', 'none');
      svg.appendChild(line);
    }
    const boxes = graph.nodes.map((n) => h('div', { class: 'gr-node', style: `left:${n.x || 40}px;top:${n.y || 40}px` },
      h('b', {}, n.id), h('span', { class: 'sub' }, ` ${n.type}`),
      n.p0 != null ? h('div', { class: 'gr-p' }, `p0: ${n.p0}`) : ''));
    el.replaceChildren(h('div', { class: 'gr-canvas' }, svg, ...boxes));
  }

  command('grid.inspect', { help: 'Return current Modular Grid graph JSON', run: () => graph });
  command('grid.add_node', {
    help: 'Add a node to the Modular Grid',
    run: ({ id, type, p0 = 0, p1 = 0, x = 200, y = 160 } = {}) => {
      graph.nodes.push({ id, type, p0, p1, x, y });
      draw();
      if (cb && cb.onChange) cb.onChange(graph);
      return { ok: true };
    },
  });
  command('grid.connect', {
    help: 'Connect two nodes in the Modular Grid',
    run: ({ from, to, port = 0 } = {}) => {
      graph.edges.push({ from, to, port });
      draw();
      if (cb && cb.onChange) cb.onChange(graph);
      return { ok: true };
    },
  });

  return { el, getGraph: () => graph, setGraph(g) { graph = g; draw(); }, draw };
}
