const $ = id => document.getElementById(id);
const KEYS = ["eid", "dept", "type", "sem"];
const COLORS = ["#b9a7f5", "#f7b2cc", "#ffcb9a", "#a8e0c4", "#a9d4f5", "#f8e29a", "#f5aaaa", "#a5dede"];
const sum = rows => rows.reduce((n, r) => n + r.present, 0);

function group(rows, key) {
  const out = new Map();
  rows.forEach(r => { if (!out.has(r[key])) out.set(r[key], []); out.get(r[key]).push(r); });
  return out;
}
const filtered = () => DATA.filter(r => KEYS.every(k => !$("f-" + k).value || String(r[k]) === $("f-" + k).value));

function draw(id, traces, extra = {}) {
  const dark = document.documentElement.dataset.theme === "dark";
  const grid = dark ? "rgba(255,255,255,.08)" : "rgba(0,0,0,.08)";
  const layout = Object.assign({
    height: 215, margin: {t: 15, r: 10, b: 35, l: 32}, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: {color: dark ? "#e4e2f5" : "#334155", family: "Rubik, Segoe UI, sans-serif", size: 11},
    showlegend: false, barcornerradius: 8
  }, extra);
  ["xaxis", "yaxis"].forEach(k => layout[k] = Object.assign({gridcolor: grid, zerolinecolor: grid}, layout[k]));
  return Plotly.react("c-" + id, traces, layout, {responsive: true, displayModeBar: false});
}

// clicking a chart sets a filter; clicking again removes it
function clickFilter(id, key, pick) {
  const el = $("c-" + id);
  if (el.dataset.bound) return;
  el.dataset.bound = 1;
  el.on("plotly_click", e => {
    const value = String(pick(e.points[0]));
    $("f-" + key).value = $("f-" + key).value === value ? "" : value;
    setTimeout(render, 0);
  });
}
const paint = (names, all) => names.map(n => COLORS[Math.max(all.indexOf(n), 0) % COLORS.length]);
const ALL_DEPTS = [...new Set(DATA.map(r => r.dept))], ALL_TYPES = [...new Set(DATA.map(r => r.type))];

function charts(rows) {
  const depts = [...group(rows, "dept")], turnout = rows.length ? Math.round(sum(rows) * 100 / rows.length) : 0;
  draw("dept", [{type: "pie", hole: .6, labels: depts.map(d => d[0]), values: depts.map(d => d[1].length),
    marker: {colors: paint(depts.map(d => d[0]), ALL_DEPTS)}, textinfo: "percent", pull: .02, insidetextfont: {color: "#3b3a55"},
    hovertemplate: "%{label}: %{value} registrations<extra></extra>"}],
    {showlegend: true, legend: {orientation: "h", y: -.05}, margin: {t: 10, r: 5, b: 10, l: 5},
     annotations: [{text: "<b>" + turnout + "%</b><br>came", showarrow: false, font: {size: 15}}]})
    .then(() => clickFilter("dept", "dept", p => p.label));

  const types = [...group(rows, "type")];
  draw("type", [{type: "bar", x: types.map(t => t[0]), y: types.map(t => Math.round(sum(t[1]) * 100 / t[1].length)),
    marker: {color: paint(types.map(t => t[0]), ALL_TYPES)}, texttemplate: "%{y}%", textposition: "outside",
    hovertemplate: "%{x}: %{y}% turnout<extra></extra>"}], {yaxis: {range: [0, 118]}})
    .then(() => clickFilter("type", "type", p => p.x));

  const sems = [...group(rows, "sem")].sort((a, b) => a[0] - b[0]);
  const dark = document.documentElement.dataset.theme === "dark";
  draw("sem", [{type: "barpolar", theta: sems.map(s => "Sem " + s[0]), r: sems.map(s => s[1].length),
    width: sems.map(() => 360 / Math.max(sems.length, 3) * .9),
    marker: {color: sems.map(s => COLORS[s[0] - 1])}, hovertemplate: "%{theta}: %{r} registrations<extra></extra>"}],
    {margin: {t: 25, r: 30, b: 25, l: 30}, polar: {bgcolor: "rgba(0,0,0,0)",
      radialaxis: {showticklabels: false, ticks: "", showline: false, gridcolor: dark ? "#4a4866" : "#ddd"},
      angularaxis: {type: "category", showline: false, gridcolor: dark ? "#4a4866" : "#ddd"}}})
    .then(() => clickFilter("sem", "sem", p => p.theta.replace("Sem ", "")));

  const ids = [...group(rows, "eid").keys()], list = EVENTS.filter(e => ids.includes(e.id)).slice(-8);
  const names = list.map(e => (e.title.length > 12 ? e.title.slice(0, 11) + "…" : e.title) + " #" + e.id);
  draw("event", [["Registered", "registered", "#cabdf7"], ["Present", "attended", "#96d9b8"]]
    .map(([name, key, color]) => ({type: "bar", name, x: names, y: list.map(e => rows.filter(r => r.eid === e.id && (key === "registered" || r.present)).length),
      marker: {color}, customdata: list.map(e => e.id)})),
    {showlegend: true, legend: {orientation: "h", y: 1.2}, margin: {t: 15, r: 5, b: 55, l: 32}})
    .then(() => clickFilter("event", "eid", p => p.customdata));

  const byDate = group(rows, "date"), days = [...byDate.keys()].sort();
  draw("time", [["Registered", d => byDate.get(d).length, "#ef9fbe", "rgba(247,178,204,.35)"],
                ["Present", d => sum(byDate.get(d)), "#7fc4e8", "rgba(169,212,245,.45)"]]
    .map(([name, value, color, fill]) => ({type: "scatter", mode: "lines+markers", name, x: days, y: days.map(value),
      fill: "tozeroy", fillcolor: fill, line: {color, width: 3, shape: "spline", smoothing: .6}, marker: {size: 8}})),
    {showlegend: true, legend: {orientation: "h", y: 1.2}, hovermode: "x unified", xaxis: {type: "category", nticks: 5}, yaxis: {rangemode: "tozero"}});

  const sunIds = [], labels = [], parents = [], values = [], colors = [];
  depts.forEach(([dept, list]) => {
    sunIds.push(dept); labels.push(dept); parents.push(""); values.push(list.length); colors.push(COLORS[ALL_DEPTS.indexOf(dept) % COLORS.length]);
    group(list, "type").forEach((sub, type) => {
      sunIds.push(dept + "/" + type); labels.push(type); parents.push(dept); values.push(sub.length);
      colors.push(COLORS[(ALL_TYPES.indexOf(type) + 3) % COLORS.length]);
    });
  });
  draw("sun", [{type: "sunburst", ids: sunIds, labels, parents, values, branchvalues: "total", marker: {colors},
    insidetextorientation: "radial", insidetextfont: {color: "#3b3a55"}, hovertemplate: "%{label}: %{value}<extra></extra>"}], {margin: {t: 5, r: 5, b: 5, l: 5}});
}

function render() {
  const rows = filtered(), present = sum(rows), total = rows.length;
  const stats = {total, present, absent: total - present, turnout: total ? Math.round(present * 100 / total) : 0};
  Object.entries(stats).forEach(([k, end]) => {  // numbers count up or down
    const el = $("k-" + k), start = Number(el.textContent) || 0;
    let step = 0;
    clearInterval(el.timer);
    el.timer = setInterval(() => {
      el.textContent = Math.round(start + (end - start) * ++step / 20);
      if (step >= 20) clearInterval(el.timer);
    }, 20);
  });
  charts(rows);
}

KEYS.forEach(k => $("f-" + k).onchange = render);
$("reset").onclick = () => { KEYS.forEach(k => $("f-" + k).value = ""); render(); };
document.addEventListener("themechange", render);
render();
