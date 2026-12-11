# Design pattern discussion guide

## Factory Method

**What varies?** Creation of the product responsible for a category’s rules. The abstract `MaintenanceRequestCreator` owns the shared workflow. Each concrete creator constructs one concrete `MaintenanceRequest` product. Electrical maps suspected wiring hazards to the common safety flag. IT validates an affected-user count. HVAC evaluates room usability. Plumbing checks leak severity and estimates urgency. Facilities tracks loss of normal use.

**Why this structure?** A direct implementation could put construction and validation branches in the submission path. A Simple Factory could move the selection to one method. The implemented Factory Method makes instantiation an override while sharing the entire creation workflow. The registry maps submitted category keys to creator instances. Parallel creator and product hierarchies add classes.

**Show it.** Submit IT and Electrical reports and compare their dynamic fields and persisted details. Open both concrete factory methods and the inherited `create()` method.

## Strategy

**What varies?** The two independent decisions are queue order and technician recommendation. `RequestPrioritizer` composes a `PrioritizationStrategy`. Safety First weighs urgency, Teaching Impact favors classroom disruption, and Waiting Time weighs elapsed time. `TechnicianAssignmentContext` composes an `AssignmentStrategy`. Least Workload counts active jobs, Longest Available uses availability duration, and Balanced combines capped duration with workload.

**Where do mandatory constraints belong?** The priority context handles suspected hazards before strategy scoring. The assignment context filters eligibility before ranking, and the maintenance receiver checks eligibility before persisting assignment. A single conditional service could implement all policies but would entangle ranking and enforcement. Separate strategies require named settings and test fixtures demonstrating their relative effects.

**Show it.** Keep the dataset fixed and change policies in Settings. Compare the explanations on the request queue and technician list. Administrators set the verified priority and choose an eligible technician.

## Observer

**What varies?** A maintenance change can have several independent reactions. `Subject` and `Observer` define the interfaces. `MaintenanceEventPublisher` dispatches a `MaintenanceEvent` to registered observers. `ActivityHistoryObserver` stores activity and assignment history. Role-specific observers choose recipients for notifications. Administrators receive new and reopened reports for triage.

**How are rollback and duplicate delivery handled?** Observers add rows through the same SQLite connection and transaction. A commit persists the incident and its reactions together. A failed transaction rolls them all back. The publisher registers one instance per observer type, the event tracks already notified recipients, and the database enforces one notification per recipient and activity. A new observer may be registered at app creation. Synchronous observers add work to the transaction, and external side effects would require a different delivery mechanism.

**Show it.** Assign the projector. Open the admin activity view and both recipients’ notification views. Point to the shared activity rather than counting separate status changes.

## Command

**What varies?** An administrator selects one operation from the management form. The controller is the client. It configures a concrete Command with the incident, actor, and operation parameters. `CommandManager` invokes it and stores the prior fields and incident version. `MaintenanceService` validates and applies the requested change. Assign, Reassign, Change Priority, and Update Status are separate concrete commands.

**Why can undo be refused?** A later mutation may change the incident version, and restoring a former technician requires current eligibility. Rejecting either case protects the newer state. The invoker only permits undo for eligible assignment, reassignment, priority, and review changes. Repair resolution, duplicate consolidation, and rejection do not have a reverse command. The cost is an audit record and version check for each administrative operation.

**Show it.** Assign the wrong eligible technician, undo before acceptance, and show the original command plus the compensation. Assign correctly and start work. Demonstrate that the earlier command is no longer reversible.

## C++ lecture examples and CampusFix

The lecture examples use virtual functions, abstract classes, and references to show responsibility and dispatch. CampusFix uses the same C++ mechanisms. Factory Method owns concrete products through `std::unique_ptr`. Strategy contexts hold references to interchangeable policies. Observer dispatch calls registered subscribers through the common interface. The HTTP and SQLite layers add authorization, atomic rollback, and durable audit state.

