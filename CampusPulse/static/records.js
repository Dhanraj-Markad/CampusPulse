const $ = id => document.getElementById(id);
const PER_PAGE = 8;
let page = 0;

function matches() {
  const q = $("find").value.toLowerCase(), event = $("f-eid").value, dept = $("f-dept").value, status = $("f-status").value;
  return DATA.filter(r => (r.roll + " " + r.name).toLowerCase().includes(q) && (!event || String(r.eid) === event)
    && (!dept || r.dept === dept) && (!status || String(r.present) === status));
}

function show() {
  const rows = matches(), pages = Math.max(1, Math.ceil(rows.length / PER_PAGE));
  page = Math.min(Math.max(page, 0), pages - 1);
  const body = $("records");
  body.replaceChildren();
  rows.slice(page * PER_PAGE, (page + 1) * PER_PAGE).forEach(r => {
    const tr = body.insertRow();
    [r.roll, r.name, r.dept, r.sem, r.title].forEach(v => tr.insertCell().textContent = v);
    const tag = document.createElement("span");
    tag.className = "tag " + (r.present ? "ok" : "no");
    tag.textContent = r.present ? "Present" : "Not yet";
    tr.insertCell().append(tag);
    tr.insertCell().textContent = r.out || "-";
    tr.insertCell().textContent = r.by || "-";
    const a = document.createElement("a");
    a.href = "/ticket/" + encodeURIComponent(r.token); a.textContent = "Open";
    tr.insertCell().append(a);
    const form = $("remove").content.firstElementChild.cloneNode(true);
    form.action = `/admin/registrations/${r.reg}/delete`;
    form.onsubmit = () => confirm("Remove this student from the event? Attendance and certificate will be deleted.");
    tr.insertCell().append(form);
  });
  $("count").textContent = `${rows.length} records · ${rows.reduce((n, r) => n + r.present, 0)} present`;
  $("page").textContent = `Page ${page + 1} of ${pages}`;
  $("prev").disabled = page === 0;
  $("next").disabled = page === pages - 1;
  const query = "?" + new URLSearchParams({event: $("f-eid").value, department: $("f-dept").value});
  $("excel").href = "/export/excel" + query;
  $("csv").href = "/export/csv" + query;
}

const wanted = new URLSearchParams(location.search).get("event");
if (wanted) $("f-eid").value = wanted;
["find", "f-eid", "f-dept", "f-status"].forEach(id => $(id).oninput = () => { page = 0; show(); });
$("prev").onclick = () => { page--; show(); };
$("next").onclick = () => { page++; show(); };
show();
