# CampusFix

## University Maintenance and Incident Management System

**University** [University name]  
**Faculty** [Faculty name]  
**Course** [Course name]  
**Instructor** [Instructor name]  
**Team members** [Names]  
**Student IDs** [IDs]  
**Submission date** [Date]

## 1. Problem Description

A broken projector can interrupt a class while the lecturer searches for someone to contact. If the report goes through a phone call or private message, the maintenance team may receive an incomplete location, another student may report the same fault, and the original reporter may hear nothing about the repair. Similar gaps affect equipment, electrical faults, HVAC, plumbing, and damaged furniture. The scenario describes a plausible coordination problem on a university campus.

## 2. Application Overview

CampusFix gives each report a unique tracking number and stores its category, campus location, context, history, and optional photographs. A reporter can submit an issue, clarify details, follow notifications, confirm a repair, and request reopening. Administrators verify reports, set priorities, consolidate duplicates, maintain the campus directory, and review recorded workload and repair outcomes. Technicians accept eligible assignments, publish progress, upload evidence, and record repair notes.

A report passes through Submitted, Under Review, Assigned, In Progress, Resolved, and Closed. Reopened requests return to review or assignment. Rejected and Duplicate preserve the report and reason in history. The maintenance service enforces transitions and role permissions. The application advises reporters to contact their university’s emergency or safety personnel for emergencies.

## 3. Selected Design Patterns

Factory Method is a creational pattern that delegates concrete product creation to a creator subclass. Strategy is a behavioral pattern that encapsulates replaceable algorithms. Observer is a behavioral pattern that distributes changes to independent subscribers. Command is a behavioral pattern that packages operations with their parameters and receiver. The corresponding sources are Lectures 6, 2, 3, and 9, with the Command recap in Lecture 10. The [course alignment](../verification/course-alignment.md) lists all inspected lectures and the references given in Lecture 1.

Lecture 1 lists Eric Freeman and Elisabeth Robson’s *Head First Design Patterns*, second edition, O’Reilly Media, 2020, as the primary reference. It names Erich Gamma, Richard Helm, Ralph Johnson, and John Vlissides’s *Design Patterns: Elements of Reusable Object-Oriented Software* as a supplementary reference.

## 4. Design Problem

The facilities problem concerns lost reports and unclear repair ownership. The design problems concern how the software supports variation without entangling unrelated responsibilities. Submission needs category-specific validation without repeating common construction. Ranking needs policy changes while preserving safety and eligibility constraints. Status changes need multiple independent reactions. Administrative operations need uniform logging and enough context to reverse an eligible change safely.

## 5. Pattern Components and Roles

`MaintenanceRequest` specifies category validation. `ElectricalRequest`, `ITRequest`, `HVACRequest`, `PlumbingRequest`, and `FacilitiesRequest` supply fields and derive factors used by triage. Each corresponding creator overrides `factory_method()`. The abstract `MaintenanceRequestCreator` validates common fields and produces normalized data. `MaintenanceService` writes incident and category details to SQLite.

`PrioritizationStrategy` has Safety First, Teaching Impact, and Waiting Time implementations. Their context, `RequestPrioritizer`, applies the critical hazard rule and sorts the results. `AssignmentStrategy` has Least Workload, Longest Available, and Balanced Assignment implementations. `TechnicianAssignmentContext` prepares eligible technician records, then delegates scoring.

`Subject` and `Observer` define subscription and update contracts. `MaintenanceEventPublisher` invokes the Activity History, Reporter Notification, Technician Notification, and Administrator Notification observers. The administrator observer alerts the triage team to new and reopened reports. The activity entry links the audit action and any related notification to the incident.

`Command` defines execution and compensation. `AssignTechnicianCommand`, `ReassignTechnicianCommand`, `ChangePriorityCommand`, and `UpdateRequestStatusCommand` delegate to the receiver, `MaintenanceService`. The route is the client, and `CommandManager` invokes the operation, records prior values, and validates version and authorization on undo.

## 6. UML Class Diagram

The [diagram index](../diagrams/index.md) links the integrated UML model, four pattern diagrams, relational schema, lifecycle, and sequence diagrams. Generalization connects creator subclasses and specialized products to their abstract C++ base classes. The two contexts retain a strategy by composition. The publisher retains observer references and can remove a subscriber. Commands depend on the receiver, and the manager operates on the command abstraction. The relational diagram shows how an incident references its specialized data, users, campus room, and any primary request.

[Factory Method UML](../diagrams/rendered/factory-method.svg)  
[Strategy UML](../diagrams/rendered/strategy.svg)  
[Observer UML](../diagrams/rendered/observer.svg)  
[Command UML](../diagrams/rendered/command.svg)

## 7. Implementation

The C++20 server uses virtual functions to select a concrete product. This line comes from `MaintenanceRequestCreator::classify()` in `cpp/patterns.hpp`. The creator calls the product’s `validate()` and `factors()` methods. The maintenance service persists the resulting category and details.

```cpp
const auto product = factory_method();
```

Each policy implements `score()`. The priority context gives a suspected hazard an invariant rank.

```cpp
if (flag(item,"safety")) return {{"level","Critical"},{"score",100.0},
    {"reason","Suspected hazard requires immediate safety review"}};
const auto [score,reason]=strategy.score(item);
```

The publisher invokes each registered observer with the same database connection inside the HTTP transaction.

```cpp
for (const auto* observer:observers) observer->update(db,e);
```

The invoker rejects undo if the saved version differs from the current incident version. Compensation appends history and preserves the original operation record.

```cpp
require(flag(record,"reversible") && record["undone_at"].is_null()
    && record["version"]==item["version"],
    "That operation can no longer be safely undone.",409);
```

SQLite enforces foreign keys and notification uniqueness. The server serializes database access and rolls back uncommitted changes through an RAII transaction. Windows CNG derives salted PBKDF2-SHA256 password hashes. Browser writes use a session-bound CSRF token. The server decodes and re-encodes JPEG and PNG uploads before storing them as private attachment rows.

## 8. Component Interaction

On submission the HTML form calls the native C++ endpoint, which invokes the receiver, which selects a creator and delegates to its template workflow. The resulting incident and initial activity commit together. During review, an administrator can switch the two ranking strategies independently. Assignment builds a command, the receiver checks eligibility, and the observer chain records the transition and notifies both recipients. Undo can restore the preceding assignment state as a new event before the technician accepts. The technician then accepts the correct assignment, starts work, posts an update, and resolves the issue. The reporter confirms closure and may rate the work.

A duplicate is linked to a primary report after review. Its original text, attachments, reporter, and tracking number remain in the duplicate record. A secondary reporter can see selected primary progress and receives status updates. The matching heuristic can miss paraphrases or suggest unrelated incidents with similar wording, so authorization and human review govern consolidation.

## 9. Benefits of Using the Pattern

Direct category construction would put product selection in the workflow. Factory Method keeps the setup in one inherited method and independently tests product rules, at the cost of two small hierarchies. A Simple Factory centralizes construction in a selector. Here the registry chooses a creator, and subclass dispatch supplies the product.

A conditional ranking service could handle each policy in one place. Strategy makes policy changes local and allows independent test data, while a shared constraint layer still protects invariants. Direct notification calls would make the receiver responsible for all recipients and audit persistence. Observer allows each reaction to change independently, with synchronous transaction cost as its trade-off.

A direct assignment call can work for simple interfaces. Command gives the system a persistent description of what occurred and the prior state needed for a guarded rollback. Its cost is history storage, optimistic versioning, and defined compensation rules. The four patterns collectively support cohesion, low coupling, composition, dependency inversion, and extensibility through defined interfaces.

## 10. Conclusion

CampusFix tracks campus facilities reports from submission to repair confirmation. The four patterns address different changes inside that workflow. Factory Method handles category construction, Strategy handles policy choice, Observer handles dependent reactions, and Command handles administrative execution and compensation. The accompanying demo and traceability checklist show how these responsibilities are exercised in a running application.

