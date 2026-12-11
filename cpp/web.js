const app = document.querySelector("#app");
const catalog = {
  electrical: ["Electrical", [["equipment","Electrical equipment"],["hazard","Suspected electrical hazard",["Yes","No"]],["multiple","Multiple rooms affected",["Yes","No"]]]],
  it: ["IT and network", [["device","Device or network"],["failure","Failure type",["Connectivity","Equipment","Software"]],["users","Affected users","number"]]],
  hvac: ["HVAC", [["unit","HVAC equipment"],["symptom","HVAC symptom",["Cooling","Heating","Leakage","Unusual noise"]],["usable","Room usable",["Yes","No"]]]],
  plumbing: ["Plumbing", [["fault","Plumbing issue",["Leak","Blockage","Water supply","Drainage"]],["severity","Leak severity",["None","Minor","Major"]],["damage","Potential water damage",["Yes","No"]]]],
  facilities: ["Furniture and general facilities", [["fixture","Furniture or facility"],["damage_detail","Damage details"],["prevents_use","Prevents normal use",["Yes","No"]]]],
};
const priorities = ["Low","Medium","High","Critical"];
const statuses = ["Submitted","Under Review","Assigned","In Progress","Resolved","Closed","Reopened","Rejected","Duplicate"];
const terminal = ["Closed","Duplicate","Rejected"];
const preAssignment = ["Submitted","Under Review","Reopened"];
const active = ["Assigned","In Progress"];
let state = { user: null, csrf: "", unread: 0 };
let notice = sessionStorage.getItem("campusfix-notice") || "";
sessionStorage.removeItem("campusfix-notice");
const path = location.pathname;
const query = new URLSearchParams(location.search);
const esc = value => String(value ?? "").replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[char]);
const label = key => catalog[key]?.[0] || key;
const eventLabel = value => value.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/^[A-Z]/, char => char.toUpperCase());
const time = value => value ? String(value).slice(0,16) + " UTC" : "—";
const room = item => [item.building, "Floor " + item.floor, item.room].join(" · ");
const link = (href, text, cls = "") => `<a class="${cls}" href="${href}">${esc(text)}</a>`;
const heading = (title, description = "", extra = "") => `<div class="heading heading-row"><div><h1>${esc(title)}</h1>${description ? `<p>${esc(description)}</p>` : ""}</div>${extra}</div>`;
const panel = (title, body) => `<section class="panel"><h2>${esc(title)}</h2>${body}</section>`;
const btn = (text, cls = "") => `<button class="${cls}">${esc(text)}</button>`;
const badge = value => `<span class="badge ${esc(value.toLowerCase().replaceAll(" ","-"))}">${esc(value)}</span>`;
const hidden = (name, value) => `<input type="hidden" name="${name}" value="${esc(value)}">`;
const input = (name, title, value = "", type = "text", attributes = "") =>
  `<label>${esc(title)}<input name="${name}" type="${type}" value="${esc(value)}" ${attributes}></label>`;
const textArea = (title, name="note", required=true) =>
  `<label>${esc(title)}<textarea name="${name}" ${required ? "required" : ""} maxlength="4000"></textarea></label>`;
const check = (name, title, value="yes", checked=false) =>
  `<label class="check"><input type="checkbox" name="${name}" value="${esc(value)}" ${checked ? "checked" : ""}> ${esc(title)}</label>`;
function select(name, title, entries, value="", placeholder="", required=false) {
  const choices = placeholder ? [["",placeholder], ...entries] : entries;
  return `<label>${esc(title)}<select name="${name}" ${required ? "required" : ""}>${choices.map(entry => {
    const [key,text] = Array.isArray(entry) ? entry : [entry,entry];
    return `<option value="${esc(key)}" ${String(key)===String(value)?"selected":""}>${esc(text)}</option>`;
  }).join("")}</select></label>`;
}
const categoryOptions = Object.keys(catalog).map(key => [key,label(key)]);
const form = (url, body, next="", attributes="") =>
  `<form class="stack" data-api="${url}" data-next="${next}" ${attributes}>${body}</form>`;
const alert = (message, kind="") => `<div class="alert ${kind}" role="status">${esc(message)}</div>`;
const cards = summary => `<div class="cards">${Object.entries(summary).map(([name,value]) =>
  `<div class="metric"><span>${esc(name)}</span><strong>${esc(value ?? "—")}</strong></div>`).join("")}</div>`;
const themeButton = '<button type="button" class="theme icon-button" aria-label="Toggle light or dark mode">◐</button>';
const brand = target => `<a class="brand" href="${target}"><i aria-hidden="true">✦</i> CampusFix</a>`;
const emergency = "For an emergency, contact your university’s established emergency or safety personnel.";

async function api(url, data) {
  const options = data === undefined ? {} : {
    method: "POST", headers: {"Content-Type":"application/json","X-CampusFix":"1","X-CSRF-Token":state.csrf}, body: JSON.stringify(data),
  };
  const response = await fetch(url, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "CampusFix could not complete the request.");
  return result;
}

function shell(body) {
  if (!state.user || ["/","/about","/login","/register"].includes(path)) {
    app.innerHTML = `<header class="public-head">${brand("/")}<nav>${link("/about","About")}
      ${link(state.user ? "/dashboard" : "/login",state.user ? "Workspace" : "Sign in")}${themeButton}</nav></header>
      <main class="public-content">${notice ? alert(notice,"success") : ""}${body}</main>`;
    return;
  }
  const links = [["/dashboard","◫","Overview"],["/requests","≡","Requests"]];
  if (state.user.role === "reporter") links.push(["/requests/new","＋","Report a problem"]);
  if (state.user.role === "admin") links.push(["/technicians","♙","Technicians"],["/campus","▥","Campus locations"],
    ["/duplicates","▧","Duplicate review"],["/analytics","▤","Analytics"],["/activity","◷","Activity history"],["/settings","⚙","Settings"]);
  links.push(["/notifications","◉","Notifications" + (state.unread ? ` (${state.unread})` : "")],["/profile","◎","Profile"]);
  app.innerHTML = `<div class="shell"><aside>${brand("/dashboard")}<p class="navhead">WORKSPACE</p><nav>
  ${links.map(([url,icon,text]) => `<a class="${path===url?"selected":""}" href="${url}"><span aria-hidden="true">${icon}</span>${esc(text)}</a>`).join("")}
  </nav><div class="sidebar-footer"><div class="avatar">${esc(state.user.name[0])}</div><div><strong>${esc(state.user.name)}</strong>
  <small>${esc(state.user.role)}</small></div>${form("/api/logout",'<button class="icon-button" aria-label="Sign out" title="Sign out">↪</button>',"/")}</div>
  </aside><div class="work"><header><button type="button" class="hamburger icon-button" aria-expanded="false" aria-label="Toggle navigation">☰</button>
  <span>Campus operations</span>${themeButton}</header><main class="content">${notice ? alert(notice,"success") : ""}${body}</main></div></div>`;
}
function landing() {
  const actions = state.user ? link("/dashboard","Open workspace","button") :
    link("/login","Sign in to CampusFix","button") + link("/register","Create an account","button secondary");
  return `<section class="hero"><div><div class="eyebrow">UNIVERSITY FACILITIES MANAGEMENT</div>
    <h1>${path==="/about" ? "About CampusFix" : "Report. Assign.<br><em>Resolve.</em>"}</h1>
    <p>Give every campus maintenance issue a clear path from the first report to a confirmed repair.</p><div class="actions">${actions}</div></div>
    <div class="hero-panel"><h2>One shared maintenance workflow</h2><ol>
    <li><strong>Report</strong><span>Describe a fault and pinpoint the campus location.</span></li>
    <li><strong>Assign</strong><span>Review urgency and find an eligible technician.</span></li>
    <li><strong>Resolve</strong><span>Follow repair progress and confirm the outcome.</span></li></ol></div></section>` +
    panel("From scattered reports to a shared record","<p>CampusFix keeps each report, assignment, and status update together so reporters and facilities teams can follow the same incident.</p>"+alert(emergency));
}
function auth(register) {
  const title = register ? "Create your account" : "Sign in";
  return `<section class="panel auth"><h1>${title}</h1><p>${register?"Register to report and track campus maintenance issues.":"Access your CampusFix workspace."}</p>${
    form(register?"/api/register":"/api/login",
      (register?input("name","Full name","","text",'required maxlength="100" autocomplete="name"'):"")+
      input("email","Email address","","email",'required maxlength="254" autocomplete="email"')+
      input("password","Password","","password",register?'required minlength="8" maxlength="128" autocomplete="new-password"':'required maxlength="128" autocomplete="current-password"')+
      btn(register?"Create account":"Sign in"),register?"/login":"/dashboard")}${link(register?"/login":"/register",
        register?"Already have an account? Sign in":"Create a reporter account")}</section>`;
}
function requestTable(items, strategy=false) {
  return `<div class="table-wrap"><table><thead><tr><th>Request</th><th>Location</th><th>Status</th><th>Priority</th>${strategy?"<th>Recommendation</th>":""}</tr></thead>
    <tbody>${items.map(item => `<tr><td>${link("/requests/"+item.id,item.title,"record")}<small>${esc(item.tracking.slice(0,11))} · ${esc(label(item.category))}</small></td>
      <td>${esc(item.building)}<small>${esc(item.room)}</small></td><td>${badge(item.status)}</td><td>${badge(item.priority)}</td>
      ${strategy?`<td>${badge(item.recommendation.level)}<small>${esc(item.recommendation.reason)}</small></td>`:""}</tr>`).join("") ||
      `<tr><td colspan="${strategy?5:4}" class="empty">No maintenance requests to display.</td></tr>`}</tbody></table></div>`;
}
async function dashboard() {
  const records = await api("/api/requests");
  const title = {admin:"Maintenance overview", reporter:"My maintenance dashboard", technician:"Technician workspace"}[state.user.role];
  const action = state.user.role==="reporter" ? link("/requests/new","＋ Report a problem","button") :
    state.user.role==="admin" ? link("/analytics","View analytics","button") : "";
  const summary = {"Total requests":records.length,"Open requests":records.filter(i=>!terminal.includes(i.status)).length,
    "In progress":records.filter(i=>i.status==="In Progress").length,"Closed":records.filter(i=>i.status==="Closed").length};
  return heading(title,`Welcome, ${state.user.name}. Here’s the current state of your maintenance work.`,action)+cards(summary)+
    `<section class="panel"><div class="panel-head"><h2>Recent requests</h2>${link("/requests","View all requests →")}</div>${requestTable(records.slice(0,6))}</section>`;
}
function filters(locations, dates=false) {
  return `<form class="filters" method="get">${dates ? "" : input("q","Search",query.get("q"),"search",'placeholder="Title or tracking number"')}
    ${select("category","Category",categoryOptions,query.get("category")||"","All categories")}
    ${select("status","Status",statuses,query.get("status")||"","All statuses")}
    ${select("building","Building",locations.buildings.map(i=>[i.id,i.name]),query.get("building")||"","All buildings")}
    ${dates ? input("from","From",query.get("from"),"date")+input("to","Through",query.get("to"),"date") :
      state.user.role==="admin" ? select("sort","Sort by",[["","Most recent"],["recommendation","Strategy ranking"]],query.get("sort")||"") : ""}
    ${btn("Apply filters")}</form>`;
}
function pagination(page, hasNext) {
  const href = value => {const values=new URLSearchParams(query);values.set("page",value);return path+"?"+esc(values.toString());};
  return `<div class="pagination">${page>1?link(href(page-1),"← Previous"):""}<span>Page ${page}</span>${hasNext?link(href(page+1),"Next →"):""}</div>`;
}
async function requests() {
  const [records,locations] = await Promise.all([api("/api/requests"+location.search),api("/api/locations")]);
  const page=Math.max(1,Math.min(Number(query.get("page"))||1,Math.ceil(records.length/12)||1));
  return heading("Maintenance requests","Search and filter requests in your workspace.")+
    `<section class="panel">${filters(locations)}${requestTable(records.slice((page-1)*12,page*12),state.user.role==="admin")}
    ${pagination(page,records.length>page*12)}</section>`;
}
function categoryFields(category, values={}) {
  const fields=catalog[category]?.[1];
  if (!fields) return "";
  return '<fieldset><legend>Category details</legend><div class="fields">'+fields.map(([key,title,control]) =>
    Array.isArray(control) ? select(key,title,control,values[key]??"","Select an option",true) :
    input(key,title,values[key],control||"text",control==="number"?'required min="1" max="10000"':'required maxlength="240"')).join("")+"</div></fieldset>";
}
function categoryPicker(category="",values={}) {
  return select("category","Category",categoryOptions,category,"Select category",true)+
    `<div data-category-fields>${categoryFields(category,values)}</div>`;
}
const photo = title => input("photo",title,"","file",'accept="image/jpeg,image/png"');
async function newRequest() {
  const locations=await api("/api/locations");
  return heading("Report a problem","Create a maintenance request for a campus facility or equipment issue.")+alert(emergency)+
    `<section class="panel">${form("/api/requests",
      input("title","Title","","text",'required maxlength="120" placeholder="Example: Projector shows no image"')+
      select("room","Location",locations.rooms.map(i=>[i.id,`${i.building} · Floor ${i.floor} · ${i.name}`]),"","Select a room",true)+
      categoryPicker()+textArea("Description","description")+
      '<div class="checks">'+check("teaching","Interrupts teaching")+check("urgent","Needs prompt attention")+"</div>"+
      photo("Photo (optional)")+"<small>JPEG or PNG, up to 5 MB.</small>"+btn("Submit report"),"request")}</section>`;
}
function requestAction(item, action, button, fields="", administrative=false) {
  return form("/api/requests/"+item.id+(administrative?"/manage":"/action"),hidden("action",action)+fields+btn(button));
}
function detailPage(item) {
  const owner=state.user.role==="reporter" && item.reporter_id===state.user.id;
  const technician=state.user.role==="technician";
  const admin=state.user.role==="admin";
  const status=item.status;
  const facts=[["Category",label(item.category)],["Reported by",item.reporter],["Location",room(item)],["Submitted",time(item.created)]];
  if (item.details) for (const [key,title] of catalog[item.category][1]) facts.push([title,item.details[key]??"—"]);
  const report = item.shared ? "<p>This is the primary request linked to your report. Its repair progress is shown below.</p>" :
    `<p class="prewrap">${esc(item.description)}</p><dl class="facts">${facts.map(([title,value])=>`<div><dt>${esc(title)}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>`+
    (item.attachments?.length ? `<h3>Photographs</h3><div class="photos">${item.attachments.map((photo,index) =>
      `<a href="/api/attachments/${photo.id}"><img src="/api/attachments/${photo.id}" alt="Maintenance photograph ${index+1}"></a>`).join("")}</div>` : "");
  const linked=item.primary ? `<p>Consolidated into ${link("/requests/"+item.primary.id,item.primary.title)}.</p>` : "";
  const duplicates=item.duplicates?.length ? "<h3>Linked reports</h3><ul>"+item.duplicates.map(other=>
    `<li>${link("/requests/"+other.id,other.title)} · ${esc(other.reporter)}</li>`).join("")+"</ul>" : "";
  const timeline='<ol class="timeline">'+(item.history.map(entry => `<li><strong>${esc(eventLabel(entry.event))}</strong>
    <small>${time(entry.created)} · ${esc(entry.actor)}</small>
    ${entry.previous!==entry.current?`<div>${esc(entry.previous||"Created")} → ${esc(entry.current)}</div>`:""}
    <p class="prewrap">${esc(entry.note)}</p></li>`).join("") || "<li>No shared updates yet.</li>")+"</ol>";
  let repair=`<p><strong>Technician</strong><br>${esc(item.technician||"Unassigned")}</p>`;
  if (item.resolution) repair+=`<p class="prewrap">${esc(item.resolution)}</p>`;
  if (item.feedback) repair+=`<p>Feedback · ${item.feedback.rating}/5<br>${esc(item.feedback.note)}</p>`;
  if (owner) {
    if (status==="Resolved") repair+=requestAction(item,"close","Confirm repair")+
      requestAction(item,"reopen","Request reopening",textArea("Why does the issue need more work?"));
    if (status==="Closed" && !item.feedback) repair+=requestAction(item,"feedback","Send feedback",
      select("rating","Repair rating",[5,4,3,2,1],5)+textArea("Feedback","note",false));
    repair+=requestAction(item,"comment","Add clarification",textArea("Clarification"));
  }
  if (technician) {
    if (status==="Assigned") repair+=item.accepted_at?requestAction(item,"start","Start work"):requestAction(item,"accept","Accept job");
    if (active.includes(status)) repair+=requestAction(item,"comment","Post progress update",textArea("Progress update"));
    if (status==="In Progress") repair+=requestAction(item,"resolve","Mark resolved",textArea("Repair notes")+photo("Repair photo (optional)"));
  }
  let controls="";
  if (admin) {
    let review="";
    if (preAssignment.includes(status)) review+=requestAction(item,"status","Update status",
      select("status","Status",status==="Under Review"?["Rejected"]:["Under Review","Rejected"])+textArea("Note (required for rejection)","note",false),true);
    if (!terminal.includes(status)) review+=`<div><h3>Priority recommendation</h3>${badge(item.recommendation.level)}
      <p>${esc(item.recommendation.reason)}</p></div>`+requestAction(item,"priority","Save priority",
      select("priority","Verified priority",priorities,item.priority),true);
    if (preAssignment.includes(status)) review+='<details><summary>Verify category details</summary>'+
      requestAction(item,"classify","Save classification",categoryPicker(item.category,item.details),true)+"</details>";
    if (review) controls+=panel("Review controls",'<div class="stack">'+review+"</div>");
    if (["Under Review","Reopened","Assigned"].includes(status) && !item.accepted_at) {
      const options=item.candidates.filter(i=>i.id!==item.technician_id);
      const assignment=item.candidates.length ? '<ol class="rank">'+item.candidates.map(candidate=>
        `<li><strong>${esc(candidate.name)}</strong><small>${esc(candidate.reason)} · ${candidate.completed} completed</small></li>`).join("")+"</ol>" :
        "<p>No eligible technician is currently available.</p>";
      controls+=panel("Technician recommendations",link("/settings","Change assignment strategy")+assignment+
        (options.length?requestAction(item,status==="Assigned"?"reassign":"assign",status==="Assigned"?"Reassign technician":"Assign technician",
          select("tech","Technician",options.map(i=>[i.id,i.name]),"","Select technician",true),true):""));
    }
    if (item.primary_options.length) controls+=panel("Duplicate review",item.primary_options.filter(i=>i.score>=45).map(i=>
      `<p>${link("/requests/"+i.id,i.title)} · ${i.score}% text similarity</p>`).join("")+
      form("/api/requests/"+item.id+"/manage",hidden("action","duplicate")+
        select("primary","Primary request",item.primary_options.map(i=>[i.id,i.title]),"","Select a verified match",true)+
        textArea("Consolidation reason")+btn("Confirm duplicate"),"",'data-confirm="Consolidate this report into the selected primary request?"'));
    if (item.commands.length) controls+=panel("Command history",item.commands.map(command=>
      `<div class="history-item"><strong>${esc(eventLabel(command.operation.replace(/Command$/,"")))}</strong><small>${esc(command.actor)} · ${time(command.created)}</small>${
      command.undone_at?"<small>Undone</small>":command.reversible && command.version===item.version?
      form("/api/requests/"+item.id+"/manage",hidden("action","undo")+hidden("command",command.id)+btn("Undo","secondary"),"",
        'data-confirm="Undo this administrative action?"'):""}</div>`).join(""));
  }
  return link("/requests","← Maintenance requests","back")+`<div class="heading"><small class="tracking">${esc(item.tracking)}</small>
    <h1>${esc(item.title)}</h1><div class="checks">${badge(status)} ${badge(item.priority)}</div></div>
    <div class="detail-grid"><div class="stack">${panel("Report details",report+linked+duplicates)}${panel("Maintenance timeline",timeline)}</div>
    <div class="stack">${panel("Repair and assignment",'<div class="stack">'+repair+"</div>")}${controls}</div></div>`;
}
async function notifications() {
  const inbox=await api("/api/notifications");
  return heading("Notifications","Updates on the requests you report or maintain.")+panel("Inbox",
    (inbox.some(i=>!i.read_at)?form("/api/notifications",btn("Mark all as read","secondary")):"")+
    '<ul class="clean-list">'+(inbox.map(i=>`<li class="${i.read_at?"":"unread"}"><strong>${esc(i.event)}</strong><small>${time(i.created)}</small>
      ${i.visible?link("/requests/"+i.incident_id,i.title):"<span>Access to this request has changed.</span>"}
      ${i.read_at?"":form("/api/notifications",hidden("notification",i.id)+btn("Mark as read","secondary"))}</li>`).join("") ||
      "<li>No notifications yet.</li>")+"</ul>");
}
function profile() {
  const user=state.user;
  return heading("My profile","Manage your display name and technician availability.")+
    `<section class="panel narrow">${form("/api/profile",input("name","Name",user.name,"text",'required maxlength="100"')+
      input("email","Email",user.email,"email","readonly")+input("role","Role",user.role,"text","readonly")+
      (user.role==="technician"?check("available","Available for new assignments","yes",Boolean(user.available)):"")+btn("Save profile"))}</section>`;
}
async function technicians() {
  const workers=await api("/api/technicians");
  const editor = worker => form("/api/technicians",(worker?hidden("user_id",worker.id):"")+
    input("name","Name",worker?.name,"text",'required maxlength="100"')+
    (worker?"":input("email","Email","","email","required")+input("password","Temporary password","","password",'required minlength="8" maxlength="128"'))+
    '<fieldset><legend>Specializations</legend><div class="checks">'+categoryOptions.map(([key,text])=>
      check("specialty",text,key,worker?JSON.parse(worker.specialties).includes(key):false)).join("")+"</div></fieldset>"+
    check("available","Available for new jobs","yes",!worker||Boolean(worker.available))+btn(worker?"Save technician":"Create technician"));
  return heading("Technicians","Manage specializations and monitor the workload of each technician.")+
    '<div class="detail-grid">'+panel("Workload overview",workers.map(i=>
      `<details><summary>${esc(i.name)} · ${i.active} active · ${i.completed} completed · ${i.available?"Available":"Unavailable"}</summary>
      <p>${esc(i.email)}</p>${editor(i)}</details>`).join("")||"<p>No technicians have been added.</p>")+
    panel("Add technician",editor())+"</div>";
}
async function campus() {
  const locations=await api("/api/locations");
  const editor = (kind,item,building) => form("/api/campus",hidden("kind",kind)+(building?hidden("building",building.id):"")+
    (item && kind==="room"?hidden("room_id",item.id):"")+input("name",kind==="room"?"Room name":"Building name",item?.name,"text",'required maxlength="100"')+
    (kind==="room"?input("floor","Floor",item?.floor,"text",'required maxlength="30"'):"")+btn((item?"Save ":"Add ")+kind));
  return heading("Campus locations","Maintain the list of buildings and room locations available to reporters.")+
    '<div class="detail-grid">'+panel("Buildings and rooms",locations.buildings.map(building=>{
      const rooms=locations.rooms.filter(i=>i.building_id===building.id);
      return `<details><summary>${esc(building.name)} · ${rooms.length} locations</summary>
        <details><summary>Rename building</summary>${editor("building",building,building)}</details>
        ${rooms.map(i=>`<details><summary>Floor ${esc(i.floor)} · ${esc(i.name)}</summary>${editor("room",i,building)}</details>`).join("")}
        <details><summary>Add a room</summary>${editor("room",null,building)}</details></details>`;
    }).join("")||"<p>Add your first campus building.</p>")+panel("Add building",editor("building"))+"</div>";
}
async function settings() {
  const config=await api("/api/settings");
  return heading("Maintenance settings","Change ranking policies and maintenance targets at any time.")+
    `<section class="panel narrow">${form("/api/settings",
      select("priority_policy","Prioritization strategy",["Safety first","Teaching impact","Waiting time"],config.priority_policy)+
      select("assignment_policy","Assignment strategy",["Least workload","Longest available","Balanced"],config.assignment_policy)+
      '<fieldset><legend>Hours to resolution by priority</legend><div class="fields">'+priorities.map(i=>
        input("target_"+i,i,config.targets[i],"number",'required min="1" max="8760"')).join("")+"</div></fieldset>"+btn("Save settings"))}</section>`;
}
async function analytics() {
  const [data,locations]=await Promise.all([api("/api/analytics"+location.search),api("/api/locations")]);
  const titles={status:"Requests by status",category:"Requests by category",building:"Requests by building",priority:"Requests by priority",
    repairs:"Repairs by technician",workload:"Active jobs by technician",recurrence:"Recurring location and category"};
  if (data.summary["Average time to resolution"]!==null) data.summary["Average time to resolution"]+=" h";
  const sections=Object.entries(titles).map(([key,title])=>{
    const series=Object.entries(data.breakdown[key]);
    const max=Math.max(1,...series.map(([,value])=>value));
    return panel(title,series.map(([name,value])=>`<div class="stat-row"><span>${esc(key==="category"?label(name):name)}</span>
      <meter min="0" max="${max}" value="${value}">${value}</meter><strong>${value}</strong></div>`).join("")||"<p>No data in this range.</p>");
  }).join("");
  return heading("Maintenance analytics","Explore recorded incidents and repair performance. Filters use the report’s submission date.")+
    `<section class="panel">${filters(locations,true)}</section>${cards(data.summary)}<div class="analytics-grid">${sections}</div>`+
    panel("Overdue requests","<p>Unresolved active reports older than their configured priority target. Resolution time runs from submission to the latest recorded repair.</p>"+requestTable(data.overdue))+
    panel("Recent activity",'<ul class="clean-list">'+(data.recent.map(i=>`<li>${link("/requests/"+i.id,i.title)}<small>${esc(eventLabel(i.event))} · ${time(i.created)}</small></li>`).join("")||
      "<li>No activity matches these filters.</li>")+"</ul>");
}
async function activity() {
  const data=await api("/api/activity"+location.search);
  return heading("Activity and command history","Review the audit trail for maintenance changes and undo operations.")+
    '<div class="detail-grid">'+panel("Recent maintenance activity",'<ol class="clean-list">'+(data.records.slice(0,20).map(i=>
      `<li>${esc(eventLabel(i.event))} · ${link("/requests/"+i.incident_id,i.title)}
        <small>${esc(i.actor)} · ${time(i.created)}</small>${esc(i.note)}</li>`).join("")||"<li>No activity recorded.</li>")+
      "</ol>"+pagination(data.page,data.records.length>20))+
    panel("Recent commands",'<ol class="clean-list">'+(data.commands.map(i=>
      `<li>${link("/requests/"+i.incident_id,eventLabel(i.operation))}<small>${esc(i.actor)} · ${esc(i.title)}</small>
      ${i.undone_at?"Undone":"Executed"}</li>`).join("")||"<li>No administrative commands recorded.</li>")+"</ol>")+"</div>";
}
async function duplicates() {
  const groups=await api("/api/duplicates");
  return heading("Duplicate review","Inspect reports with similar wording, matching locations and categories, and nearby submission dates.")+
    '<section class="panel"><ul class="clean-list">'+(groups.map(i=>`<li>${link("/requests/"+i.id,i.title,"record")}
      ${i.matches.map(m=>`<small>Possible match · ${esc(m.title)} · ${m.score}%</small>`).join("")}</li>`).join("")||
      "<li>No possible duplicates found.</li>")+"</ul></section>";
}

const views={"/dashboard":dashboard,"/requests":requests,"/requests/new":newRequest,"/notifications":notifications,
  "/profile":profile,"/technicians":technicians,"/campus":campus,"/settings":settings,"/analytics":analytics,"/activity":activity,"/duplicates":duplicates};
async function init() {
  document.documentElement.dataset.theme=localStorage.getItem("campusfix-theme") ||
    (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  try {
    state=await api("/api/session");
    if (path==="/" || path==="/about") return shell(landing());
    if (path==="/login" || path==="/register") {
      if (state.user) location.replace("/dashboard");
      else shell(auth(path==="/register"));
      return;
    }
    if (!state.user) return location.replace("/login");
    if (views[path]) return shell(await views[path]());
    if (/^\/requests\/\d+$/.test(path)) return shell(detailPage(await api("/api"+path)));
    shell(panel("Page unavailable",link("/dashboard","Return to CampusFix")));
  } catch (error) {
    shell(panel("CampusFix could not open the page",alert(error.message,"error")+link("/dashboard","Return to CampusFix")));
  }
}

app.addEventListener("click", event => {
  if (event.target.closest(".theme")) {
    const root=document.documentElement;
    root.dataset.theme=root.dataset.theme==="dark"?"light":"dark";
    localStorage.setItem("campusfix-theme",root.dataset.theme);
  }
  const toggle=event.target.closest(".hamburger");
  if (toggle) toggle.setAttribute("aria-expanded",String(app.querySelector(".shell").classList.toggle("menu-open")));
});
app.addEventListener("change", event => {
  const selected=event.target;
  const fields=selected.form?.querySelector("[data-category-fields]");
  if (selected.name==="category" && fields) fields.innerHTML=categoryFields(selected.value);
});
const asDataUrl = file => new Promise((resolve,reject)=>{
  const reader=new FileReader();
  reader.onload=()=>resolve(reader.result);
  reader.onerror=()=>reject(new Error("CampusFix could not read this photograph."));
  reader.readAsDataURL(file);
});
app.addEventListener("submit", async event => {
  const element=event.target;
  if (!element.dataset.api) return;
  event.preventDefault();
  if (element.dataset.confirm && !confirm(element.dataset.confirm)) return;
  const submitter=event.submitter || element.querySelector("button");
  if (submitter) submitter.disabled=true;
  element.querySelector("[data-form-error]")?.remove();
  try {
    const values=new FormData(element);
    const data={};
    for (const [key,value] of values) {
      if (value instanceof File) {
        if (value.size>5*1024*1024) throw new Error("Photographs must be 5 MB or smaller.");
        if (value.size) data[key]=await asDataUrl(value);
      } else if (key==="specialty") data[key]=values.getAll(key);
      else data[key]=value;
    }
    const result=await api(element.dataset.api,data);
    if (!["/api/login","/api/logout"].includes(element.dataset.api)) sessionStorage.setItem("campusfix-notice","Changes saved.");
    if (element.dataset.next==="request") location.assign("/requests/"+result.id);
    else location.assign(element.dataset.next || location.href);
  } catch (error) {
    const container=document.createElement("div");
    container.dataset.formError="";
    container.innerHTML=alert(error.message,"error");
    element.prepend(container);
    if (submitter) submitter.disabled=false;
  }
});
init();
