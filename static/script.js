// =================================================================
//  script.js  -  all the JavaScript for LeaveDesk
//
//  The whole app is ONE page (index.html) with 5 "screens":
//  login, register, student, faculty and hod.
//  When the page opens, start() (at the very bottom) asks the backend
//  who is logged in and shows the right screen.
//
//  Sections in this file:
//    1. Helpers used everywhere
//    2. Login screen
//    3. Register screen
//    4. Student dashboard
//    5. Faculty dashboard
//    6. HOD dashboard
//    7. Starting the app
// =================================================================

let me = null;       // details of the person who is logged in



// ==================================================================
//  1. HELPERS USED EVERYWHERE
// ==================================================================

// talk to the Flask backend. Returns the JSON reply, or throws an error with the message.
async function api(url, options = {}) {
  if (options.json) {
    options.method = options.method || "POST";
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(options.json);
  }
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && !url.includes("/api/login")) {
      location.reload();             // session expired -> back to login
    }
    throw new Error(data.error || "Something went wrong");
  }
  return data;
}

// little message at the bottom of the screen
function toast(msg, isError = false) {
  let t = document.getElementById("toast");
  if (!t) {
    t = document.createElement("div");
    t.id = "toast";
    document.body.appendChild(t);
  }
  t.textContent = msg;
  t.className = isError ? "err" : "";
  t.style.display = "block";
  clearTimeout(t.timer);
  t.timer = setTimeout(() => (t.style.display = "none"), 3500);
}

// so that text typed by users can't break our html
function esc(text) {
  const d = document.createElement("div");
  d.textContent = text == null ? "" : text;
  return d.innerHTML;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// "2026-12-02" -> "02 Dec 2026"
function niceDate(iso) {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d} ${MONTHS[+m - 1]} ${y}`;
}

function dateRange(from, to) {
  return from === to ? niceDate(from) : `${niceDate(from)} – ${niceDate(to)}`;
}

function statusTag(status) {
  const words = { Pending: "Pending", Recommended: "With HOD", Approved: "Approved",
                  Rejected: "Rejected", Cancelled: "Cancelled" };
  return `<span class="tag ${status}">${words[status] || status}</span>`;
}

function attendanceBar(percent) {
  const cls = percent < 75 ? "low" : percent < 80 ? "mid" : "";
  return `<div class="bar"><i class="${cls}" style="width:${Math.min(percent, 100)}%"></i></div>`;
}

const URGENCY = ["", "Low", "Normal", "High", "Emergency"];

function urgencyMeter(level) {
  return `<div class="meter l${level}"><b></b><b></b><b></b><b></b></div>
          <div class="meter-text">${URGENCY[level]}</div>`;
}

// show one screen (login / register / student / faculty / hod) and hide the rest
function showScreen(name) {
  document.querySelectorAll(".screen").forEach(s => s.classList.toggle("show", s.id === "screen-" + name));
  window.scrollTo(0, 0);
}

// tabs inside a dashboard: buttons with data-tab="xyz" show the div with id="xyz"
function setupTabs() {
  document.querySelectorAll(".tabs button").forEach(btn => {
    btn.addEventListener("click", () => showTab(btn.dataset.tab));
  });
}
function showTab(id) {
  const screen = document.getElementById(id).closest(".screen");
  screen.querySelectorAll(".tabs button").forEach(b => b.classList.toggle("active", b.dataset.tab === id));
  screen.querySelectorAll(".tab").forEach(t => t.classList.toggle("show", t.id === id));
}

async function logout() {
  await api("/api/logout", { method: "POST" });
  location.reload();        // page reloads and shows the login screen again
}

// ---------------- notifications bell ----------------
async function loadNotifications() {
  const data = await api("/api/notifications");
  const count = document.querySelector(".bell .count");
  count.textContent = data.unread;
  count.style.display = data.unread ? "inline" : "none";

  let html = "";
  if (data.reminders.length) {
    html += "<h4>Reminders</h4>";
    data.reminders.forEach(r => (html += `<div class="item reminder">${esc(r)}</div>`));
  }
  html += "<h4>Notifications</h4>";
  if (!data.items.length) html += `<div class="item muted">Nothing yet.</div>`;
  data.items.forEach(n => {
    html += `<div class="item ${n.is_read ? "" : "unread"} ${n.kind}">
               ${esc(n.message)}<small>${esc(n.created_at)}</small></div>`;
  });
  document.getElementById("notifPanel").innerHTML = html;
  return data;
}

function setupBell() {
  const bell = document.querySelector(".bell");
  const panel = document.getElementById("notifPanel");
  bell.addEventListener("click", async () => {
    panel.classList.toggle("open");
    if (panel.classList.contains("open")) {
      await api("/api/notifications/read", { method: "POST" });
      document.querySelector(".bell .count").style.display = "none";
    } else {
      loadNotifications();
    }
  });
  loadNotifications();
  setInterval(loadNotifications, 30000);     // check for new ones every 30 sec
}

// show the reminders as a yellow box on the dashboard as well
function showReminders(boxId, reminders) {
  const box = document.getElementById(boxId);
  if (!reminders.length) {
    box.style.display = "none";
    return;
  }
  box.style.display = "block";
  box.innerHTML = "<b>Reminders</b><ul>" + reminders.map(r => `<li>${esc(r)}</li>`).join("") + "</ul>";
}


// ==================================================================
//  2. LOGIN SCREEN
// ==================================================================

let loginRole = "student";

const idText = {
  student: ["Roll number", "e.g. CSE/22/001"],
  faculty: ["Employee ID", "e.g. F101"],
  hod: ["HOD ID", "e.g. H01"],
};

// switching between Student / Faculty / HOD
document.querySelectorAll("#loginRoles button").forEach(btn => {
  btn.addEventListener("click", () => {
    loginRole = btn.dataset.role;
    document.querySelectorAll("#loginRoles button").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("idLabel").textContent = idText[loginRole][0];
    document.getElementById("userId").placeholder = idText[loginRole][1];
  });
});

document.getElementById("loginForm").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    await api("/api/login", {
      json: {
        role: loginRole,
        user_id: document.getElementById("userId").value,
        password: document.getElementById("password").value,
      },
    });
    location.reload();        // reload -> start() at the bottom opens the right dashboard
  } catch (err) {
    toast(err.message, true);
  }
});


// ==================================================================
//  3. REGISTER SCREEN
// ==================================================================

let regRole = "student";

// show only the fields for the chosen role
document.querySelectorAll("#regRoles button").forEach(btn => {
  btn.addEventListener("click", () => {
    regRole = btn.dataset.role;
    document.querySelectorAll("#regRoles button").forEach(b => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".part").forEach(p => {
      p.style.display = p.dataset.for === regRole ? "block" : "none";
    });
  });
});

// fill the "subject you teach" dropdown from the database
async function loadSubjects() {
  const subjects = await api("/api/subjects");
  document.getElementById("subjectSelect").innerHTML = subjects
    .map(s => `<option value="${s.code}">${s.code} – ${esc(s.name)} (${s.branch}, Sem ${s.semester})</option>`)
    .join("");
}

document.getElementById("regForm").addEventListener("submit", async e => {
  e.preventDefault();

  // collect values only from the visible part + password boxes
  const data = { role: regRole };
  const visible = document.querySelector(`.part[data-for="${regRole}"]`);
  visible.querySelectorAll("input, select").forEach(el => (data[el.name] = el.value.trim()));
  data.password = e.target.password.value;

  if (data.password !== e.target.password2.value) {
    toast("Passwords do not match.", true);
    return;
  }
  if (data.phone && !/^[0-9]{10}$/.test(data.phone)) {
    toast("Mobile number should be 10 digits.", true);
    return;
  }

  try {
    const res = await api("/api/register", { json: data });
    toast(res.message);
    setTimeout(() => showScreen("login"), 1500);
  } catch (err) {
    toast(err.message, true);
  }
});


// ==================================================================
//  4. STUDENT DASHBOARD
// ==================================================================

let dash = null;        // data from /api/student/dashboard

const TYPE_HINTS = {
  "Medical Leave": "Attach the doctor's certificate. If you don't have it now, you can upload it later.",
  "Medical Emergency": "Will be treated as urgent. Upload hospital papers when you can.",
  "Family Emergency": "Will be treated as urgent and sent to the HOD as well.",
  "Personal Leave": "Apply at least 2 days before. No document needed.",
  "Event / Competition": "Attach the invitation / selection letter.",
  "Duty Leave (college work)": "For college fests, NSS, sports etc. Attach the letter from the faculty in charge.",
  "Other": "Write the reason clearly.",
};

async function startStudent() {
  document.getElementById("whoSub").textContent = `${me.roll_no} · ${me.branch} Sem ${me.semester}`;
  document.getElementById("contact").value = me.guardian_phone;
  setupForm();
  await loadDashboard();
}

async function loadDashboard() {
  dash = await api("/api/student/dashboard");
  const att = dash.attendance;

  // --- top cards ---
  document.getElementById("overallAtt").textContent = att.subjects.length ? att.overall + "%" : "N/A";
  const short = att.subjects.filter(s => s.percent < dash.min_attendance);
  document.getElementById("attNote").innerHTML = !att.subjects.length
    ? "Attendance not uploaded for your semester yet."
    : short.length
      ? `<span class="red-text">Short in ${short.length} subject(s)</span>`
      : `<span class="green-text">Above 75% in all subjects</span>`;

  document.getElementById("usedDays").textContent = dash.leave_used;
  document.getElementById("maxDays").textContent = dash.leave_max;
  const usedPct = Math.min(100, (dash.leave_used * 100) / dash.leave_max);
  const usedBar = document.getElementById("usedBar");
  usedBar.style.width = usedPct + "%";
  usedBar.className = usedPct > 80 ? "low" : usedPct > 50 ? "mid" : "";

  const count = s => dash.leaves.filter(l => l.status === s).length;
  document.getElementById("appCount").textContent = dash.leaves.length;
  document.getElementById("appBreakup").textContent =
    `${count("Approved")} approved · ${count("Pending") + count("Recommended")} pending · ${count("Rejected")} rejected`;

  // --- attendance table ---
  document.getElementById("attTable").innerHTML = att.subjects.length
    ? att.subjects.map(s => `
        <tr class="${s.percent < dash.min_attendance ? "short" : ""}">
          <td>${esc(s.subject_name)}<br><small>${s.subject_code} · ${s.days.replaceAll(",", ", ")}</small></td>
          <td>${s.attended} / ${s.total}</td>
          <td>${attendanceBar(s.percent)}</td>
          <td class="right">${s.percent}%</td>
        </tr>`).join("")
    : `<tr><td colspan="4" class="empty">No attendance records yet.</td></tr>`;

  // --- profile ---
  document.getElementById("profile").innerHTML = `
    <span>Roll no.</span><span>${esc(me.roll_no)}</span>
    <span>Name</span><span>${esc(me.name)}</span>
    <span>Branch</span><span>${esc(me.branch)}</span>
    <span>Year / Sem</span><span>${me.year} / ${me.semester}</span>
    <span>Section</span><span>${esc(me.section)}</span>
    <span>Email</span><span>${esc(me.email)}</span>
    <span>Mobile</span><span>${esc(me.phone)}</span>
    <span>Guardian</span><span>${esc(me.guardian_name)} (${esc(me.guardian_phone)})</span>`;

  renderMyLeaves();
  const n = await loadNotifications();
  showReminders("stuReminders", n.reminders);
}

// ---------------- the application form ----------------
function setupForm() {
  const type = document.getElementById("leaveType");
  const urg = document.getElementById("urgency");
  const today = new Date().toISOString().slice(0, 10);
  document.getElementById("fromDate").value = today;
  document.getElementById("toDate").value = today;

  function updateType() {
    document.getElementById("typeHint").textContent = TYPE_HINTS[type.value];
    // emergencies jump the urgency to the top automatically
    if (type.value.includes("Emergency")) urg.value = 4;
    updateUrgency();
  }
  function updateUrgency() {
    document.getElementById("urgencyMeter").innerHTML = urgencyMeter(+urg.value);
    const urgent = +urg.value === 4 || type.value.includes("Emergency");
    document.getElementById("urgentNote").style.display = urgent ? "block" : "none";
  }

  type.addEventListener("change", updateType);
  urg.addEventListener("input", updateUrgency);
  document.getElementById("fromDate").addEventListener("change", () => {
    const to = document.getElementById("toDate");
    if (to.value < document.getElementById("fromDate").value) to.value = document.getElementById("fromDate").value;
    updatePreview();
  });
  document.getElementById("toDate").addEventListener("change", updatePreview);
  document.getElementById("reason").addEventListener("input", e => {
    document.getElementById("charCount").textContent = e.target.value.trim().length;
  });
  document.getElementById("leaveForm").addEventListener("submit", submitLeave);
  updateType();
  updatePreview();
}

async function updatePreview() {
  const f = document.getElementById("fromDate").value;
  const t = document.getElementById("toDate").value;
  const box = document.getElementById("preview");
  if (!f || !t) return;
  try {
    const p = await api(`/api/student/preview?from=${f}&to=${t}`);
    if (!p.subjects.length) {
      box.innerHTML = `<p class="empty">${p.days} day(s). No timetable found for your semester.</p>`;
      return;
    }
    const totalMissed = p.subjects.reduce((sum, s) => sum + s.missed, 0);
    const willBeShort = p.subjects.filter(s => s.percent_after < 75);
    let html = `<p><b>${p.days}</b> day(s) · <b>${totalMissed}</b> class(es) will be missed</p>
      <table style="font-size:13px"><thead><tr><th>Subject</th><th>Miss</th><th class="right">Now</th><th class="right">After</th></tr></thead><tbody>`;
    p.subjects.forEach(s => {
      html += `<tr class="${s.percent_after < 75 ? "short" : ""}">
        <td>${esc(s.subject_name)}</td><td>${s.missed}</td>
        <td class="right">${s.percent}%</td>
        <td class="right ${s.percent_after < 75 ? "red-text" : ""}">${s.percent_after}%</td></tr>`;
    });
    html += `</tbody></table><p class="mt">Overall: ${p.overall}% → <b>${p.overall_after}%</b></p>`;
    if (willBeShort.length) {
      html += `<div class="note red">After this leave you will be below 75% in
               <b>${willBeShort.map(s => esc(s.subject_name)).join(", ")}</b>. Talk to the subject teacher.</div>`;
    }
    const daysLeft = dash ? dash.leave_max - dash.leave_used : 15;
    if (p.days > daysLeft) {
      html += `<div class="note red mt">You only have ${daysLeft} leave day(s) left this semester.</div>`;
    }
    box.innerHTML = html;
  } catch (err) {
    box.innerHTML = `<p class="red-text">${esc(err.message)}</p>`;
  }
}

async function submitLeave(e) {
  e.preventDefault();
  if (!document.getElementById("declare").checked) {
    toast("Please tick the declaration box.", true);
    return;
  }
  if (document.getElementById("reason").value.trim().length < 15) {
    toast("Please write the reason in a little more detail.", true);
    return;
  }
  const formData = new FormData(e.target);      // includes the file
  try {
    const res = await api("/api/student/leaves", { method: "POST", body: formData });
    toast(res.message);
    e.target.reset();
    document.getElementById("contact").value = me.guardian_phone;
    setupFormDefaults();
    await loadDashboard();
    showTab("mine");
  } catch (err) {
    toast(err.message, true);
  }
}

function setupFormDefaults() {
  const today = new Date().toISOString().slice(0, 10);
  document.getElementById("fromDate").value = today;
  document.getElementById("toDate").value = today;
  document.getElementById("charCount").textContent = 0;
  document.getElementById("leaveType").dispatchEvent(new Event("change"));
}

// ---------------- my applications ----------------
function steps(l) {
  // Submitted -> Faculty -> HOD
  const facultyDone = ["Recommended", "Approved"].includes(l.status) || (l.status === "Rejected" && l.faculty_id);
  const facultyNo = l.status === "Rejected" && l.faculty_id && !l.hod_id;
  const hodDone = l.status === "Approved";
  const hodNo = l.status === "Rejected" && l.hod_id;
  if (l.status === "Cancelled") return `<div class="steps"><span class="done">Submitted</span><span class="no">Cancelled by you</span></div>`;
  return `<div class="steps">
      <span class="done">Submitted</span>
      <span class="${facultyNo ? "no" : facultyDone ? "done" : ""}">Faculty ${facultyNo ? "rejected" : facultyDone ? "recommended" : (l.is_urgent ? "(optional – urgent case)" : "")}</span>
      <span class="${hodNo ? "no" : hodDone ? "done" : ""}">HOD ${hodNo ? "rejected" : hodDone ? "approved" : ""}</span>
    </div>`;
}

function renderMyLeaves() {
  const box = document.getElementById("myLeaves");
  if (!dash.leaves.length) {
    box.innerHTML = `<div class="card"><p class="empty">You haven't applied for any leave yet.</p></div>`;
    return;
  }
  box.innerHTML = dash.leaves.map(l => `
    <div class="card ${l.is_urgent && ["Pending", "Recommended"].includes(l.status) ? "urgent" : ""}">
      <div class="row" style="align-items:flex-start">
        <div style="flex:2">
          <h3>${esc(l.leave_type)} ${l.is_urgent ? '<span class="tag urgent">URGENT</span>' : ""}</h3>
          <div><b>${dateRange(l.from_date, l.to_date)}</b> · ${l.days} day(s)</div>
          <p>${esc(l.reason)}</p>
          ${l.faculty_remark ? `<div><small>Faculty remark:</small> ${esc(l.faculty_remark)}</div>` : ""}
          ${l.hod_remark ? `<div><small>HOD remark:</small> ${esc(l.hod_remark)}</div>` : ""}
        </div>
        <div style="flex:1" class="right">
          ${statusTag(l.status)}<br>
          <small>#${l.id} · applied ${niceDate(l.created_at)}</small><br>
          ${l.document
            ? `<a href="/uploads/${encodeURIComponent(l.document)}" target="_blank">View document</a>`
            : `<small>No document</small>`}
          <div class="mt">
            ${!l.document && ["Pending", "Recommended"].includes(l.status)
              ? `<button class="btn light small" onclick="uploadLater(${l.id})">Upload document</button>` : ""}
            ${["Pending", "Recommended"].includes(l.status)
              ? `<button class="btn red small" onclick="cancelLeave(${l.id})">Cancel</button>` : ""}
          </div>
        </div>
      </div>
      ${steps(l)}
    </div>`).join("");
}

async function cancelLeave(id) {
  if (!confirm("Cancel this application?")) return;
  try {
    const res = await api(`/api/student/leaves/${id}/cancel`, { method: "POST" });
    toast(res.message);
    loadDashboard();
  } catch (err) {
    toast(err.message, true);
  }
}

let uploadFor = null;
function uploadLater(id) {
  uploadFor = id;
  document.getElementById("laterFile").click();
}
document.getElementById("laterFile").addEventListener("change", async e => {
  if (!e.target.files.length) return;
  const fd = new FormData();
  fd.append("document", e.target.files[0]);
  try {
    const res = await api(`/api/student/leaves/${uploadFor}/document`, { method: "POST", body: fd });
    toast(res.message);
    e.target.value = "";
    loadDashboard();
  } catch (err) {
    toast(err.message, true);
  }
});


// ==================================================================
//  5. FACULTY DASHBOARD
// ==================================================================

async function startFaculty() {
  document.getElementById("whoSub").textContent = me.subject
    ? `${me.subject.code} · ${me.subject.name}` : me.designation;
  await loadRequests();
}

async function loadRequests() {
  const data = await api("/api/faculty/requests");
  const subj = data.subject;
  document.getElementById("classInfo").textContent = subj
    ? `Showing students of ${subj.branch} Semester ${subj.semester}. Your classes: ${subj.days.replaceAll(",", ", ")}.`
    : "No subject assigned to you yet.";
  document.getElementById("pendingCount").textContent = data.pending.length ? `(${data.pending.length})` : "";

  // ---- pending cards ----
  const list = document.getElementById("pendingList");
  if (!data.pending.length) {
    list.innerHTML = `<div class="card"><p class="empty">No pending requests. All caught up.</p></div>`;
  } else {
    list.innerHTML = data.pending.map(l => requestCard(l, subj, data.min_attendance)).join("");
  }

  // ---- processed table ----
  document.getElementById("doneTable").innerHTML = data.done.length
    ? data.done.map(l => `
        <tr>
          <td>${l.id}</td>
          <td>${esc(l.student.name)}<br><small>${esc(l.roll_no)}</small></td>
          <td>${esc(l.leave_type)}</td>
          <td>${dateRange(l.from_date, l.to_date)}</td>
          <td>${l.my_subject ? `${l.my_subject.percent}% → ${l.my_subject.percent_after}%` : "–"}</td>
          <td>${statusTag(l.status)}<br><small>${l.faculty_name ? "by " + esc(l.faculty_name) : ""}</small></td>
          <td>${esc(l.faculty_remark || "")}</td>
        </tr>`).join("")
    : `<tr><td colspan="7" class="empty">Nothing processed yet.</td></tr>`;

  const n = await loadNotifications();
  showReminders("facReminders", n.reminders);
}

function requestCard(l, subj, minAtt) {
  const s = l.student;
  const m = l.my_subject;
  let subjectBox = `<p class="muted">No attendance record in your subject.</p>`;
  if (m) {
    const willBeShort = m.percent_after < minAtt;
    subjectBox = `
      <table style="font-size:13.5px">
        <tr><td>Classes attended in ${esc(subj.name)}</td><td class="right"><b>${m.attended} / ${m.total}</b></td></tr>
        <tr><td>Current attendance</td><td class="right">${m.percent}%</td></tr>
        <tr><td>Your classes falling in the leave</td><td class="right"><b>${m.missed}</b></td></tr>
        <tr><td>Attendance after leave</td>
            <td class="right ${willBeShort ? "red-text" : "green-text"}"><b>${m.percent_after}%</b></td></tr>
        <tr><td>Overall (all subjects)</td><td class="right">${l.overall}% → ${l.overall_after}%</td></tr>
        <tr><td>Leave days already taken</td><td class="right">${l.leave_days_used}</td></tr>
      </table>
      ${attendanceBar(m.percent_after)}
      ${willBeShort ? `<div class="note red mt">Will go below ${minAtt}% in your subject.</div>` : ""}`;
  }

  return `
  <div class="card ${l.is_urgent ? "urgent" : ""}" id="req${l.id}">
    <div class="grid g2">
      <div>
        <h3>${esc(s.name)} ${l.is_urgent ? '<span class="tag urgent">URGENT</span>' : ""}</h3>
        <small>${esc(s.roll_no)} · ${s.branch} Sem ${s.semester} · Section ${esc(s.section)}</small>
        <div class="mt"><b>${esc(l.leave_type)}</b> — ${dateRange(l.from_date, l.to_date)} (${l.days} day${l.days > 1 ? "s" : ""})</div>
        <p>${esc(l.reason)}</p>
        <div class="kv">
          <span>Urgency</span><span>${urgencyMeter(l.urgency)}</span>
          <span>Document</span><span>${l.document
            ? `<a href="/uploads/${encodeURIComponent(l.document)}" target="_blank">Open attachment</a>`
            : '<span class="muted">Not attached</span>'}</span>
          <span>Contact</span><span>${esc(l.contact || s.phone)}</span>
          <span>Guardian</span><span>${esc(s.guardian_name)} (${esc(s.guardian_phone)})</span>
          <span>Applied on</span><span>${esc(l.created_at)}</span>
        </div>
        ${l.is_urgent ? `<p class="hint">Emergency leave – the HOD has also been informed and may decide directly.</p>` : ""}
      </div>
      <div>
        <h3>Attendance check</h3>
        ${subjectBox}
        <label>Remark</label>
        <textarea id="remark${l.id}" placeholder="Optional for recommending, required for rejecting" style="min-height:60px"></textarea>
        <div class="mt">
          <button class="btn green" onclick="facultyDecide(${l.id}, 'recommend')">Recommend to HOD</button>
          <button class="btn red" onclick="facultyDecide(${l.id}, 'reject')">Reject</button>
        </div>
      </div>
    </div>
  </div>`;
}

async function facultyDecide(id, decision) {
  const remark = document.getElementById("remark" + id).value;
  try {
    const res = await api(`/api/faculty/requests/${id}`, { json: { decision, remark } });
    toast(res.message);
    loadRequests();
  } catch (err) {
    toast(err.message, true);
  }
}


// ==================================================================
//  6. HOD DASHBOARD
// ==================================================================

let reqData = null;       // from /api/hod/requests
let stuData = null;       // from /api/hod/students
let allLeaves = [];

async function startHod() {
  document.getElementById("whoSub").textContent = "HOD, " + me.department;
  ["fSearch", "fStatus", "fType", "fFrom", "fTo"].forEach(id =>
    document.getElementById(id).addEventListener("input", renderAll));
  await loadEverything();
}

async function loadEverything() {
  reqData = await api("/api/hod/requests");
  stuData = await api("/api/hod/students");
  allLeaves = reqData.waiting.concat(reqData.others).sort((a, b) => b.id - a.id);
  renderWaiting();
  renderAll();
  renderRecords();
  renderSummary();
  const n = await loadNotifications();
  showReminders("hodReminders", n.reminders);
}

// ---------------- final approval ----------------
function renderWaiting() {
  const list = reqData.waiting;
  document.getElementById("waitCount").textContent = list.length ? `(${list.length})` : "";
  const box = document.getElementById("waitList");
  if (!list.length) {
    box.innerHTML = `<div class="card"><p class="empty">Nothing waiting for your approval.</p></div>`;
    return;
  }
  box.innerHTML = list.map(l => {
    const s = l.student;
    const a = l.attendance;
    const rows = a.subjects.map(x => `
      <tr class="${x.percent_after < reqData.min_attendance ? "short" : ""}">
        <td>${esc(x.subject_name)}</td><td>${x.attended}/${x.total}</td><td>${x.missed}</td>
        <td class="right">${x.percent}%</td><td class="right">${x.percent_after}%</td></tr>`).join("");
    const fromFaculty = l.status === "Recommended"
      ? `<div class="note blue"><b>${esc(l.faculty_name)}</b> recommended this.
           ${l.faculty_remark ? "<br>“" + esc(l.faculty_remark) + "”" : ""}</div>`
      : `<div class="note red">Emergency – came directly to you. No faculty review yet.</div>`;

    return `
    <div class="card ${l.is_urgent ? "urgent" : ""}">
      <div class="grid g2">
        <div>
          <h3>${esc(s.name)} ${l.is_urgent ? '<span class="tag urgent">URGENT</span>' : ""}</h3>
          <small>${esc(s.roll_no)} · Sem ${s.semester} · Section ${esc(s.section)}</small>
          <div class="mt"><b>${esc(l.leave_type)}</b> — ${dateRange(l.from_date, l.to_date)} (${l.days} day${l.days > 1 ? "s" : ""})</div>
          <p>${esc(l.reason)}</p>
          <div class="kv">
            <span>Urgency</span><span>${urgencyMeter(l.urgency)}</span>
            <span>Document</span><span>${l.document
              ? `<a href="/uploads/${encodeURIComponent(l.document)}" target="_blank">Open attachment</a>`
              : '<span class="muted">Not attached</span>'}</span>
            <span>Guardian</span><span>${esc(s.guardian_name)} (${esc(s.guardian_phone)})</span>
            <span>Leave days used</span><span>${l.leave_days_used} of ${reqData.max_leave}</span>
          </div>
          <div class="mt">${fromFaculty}</div>
        </div>
        <div>
          <h3>Attendance if approved</h3>
          <table style="font-size:13px">
            <thead><tr><th>Subject</th><th>Att.</th><th>Miss</th><th class="right">Now</th><th class="right">After</th></tr></thead>
            <tbody>${rows || '<tr><td colspan="5" class="empty">No records</td></tr>'}</tbody>
          </table>
          <p>Overall: ${a.overall}% → <b>${a.overall_after}%</b></p>
          <label>Remark</label>
          <textarea id="hrem${l.id}" style="min-height:55px" placeholder="Required if rejecting"></textarea>
          <div class="mt">
            <button class="btn green" onclick="hodDecide(${l.id}, 'approve')">Approve</button>
            <button class="btn red" onclick="hodDecide(${l.id}, 'reject')">Reject</button>
          </div>
        </div>
      </div>
    </div>`;
  }).join("");
}

async function hodDecide(id, decision) {
  const remark = document.getElementById("hrem" + id).value;
  try {
    const res = await api(`/api/hod/requests/${id}`, { json: { decision, remark } });
    toast(res.message);
    loadEverything();
  } catch (err) {
    toast(err.message, true);
  }
}

// ---------------- all applications (with filters) ----------------
function filtered() {
  const q = document.getElementById("fSearch").value.toLowerCase();
  const st = document.getElementById("fStatus").value;
  const ty = document.getElementById("fType").value;
  const from = document.getElementById("fFrom").value;
  const to = document.getElementById("fTo").value;
  return allLeaves.filter(l =>
    (!q || l.student.name.toLowerCase().includes(q) || l.roll_no.toLowerCase().includes(q)) &&
    (!st || l.status === st) &&
    (!ty || l.leave_type === ty) &&
    (!from || l.to_date >= from) &&
    (!to || l.from_date <= to));
}

function renderAll() {
  const rows = filtered();
  document.getElementById("allTable").innerHTML = rows.length
    ? rows.map(l => `
      <tr>
        <td>${l.id}</td>
        <td>${esc(l.student.name)}<br><small>${esc(l.roll_no)}</small></td>
        <td>${esc(l.leave_type)} ${l.is_urgent ? '<span class="tag urgent">URGENT</span>' : ""}</td>
        <td>${dateRange(l.from_date, l.to_date)}</td>
        <td>${l.days}</td>
        <td>${esc(l.faculty_name || "–")}</td>
        <td>${statusTag(l.status)}</td>
      </tr>`).join("")
    : `<tr><td colspan="7" class="empty">No applications match.</td></tr>`;
  document.getElementById("allCount").textContent = `${rows.length} application(s)`;
}

function downloadCSV() {
  const rows = [["ID", "Roll No", "Name", "Leave Type", "From", "To", "Days", "Urgent", "Status",
                 "Faculty", "Faculty Remark", "HOD Remark", "Applied On"]];
  filtered().forEach(l => rows.push([l.id, l.roll_no, l.student.name, l.leave_type, l.from_date, l.to_date,
    l.days, l.is_urgent ? "Yes" : "No", l.status, l.faculty_name || "", l.faculty_remark || "",
    l.hod_remark || "", l.created_at]));
  const csv = rows.map(r => r.map(v => `"${String(v).replaceAll('"', '""')}"`).join(",")).join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  link.download = `leave_report_${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
}

// ---------------- student records ----------------
function renderRecords() {
  const tb = document.getElementById("recTable");
  tb.innerHTML = stuData.students.map((s, i) => `
    <tr onclick="toggleDetail(${i})" class="${s.short_in.length ? "short" : ""}">
      <td>${esc(s.roll_no)}</td><td>${esc(s.name)}</td><td>${s.semester}${esc(s.section)}</td>
      <td>${s.subjects.length ? s.overall + "%" : "–"}</td>
      <td>${s.subjects.length ? attendanceBar(s.overall) : ""}</td>
      <td>${s.short_in.length ? '<span class="red-text">' + s.short_in.map(esc).join(", ") + "</span>" : "–"}</td>
      <td>${s.applied}</td>
      <td>${s.approved_days} / ${stuData.max_leave}</td>
    </tr>
    <tr id="detail${i}" style="display:none"><td colspan="8">
      <table style="font-size:13px; background:#fffdf8">
        <thead><tr><th>Subject</th><th>Attended</th><th>Total</th><th class="right">%</th></tr></thead>
        <tbody>${s.subjects.map(x => `<tr class="${x.percent < stuData.min_attendance ? "short" : ""}">
          <td>${esc(x.subject_name)} <small>(${x.subject_code})</small></td><td>${x.attended}</td><td>${x.total}</td>
          <td class="right">${x.percent}%</td></tr>`).join("") || '<tr><td colspan="4" class="empty">No records</td></tr>'}
        </tbody>
      </table>
      <small>Phone: ${esc(s.phone)} · Rejected applications: ${s.rejected}</small>
    </td></tr>`).join("");
}

function toggleDetail(i) {
  const row = document.getElementById("detail" + i);
  row.style.display = row.style.display === "none" ? "table-row" : "none";
}

// ---------------- summary ----------------
function renderSummary() {
  const count = st => allLeaves.filter(l => l.status === st).length;
  const urgent = allLeaves.filter(l => l.is_urgent).length;
  const approvedDays = allLeaves.filter(l => l.status === "Approved").reduce((s, l) => s + l.days, 0);
  const cards = [
    ["Total applications", allLeaves.length, ""],
    ["Approved", count("Approved"), `${approvedDays} leave days in total`],
    ["Rejected", count("Rejected"), ""],
    ["Waiting (faculty)", count("Pending"), ""],
    ["Waiting (you)", reqData.waiting.length, ""],
    ["Urgent / emergency", urgent, ""],
  ];
  document.getElementById("sumCards").innerHTML = cards.map(c =>
    `<div class="card"><small>${c[0]}</small><div class="stat">${c[1]}</div><small>${c[2]}</small></div>`).join("");

  // simple bar list by leave type
  const byType = {};
  allLeaves.forEach(l => (byType[l.leave_type] = (byType[l.leave_type] || 0) + 1));
  const max = Math.max(1, ...Object.values(byType));
  document.getElementById("byType").innerHTML = Object.entries(byType)
    .sort((a, b) => b[1] - a[1])
    .map(([t, n]) => `<div style="margin-bottom:8px">${esc(t)} <span class="muted">(${n})</span>
       <div class="bar"><i style="width:${(n * 100) / max}%; background: var(--ink)"></i></div></div>`)
    .join("") || '<p class="empty">No data</p>';

  const low = stuData.students.filter(s => s.short_in.length);
  document.getElementById("lowList").innerHTML = low.length
    ? "<table>" + low.map(s => `<tr><td>${esc(s.name)}<br><small>${esc(s.roll_no)}</small></td>
        <td class="red-text">${s.short_in.map(esc).join(", ")}</td></tr>`).join("") + "</table>"
    : '<p class="empty">Everyone is above 75%.</p>';
}


// ==================================================================
//  7. STARTING THE APP
// ==================================================================

// When the page loads: if someone is already logged in, open their dashboard,
// otherwise show the login screen.
async function start() {
  setupTabs();
  const res = await fetch("/api/me");
  if (!res.ok) {
    showScreen("login");
    loadSubjects();               // fills the "subject you teach" list on the register form
    return;
  }
  const data = await res.json();
  me = data.user;
  document.getElementById("topbar").style.display = "flex";
  document.getElementById("whoName").textContent = me.name;
  showScreen(data.role);
  setupBell();
  if (data.role === "student") startStudent();
  if (data.role === "faculty") startFaculty();
  if (data.role === "hod") startHod();
}

start();
