import assert from "node:assert/strict";

const base = process.env.CAMPUSFIX_URL || "http://127.0.0.1:5055";
const png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=";

class Client {
  cookie = "";
  csrf = "";
  async send(path, payload, expected = 200, headers = {}) {
    const request = { headers: { Cookie: this.cookie, ...headers } };
    if (payload !== undefined) {
      request.method = "POST";
      request.headers = { ...request.headers, "Content-Type": "application/json", "X-CampusFix": "1", "X-CSRF-Token": this.csrf, ...headers };
      request.body = JSON.stringify(payload);
    }
    const result = await fetch(base + path, request);
    const type = result.headers.get("content-type");
    const content = type?.includes("json") ? await result.json() : Buffer.from(await result.arrayBuffer());
    assert.equal(result.status, expected, path + " " + JSON.stringify(content));
    if (result.headers.has("set-cookie")) this.cookie = result.headers.get("set-cookie").split(";")[0];
    if (content?.csrf) this.csrf = content.csrf;
    return content;
  }
  async login(user, password) {
    return this.send("/api/login", { email: user + "@campusfix.demo", password });
  }
}

const student = new Client(), admin = new Client(), worker = new Client(), other = new Client();
assert.equal((await student.send("/api/session")).user, null);
await student.send("/api/requests", undefined, 401);
await student.send("/api/login", {email:"student@campusfix.demo", password:"wrong"}, 401);
await student.login("student", "Student123!");
await admin.login("admin", "Admin123!");
await worker.login("technician", "Tech123!");
await other.login("omar", "Student123!");
const locations=await student.send("/api/locations");
const room=locations.rooms.find(i=>i.name==="Lecture Hall 101").id;
const report={title:"Native projector test",description:"Projector drops the HDMI signal",category:"it",room,device:"Projector",
  failure:"Equipment",users:"42",teaching:"yes",photo:png};
await student.send("/api/requests", {...report,users:"0"}, 400);
await student.send("/api/requests", {...report,photo:"data:image/png;base64,dGV4dA=="}, 400);
await student.send("/api/requests", report, 403, {"X-CSRF-Token":"wrong"});
assert.equal((await student.send("/api/requests")).some(entry=>entry.title===report.title),false);
const {id}=await student.send("/api/requests",report);
const url="/api/requests/"+id;
const item=await student.send(url);
assert.equal(item.details.users,42);
assert.match(item.tracking,/^CF-/);
const attachment="/api/attachments/"+item.attachments[0].id;
assert.equal((await student.send(attachment))[0],0xff);
await other.send(attachment,undefined,403);
await other.send(url,undefined,403);
await student.send(url+"/manage",{action:"status",status:"Under Review"},403);
await admin.send(url+"/manage",{action:"status",status:"Under Review"});
const options=await admin.send(url);
assert.equal(options.candidates[0].name,"Lina Farid");
const workerId=options.candidates.find(i=>i.name==="Samir Ali").id;
const lina=options.candidates[0].id;
assert.equal(options.candidates.length,2);
const settings=await admin.send("/api/settings");
const policies={priority_policy:"Teaching impact",assignment_policy:"Longest available",
  ...Object.fromEntries(Object.entries(settings.targets).map(([key,value])=>["target_"+key,value]))};
const initialOrder=await admin.send("/api/requests?sort=recommendation");
await admin.send("/api/settings",policies);
assert.deepEqual((await admin.send(url)).candidates.map(i=>i.name),["Samir Ali","Lina Farid"]);
const changedOrder=await admin.send("/api/requests?sort=recommendation");
assert.equal(changedOrder[0].recommendation.level,"Critical");
assert.notDeepEqual(initialOrder.map(i=>i.id),changedOrder.map(i=>i.id));
await admin.send(url+"/manage",{action:"assign",tech:lina});
const command=(await admin.send(url)).commands[0];
await admin.send(url+"/manage",{action:"undo",command:command.id});
assert.equal((await admin.send(url)).status,"Under Review");
await admin.send(url+"/manage",{action:"assign",tech:lina});
await admin.send(url+"/manage",{action:"reassign",tech:workerId});
const inbox=await worker.send("/api/notifications");
assert.ok(inbox.some(i=>i.event==="RequestReassigned" && i.incident_id===id));
const updatedCommand=(await admin.send(url)).commands[0];
await worker.send(url+"/action",{action:"start"},403);
await worker.send(url+"/action",{action:"accept"});
await admin.send(url+"/manage",{action:"undo",command:updatedCommand.id},409);
await worker.send(url+"/action",{action:"start"});
await worker.send(url+"/action",{action:"comment",note:"Testing HDMI connection"});
await worker.send(url+"/action",{action:"resolve",note:"Replaced cable"});
assert.ok((await student.send("/api/notifications")).some(i=>i.event==="RequestResolved" && i.incident_id===id));
await student.send(url+"/action",{action:"reopen",note:"Fault returned"});
assert.equal((await admin.send(url)).status,"Reopened");
await admin.send(url+"/manage",{action:"assign",tech:workerId});
await worker.send(url+"/action",{action:"accept"});
await worker.send(url+"/action",{action:"start"});
await worker.send(url+"/action",{action:"resolve",note:"Replaced input module"});
await student.send(url+"/action",{action:"close"});
await student.send(url+"/action",{action:"feedback",rating:5,note:"Working"});
const closed=await student.send(url);
assert.equal(closed.status,"Closed");
assert.equal(closed.feedback.rating,5);
assert.ok(closed.history.some(i=>i.event==="CommandUndone"));
const duplicates=await admin.send("/api/duplicates");
const duplicate=duplicates.find(i=>i.title==="Projector shows no picture");
const primary=duplicate.matches.find(i=>i.title==="Projector shows no image");
await admin.send("/api/requests/"+duplicate.id+"/manage",{action:"duplicate",primary:primary.id,note:"Same location and projector"});
assert.equal((await other.send("/api/requests/"+duplicate.id)).primary.id,primary.id);
assert.equal((await other.send("/api/requests/"+primary.id)).shared,true);
const metrics=await admin.send("/api/analytics?category=it");
assert.ok(metrics.summary["Resolved or closed"]>=1);
await admin.send("/api/campus",{kind:"building",name:"Native Test Annex"});
const building=(await admin.send("/api/locations")).buildings.find(i=>i.name==="Native Test Annex");
await admin.send("/api/campus",{kind:"room",building:building.id,floor:"1",name:"Testing Lab"});
assert.ok((await admin.send("/api/locations")).rooms.some(i=>i.name==="Testing Lab"));
await admin.send("/api/technicians",{name:"Native Technician",email:"native-test@campusfix.demo",
  password:"NativeTest123!",available:"yes",specialty:["plumbing"]});
assert.ok((await admin.send("/api/technicians")).some(i=>i.name==="Native Technician"));
await other.send("/api/register",{name:"Native Reporter",email:"native-reporter@campusfix.demo",password:"NativeTest123!",role:"admin"});
const registered=new Client();
assert.equal((await registered.login("native-reporter","NativeTest123!")).user.role,"reporter");
await registered.send("/api/settings",undefined,403);
await student.send("/api/notifications",{});
assert.equal((await student.send("/api/session")).unread,0);
const categoryExamples = [
  ["electrical", {equipment:"Outlet",hazard:"Yes",multiple:"No"}, "hazard", "Yes"],
  ["hvac", {unit:"Split AC",symptom:"Cooling",usable:"No"}, "usable", "No"],
  ["plumbing", {fault:"Leak",severity:"Major",damage:"Yes"}, "severity", "Major"],
  ["facilities", {fixture:"Table",damage_detail:"Loose top",prevents_use:"Yes"}, "fixture", "Table"],
];
for (const [category, attributes, key, value] of categoryExamples) {
  const common={title:"Native "+category+" example",description:"Category verification",room,category};
  await student.send("/api/requests",common,400);
  const created=await student.send("/api/requests",{...common,...attributes});
  const stored=await student.send("/api/requests/"+created.id);
  assert.equal(stored.category,category);
  assert.equal(stored.details[key],value);
  if (category==="electrical") assert.equal(stored.priority,"Critical");
}
console.log("Native C++ HTTP integration checks passed.");
