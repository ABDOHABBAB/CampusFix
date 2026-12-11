import fs from "node:fs/promises";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
const library = process.env.CAMPUSFIX_ARTIFACT_PACKAGE;
const specifier = library ? pathToFileURL(require.resolve(library)).href : "@oai/artifact-tool";
const { Presentation, PresentationFile } = await import(specifier);
const deck = Presentation.create({ slideSize: { width: 1280, height: 720 } });
const colors = { navy: "#14243B", teal: "#087969", light: "#F3F6FA", white: "#FFFFFF", mute: "#485A74" };
const blank = { style: "solid", width: 0, fill: "none" };

function box(slide, name, left, top, width, height, fill = "none") {
  return slide.shapes.add({ name, geometry: "rect", position: { left, top, width, height }, fill, line: blank });
}

function text(slide, name, value, left, top, width, height, size, color = colors.navy, bold = false) {
  const shape = slide.shapes.add({ name, geometry: "textbox", position: { left, top, width, height }, line: blank });
  shape.text = value;
  shape.text.style = { typeface: "Arial", fontSize: size + "pt", color, bold, verticalAlignment: "top",
    insets: { left: 0, right: 0, top: 0, bottom: 0 } };
  return shape;
}

async function picture(slide, path, left, top, width, height) {
  const bytes = await fs.readFile(path);
  slide.images.add({ blob: bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength),
    contentType: "image/png", alt: path.split("/").at(-1), fit: "contain", position: { left, top, width, height } });
}

const slides = [
  ["When campus repairs start in scattered channels",
    [["Reports can get lost", "Calls and messages may omit the building, the equipment, or the person to contact."],
     ["Repair ownership can be unclear", "Reporters may submit the same fault again when they cannot see its progress."]],
    "Use a lecture hall projector as a fictional scenario. Ask who currently knows the location, urgency, and current owner of the repair. The project presents no institutional measurements."],
  ["CampusFix gives every report a repair record",
    [["Report", "Capture a location, category-specific details, and optional evidence."],
     ["Assign and resolve", "Review urgency, choose an eligible technician, and confirm the completed repair."]],
    "Screen capture from the local application. Explain that an emergency goes to the university’s emergency or safety personnel.", "evidence/01-landing.png"],
  ["Three roles share the maintenance workflow",
    [["Reporter", "Submits an incident, follows progress, and confirms or reopens a repair."],
     ["Technician", "Accepts the assigned job, posts updates, and documents the repair."],
     ["Administrator", "Reviews priority, assigns technicians, consolidates duplicates, and checks analytics."]],
    "Show that the same report has different controls by role. Tests also check that unrelated technicians and reporters cannot open protected requests."],
  ["The lifecycle enforces who can act and when",
    [["Normal flow", "Submitted → Under Review → Assigned → In Progress → Resolved → Closed"],
     ["Exception paths", "Reopened returns to triage. Rejected and Duplicate require a reason."]],
    "Emphasize that acceptance precedes work, and resolution requires repair notes. Only the reporter confirms closure in the normal workflow.", "docs/diagrams/rendered/lifecycle.png"],
  ["One C++ application owns the transaction",
    [["HTTP and presentation", "C++ endpoints enforce authorization. HTML, CSS, and JavaScript render each role’s workspace."],
     ["Workflow and persistence", "MaintenanceService coordinates rules. The database layer writes the incident and audit reactions to SQLite."]],
    "Follow a request from the browser to C++ and on to the shared database transaction. Cite the architecture diagram and cpp/server.cpp.", "docs/diagrams/rendered/architecture.png"],
  ["Factory Method creates category-specific products",
    [["Shared creation", "MaintenanceRequestCreator validates common inputs and assembles a persistent Incident."],
     ["Subclass responsibility", "ITRequestCreator returns an ITRequest that validates affected users and the failure type."]],
    "Course source: Lecture 6, Factory Pattern. Compare the IT and Electrical products. The registry selects a creator. The overridable factory method chooses the product.", "evidence/02-projector-report.png"],
  ["Strategy lets administrators change rankings",
    [["Prioritization", "Safety First, Teaching Impact, and Waiting Time emphasize different factors."],
     ["Assignment", "Least Workload, Longest Available, and Balanced rank eligible technicians."]],
    "Course source: Lecture 2, Strategy Pattern. Open Settings. Compare Lina and Samir with the same request. A suspected hazard stays Critical under all recommendation policies.", "evidence/03-review-and-recommendations.png"],
  ["Observer publishes assignment updates",
    [["Publisher", "MaintenanceEventPublisher notifies registered observers through update()."],
     ["Observers", "Activity history, reporter updates, and technician updates are staged with the incident change."]],
    "Course source: Lecture 3, Observer Pattern. Explain the in-app assignment notification and single shared activity. A separate administrator observer handles new and reopened reports. The transaction prevents notifications for operations that roll back.", "docs/diagrams/rendered/observer.png"],
  ["Command makes eligible admin changes reversible",
    [["Execution", "The route creates a command. CommandManager invokes it and saves prior state."],
     ["Undo", "A version check guards compensation. The original action remains in the audit trail."]],
    "Course sources: Lecture 9 and Lecture 10’s Command recap. Assign the wrong eligible technician, undo before acceptance, then assign correctly. Explain why repair work has no undo.", "docs/diagrams/rendered/command.png"],
  ["UML connects patterns to the maintenance model",
    [["Core relationships", "The service coordinates commands, category creation, and an event subject."],
     ["Persistent relationships", "Incident links the reporter, assigned technician, room, history, and optional primary report."]],
    "Use the integrated UML file for individual class names. On this slide follow the focused Factory Method extract, where generalization and creation dependencies are easier to see.", "docs/diagrams/rendered/factory-method.png"],
  ["A projector report ends with confirmed closure",
    [["Review and repair", "The administrator assigns the incident. The technician accepts, starts, and records the repair."],
     ["Reporter confirmation", "The reporter opens the resolution notification and closes the incident."]],
    "Source: Chrome browser demonstration and the recorded closure screenshot. The demo guide also covers a linked duplicate and a reopened facilities report.", "evidence/05-confirmed-closure.png"],
  ["The patterns concentrate different kinds of change",
    [["Construction and ranking", "Creator subclasses isolate category products. Policy implementations keep scoring independent of queue rules."],
     ["Reactions and administrative changes", "Observers isolate subscriber reactions. Commands preserve the data needed for guarded compensation."],
     ["Trade-offs", "More participant classes, synchronous observer work, and persistent command history."]],
    "Compare each design with a plausible direct implementation: conditional product construction, a single ranking method, notification calls in the service, and direct admin mutation."],
  ["Tests exercise the workflow and its safeguards",
    [["Automated verification", "The native HTTP integration script covers lifecycle, roles, uploads, ranking, and guarded undo."],
     ["Browser verification", "The projector scenario exercised all three roles in Chrome, including assignment undo and closure."]],
    "Source: scripts/check-cpp.mjs, scripts/browser-check.cjs, and evidence/. Use the analytics capture to discuss the definition of elapsed resolution time and configured targets.", "evidence/06-analytics.png"],
  ["A maintenance request now has visible ownership",
    [["Operational result", "CampusFix connects a campus report to an accountable technician and a recorded repair outcome."],
     ["Discussion", "Where do category rules live? Which constraints protect assignment? When is undo refused?"]],
    "Invite questions. Suggested split: one person covers the problem and roles, another explains how the four patterns cooperate, and another runs the demonstration if the team is large enough."],
];

const cover = deck.slides.add();
cover.background.fill = colors.navy;
box(cover, "Accent", 80, 180, 64, 8, "#70CEBB");
text(cover, "Title", "CampusFix", 78, 204, 880, 100, 65, colors.white, true);
text(cover, "Subtitle", "University Maintenance and Incident Management System", 82, 327, 1000, 60, 26, colors.white);
text(cover, "Tagline", "Report. Assign. Resolve.", 82, 430, 710, 46, 23, "#9AE4D4", true);
text(cover, "Course", "Software Design Patterns course project", 82, 600, 920, 38, 16, "#C3D2E6");
cover.speakerNotes.text = "Introduce CampusFix and the real-world coordination gap. The campus, incidents, and accounts used in the demo are fictional.";

for (const [index, [title, points, notes, exhibit]] of slides.entries()) {
  const page = deck.slides.add();
  page.background.fill = colors.light;
  text(page, "Title", title, 72, 65, 1140, 65, 32, colors.navy, true);
  const available = exhibit && await fs.access(exhibit).then(() => true, () => false);
  const columnWidth = available ? 391 : 1020;
  let top = 161;
  for (const [heading, description] of points) {
    text(page, "Panel heading", heading, 72, top, columnWidth, 40, 19, colors.teal, true);
    text(page, "Body", description, 72, top + 40, columnWidth, available ? 103 : 65, 18, colors.mute);
    top += available ? 159 : 139;
  }
  if (available) {
    box(page, "Exhibit background", 490, 150, 718, 488, colors.white);
    await picture(page, exhibit, 509, 169, 680, 450);
  }
  text(page, "Slide number", String(index + 2).padStart(2, "0"), 1160, 672, 50, 22, 11, colors.mute);
  page.speakerNotes.text = notes;
}

await fs.mkdir("instance/deck-preview", { recursive: true });
for (const [index, page] of deck.slides.items.entries()) {
  const image = await deck.export({ slide: page, format: "png", scale: 1 });
  await fs.writeFile("instance/deck-preview/" + String(index + 1).padStart(2, "0") + ".png",
    new Uint8Array(await image.arrayBuffer()));
}
await (await PresentationFile.exportPptx(deck)).save("docs/presentation/CampusFix.pptx");
