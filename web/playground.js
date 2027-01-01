'use strict';
// Browser-only graph illustration. No RPC, persistence, or real fees.
(() => {
  const $ = (id) => document.getElementById(id),
    stage = $('stage'),
    svg = $('wires'),
    plane = $('plane'),
    say = (text) => ($('msg').textContent = text);
  let nodes = [],
    edges = [],
    sel = '1',
    stack = [],
    counter = 0,
    linking = false,
    source = null,
    route = [],
    panX = 0,
    panY = 0,
    z = 1,
    gesture = null,
    frame = 0;
  const node = (id) => nodes.find((n) => n.id === id),
    edge = (id) => edges.find((e) => e.id === id),
    online = (e) => e.on && node(e.a).on && node(e.b).on,
    incident = (e, id) => e.a === id || e.b === id,
    other = (e, id) => (e.a === id ? e.b : e.a);
  function save() {
    stack.push(JSON.stringify([nodes, edges, sel, $('start').value, $('end').value, layoutIndex]));
    if (stack.length > 60) stack.shift();
    $('undo').disabled = false;
  }
  function join(a, b, cost = 1) {
    edges.push({a, b, cost, id: 'l' + counter++, on: true});
  }
  function make(name, x, y) {
    let id = '' + counter++;
    nodes.push({id, name, x, y, on: true});
    return id;
  }
  function preset(i) {
    nodes = [];
    edges = [];
    counter = 0;
    const names = ['Alice', 'Atlas', 'Ember', 'Iris', 'Delta', 'Bob'];
    if (i === 0) {
      [
        [95, 278],
        [335, 108],
        [335, 445],
        [615, 108],
        [615, 445],
        [855, 278],
      ].forEach(([x, y], i) => make(names[i], x, y));
      [
        [0, 1, 1],
        [0, 2, 2],
        [1, 3, 1],
        [2, 4, 2],
        [3, 5, 1],
        [4, 5, 1],
        [1, 2, 3],
        [3, 4, 3],
        [1, 4, 4],
      ].forEach(([a, b, c]) => join('' + a, '' + b, c));
    } else if (i !== 3) {
      for (let j = 0; j < 7; j++) make(names[j] || 'Vale', 0, 0);
      circle(i === 1);
      for (let j = 1; j < 7; j++) join(i === 1 ? '0' : '' + (j - 1), '' + j);
      if (i === 2) join('6', '0');
    }
    sel = nodes[1]?.id || '';
    stopLink();
    render();
    $('start').value = '0';
    $('end').value = '5';
    fit();
  }
  function circle(hub = false) {
    const count = nodes.length - Number(hub);
    nodes.forEach((n, i) => {
      let a = (2 * Math.PI * (i - Number(hub))) / Math.max(1, count),
        r = Math.max(240, count * 32);
      n.x = hub && i === 0 ? 470 : 470 + 1.38 * r * Math.cos(a);
      n.y = hub && i === 0 ? 280 : 280 + r * Math.sin(a);
    });
  }
  function transform() {
    plane.style.transform = `translate(${panX}px,${panY}px) scale(${z})`;
    plane.style.setProperty('--label-scale', Math.min(2.25, Math.max(1, 0.72 / z)));
    $('zoom').textContent = Math.round(z * 100) + '%';
  }
  function fit() {
    if (!nodes.length) {
      panX = panY = 0;
      z = 1;
      return transform();
    }
    let xs = nodes.map((n) => n.x),
      ys = nodes.map((n) => n.y),
      x = Math.min(...xs),
      y = Math.min(...ys),
      X = Math.max(...xs),
      Y = Math.max(...ys);
    z = Math.min(
      1.45,
      (stage.clientWidth - 14) / (X - x + 190),
      (stage.clientHeight - 85) / (Y - y + 185)
    );
    panX = (stage.clientWidth - z * (x + X)) / 2;
    panY = (stage.clientHeight - z * (y + Y + 30)) / 2 - 6;
    transform();
  }
  function zoom(f, x = stage.clientWidth / 2, y = stage.clientHeight / 2) {
    let s = Math.max(0.12, Math.min(2.8, z * f));
    panX = x - ((x - panX) * s) / z;
    panY = y - ((y - panY) * s) / z;
    z = s;
    transform();
  }
  function stopLink() {
    linking = false;
    source = null;
    $('connect').setAttribute('aria-pressed', false);
    $('hint').textContent = 'Drag nodes or the grid · Select a cable to edit';
  }
  function cancel() {
    if (route.length) say('Trace again to check your updated network.');
    cancelAnimationFrame(frame);
    route = [];
    $('trace').textContent = '';
  }
  function shape(tag, attrs) {
    let e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (let [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    svg.append(e);
    return e;
  }
  function draw() {
    svg.replaceChildren();
    for (let e of edges) {
      let a = node(e.a),
        b = node(e.b),
        d = `M${a.x} ${a.y} L${b.x} ${b.y}`,
        on = online(e),
        lit = route.includes(e.id);
      shape('path', {
        d,
        class: 'hit',
        fill: 'none',
        'data-edge': e.id,
      });
      shape('path', {
        d,
        class:
          'wire' + (on ? '' : ' off') + (sel === e.id ? ' chosen' : '') + (lit ? ' route' : ''),
      });
      let x = (a.x + b.x) / 2,
        y = (a.y + b.y) / 2;
      let g = shape('g', {
        transform: `translate(${x} ${y})`,
        'pointer-events': 'none',
      });
      g.append(
        shape('rect', {
          x: -25,
          y: -15,
          width: 50,
          height: 30,
          rx: 14,
          fill: 'var(--board)',
          stroke: lit ? 'var(--violet)' : on ? 'var(--rack-outline)' : 'var(--amber)',
        })
      );
      let t = shape('text', {
        'text-anchor': 'middle',
        y: 6,
        fill: on ? 'var(--ink)' : 'var(--amber)',
        'font-size': 19,
      });
      t.textContent = on ? e.cost : '×';
      g.append(t);
    }
    for (let n of nodes) {
      let el = $('s' + n.id);
      el.style.left = n.x + 'px';
      el.style.top = n.y + 'px';
      el.className = 'station' + (sel === n.id ? ' sel' : '') + (!n.on ? ' dim' : '');
      el.setAttribute('aria-pressed', sel === n.id);
    }
  }
  function options(id, data) {
    const el = $(id),
      old = el.value;
    el.replaceChildren(...data.map(([value, label]) => new Option(label, value)));
    if (data.some((d) => d[0] === old)) el.value = old;
  }
  function inspect() {
    let n = node(sel),
      e = edge(sel);
    $('selection').value = sel;
    $('tag').textContent = n ? 'NODE' : e ? 'LINK' : 'EMPTY MAP';
    $('renameBox').hidden = !n;
    $('costBox').hidden = !e;
    $('toggle').disabled = $('remove').disabled = !n && !e;
    $('toggle').textContent = n
      ? n.on
        ? 'Switch off'
        : 'Switch on'
      : e?.on
        ? 'Cut link'
        : 'Restore';
    $('details').textContent = n
      ? `${n.on ? 'On' : 'Off'} · ${edges.filter((l) => incident(l, sel) && online(l)).length} usable links`
      : e
        ? online(e)
          ? 'Linked in both directions'
          : e.on
            ? 'Endpoint switched off'
            : 'Link interrupted'
        : 'Add a node to start building.';
    if (n) $('rename').value = n.name;
    if (e) $('cost').value = e.cost;
    $('summary').textContent =
      `${nodes.length} nodes · ${edges.length} links · ${edges.filter(online).length} usable`;
    $('swap').disabled = $('play').disabled = $('connect').disabled = nodes.length < 2;
    $('undo').disabled = !stack.length;
    draw();
  }
  function render() {
    cancel();
    const set = nodes.map((n) => [n.id, n.name]);
    options('start', set);
    options('end', set);
    options(
      'selection',
      set.concat(edges.map((e) => [e.id, node(e.a).name + ' ↔ ' + node(e.b).name]))
    );
    $('hosts').replaceChildren();
    for (let n of nodes) {
      let b = document.createElement('button');
      b.id = 's' + n.id;
      b.dataset.id = n.id;
      const rack = document.createElement('span');
      rack.className = 'rack';
      rack.setAttribute('aria-hidden', 'true');
      for (const tag of ['i', 'i', 'i', 'b']) rack.append(document.createElement(tag));
      const alias = document.createElement('span');
      alias.className = 'alias';
      b.append(rack, alias);
      b.querySelector('b').textContent = n.name[0].toUpperCase();
      alias.textContent = n.name + (n.on ? '' : ' · Off');
      b.onclick = (event) => {
        if (event.detail === 0) pick(n.id);
      };
      b.onkeydown = (ev) => {
        let vec = {
          ArrowUp: [0, -15],
          ArrowDown: [0, 15],
          ArrowLeft: [-15, 0],
          ArrowRight: [15, 0],
        }[ev.key];
        if (vec) {
          ev.preventDefault();
          save();
          cancel();
          n.x += vec[0];
          n.y += vec[1];
          draw();
        }
      };
      $('hosts').append(b);
    }
    inspect();
  }
  function pick(id) {
    if (linking && node(id)) {
      if (!source) {
        source = sel = id;
        $('hint').textContent = 'Now choose a different node';
        inspect();
        return;
      }
      if (source === id) return;
      let existing = edges.find((e) => incident(e, id) && incident(e, source));
      if (existing) sel = existing.id;
      else {
        save();
        join(source, id);
        sel = edges.at(-1).id;
      }
      stopLink();
      render();
      say(existing ? 'This link already exists.' : 'Link added. Adjust its cost in the inspector.');
      return;
    }
    sel = id;
    inspect();
  }
  stage.onpointerdown = (e) => {
    if (e.button !== 0 || e.target.closest('.tools')) return;
    let id = e.target.closest('[data-id]')?.dataset.id,
      l = e.target.dataset.edge;
    if (l) {
      stopLink();
      pick(l);
      return;
    }
    stage.setPointerCapture(e.pointerId);
    gesture = {
      id,
      x: e.clientX,
      y: e.clientY,
      X: id ? node(id).x : panX,
      Y: id ? node(id).y : panY,
    };
  };
  stage.onpointermove = (e) => {
    let g = gesture;
    if (!g) return;
    let x = e.clientX - g.x,
      y = e.clientY - g.y;
    if (!g.moved && Math.hypot(x, y) < 4) return;
    if (g.id) {
      if (!g.moved) {
        save();
        cancel();
        sel = g.id;
        inspect();
      }
      node(g.id).x = g.X + x / z;
      node(g.id).y = g.Y + y / z;
      draw();
    } else {
      panX = g.X + x;
      panY = g.Y + y;
      transform();
    }
    g.moved = true;
  };
  stage.onpointerup = () => {
    let g = gesture;
    gesture = null;
    if (g?.id && !g.moved) pick(g.id);
  };
  stage.onpointercancel = () => (gesture = null);
  stage.onwheel = (e) => {
    e.preventDefault();
    let r = stage.getBoundingClientRect();
    zoom(e.deltaY < 0 ? 1.13 : 1 / 1.13, e.clientX - r.left, e.clientY - r.top);
  };
  $('plus').onclick = () => zoom(1.2);
  $('minus').onclick = () => zoom(1 / 1.2);
  $('fit').onclick = fit;
  $('arrange').onclick = () => {
    save();
    circle();
    render();
    fit();
  };
  $('selection').onchange = (e) => pick(e.target.value);
  $('connect').onclick = () => {
    if (linking) return stopLink();
    linking = true;
    $('connect').setAttribute('aria-pressed', true);
    $('hint').textContent = 'Choose two nodes to link · Esc cancels';
  };
  document.onkeydown = (e) => {
    if (e.key === 'Escape') stopLink();
  };
  let layoutIndex = 0;
  $('layout').onchange = (e) => {
    save();
    layoutIndex = e.target.selectedIndex;
    preset(layoutIndex);
    say('Example changed. Undo restores your last sketch.');
  };
  $('undo').onclick = () => {
    let from, to;
    [nodes, edges, sel, from, to, layoutIndex] = JSON.parse(stack.pop());
    counter = Math.max(
      counter,
      ...nodes.map((n) => +n.id + 1),
      ...edges.map((e) => +e.id.slice(1) + 1)
    );
    $('layout').selectedIndex = layoutIndex;
    stopLink();
    render();
    $('start').value = from;
    $('end').value = to;
    fit();
    say('Last edit undone.');
  };
  // Look for space near the viewport center without hiding a cable or its cost.
  function freePoint() {
    const centerX = (stage.clientWidth / 2 - panX) / z;
    const centerY = (stage.clientHeight / 2 - panY) / z;
    const cables = edges.map((e) => [node(e.a), node(e.b)]);
    for (let i = 0; i < 200; i++) {
      const radius = 55 * Math.sqrt(i);
      const x = centerX + radius * Math.cos(i * 2.4);
      const y = centerY + radius * Math.sin(i * 2.4);
      if (nodes.some((n) => Math.hypot(x - n.x, y - n.y) < 170)) continue;
      const blocked = cables.some(([a, b]) => {
        const dx = b.x - a.x,
          dy = b.y - a.y;
        const projection = ((x - a.x) * dx + (y - a.y) * dy) / (dx * dx + dy * dy || 1);
        const t = Math.max(0, Math.min(1, projection));
        return Math.hypot(x - a.x - t * dx, y - a.y - t * dy) < 115;
      });
      if (!blocked) return {x, y};
    }
    return {x: Math.max(centerX, ...nodes.map((n) => n.x)) + 200, y: centerY};
  }

  $('add').onclick = () => {
    save();
    stopLink();
    const {x, y} = freePoint();
    let number = nodes.length + 1;
    while (nodes.some((n) => n.name === `Node ${number}`)) number++;
    sel = make(`Node ${number}`, x, y);
    render();
    if (nodes.length === 2) $('end').value = sel;
    fit();
    say('Drag your node into place. Use Link nodes to wire it up.');
  };
  $('rename').onchange = (e) => {
    let name = e.target.value.trim();
    if (!name || nodes.some((n) => n.name === name && n.id !== sel)) {
      say('Choose a unique name.');
      return inspect();
    }
    save();
    node(sel).name = name;
    render();
  };
  $('cost').onchange = (e) => {
    if (!e.target.value || !e.target.checkValidity()) {
      say('Use a whole number from 1 to 9999.');
      return inspect();
    }
    save();
    edge(sel).cost = Number(e.target.value);
    render();
    say('Cost changed. Trace again to compare.');
  };
  $('toggle').onclick = () => {
    save();
    let target = node(sel) || edge(sel);
    target.on = !target.on;
    render();
    say('Map updated. Trace again to check connectivity.');
  };
  $('remove').onclick = () => {
    save();
    stopLink();
    nodes = nodes.filter((n) => n.id !== sel);
    edges = edges.filter((e) => e.id !== sel && !incident(e, sel));
    sel = nodes[0]?.id || '';
    render();
    say('Removed from the sketch. Undo to restore.');
  };
  $('start').onchange = $('end').onchange = () => {
    cancel();
    draw();
  };
  $('swap').onclick = () => {
    const from = $('start'),
      to = $('end');
    [from.value, to.value] = [to.value, from.value];
    cancel();
    draw();
    say('Endpoints swapped. Trace the reverse path.');
  };
  $('play').onclick = () => {
    cancel();
    stopLink();
    draw();
    let a = $('start').value,
      b = $('end').value;
    if (a === b) return say('Choose two different nodes.');
    if (!node(a).on || !node(b).on) return say('Switch both endpoints on to trace a path.');
    let queue = [{ids: [a], cost: 0, links: []}],
      seen = new Set();
    while (queue.length) {
      queue.sort((x, y) => x.cost - y.cost);
      let cur = queue.shift(),
        id = cur.ids.at(-1);
      if (seen.has(id)) continue;
      seen.add(id);
      if (id === b) {
        route = cur.links;
        draw();
        $('trace').textContent = cur.ids.map((k) => node(k).name).join(' → ');
        say(
          `${cur.links.length} hops · ${cur.cost} cost points. Change a link to try another path.`
        );
        if (!matchMedia('(prefers-reduced-motion: reduce)').matches) animate(cur.ids);
        return;
      }
      for (let l of edges.filter((e) => incident(e, id) && online(e)))
        queue.push({
          ids: [...cur.ids, other(l, id)],
          links: [...cur.links, l.id],
          cost: cur.cost + l.cost,
        });
    }
    say('No path. Restore a link or connect another node.');
  };
  function animate(ids) {
    let t0 = performance.now(),
      dots = Array.from({length: 10}, (_, i) =>
        shape('circle', {
          r: 12 - i,
          opacity: 1 - i / 10,
          fill: i ? 'var(--violet)' : 'var(--white)',
          class: 'pulse',
        })
      );
    function step(t) {
      let phase = (t - t0) / 330;
      dots.forEach((dot, i) => {
        let q = Math.max(0, Math.min(ids.length - 1, phase - i * 0.017)),
          j = Math.min(ids.length - 2, Math.floor(q)),
          a = node(ids[j]),
          b = node(ids[j + 1]);
        for (let k of ['x', 'y']) dot.setAttribute('c' + k, a[k] + (b[k] - a[k]) * (q - j));
      });
      if (phase < ids.length - 0.8) frame = requestAnimationFrame(step);
      else dots.forEach((d) => d.remove());
    }
    step(t0);
  }
  new ResizeObserver(fit).observe(stage);
  preset(0);
})();
