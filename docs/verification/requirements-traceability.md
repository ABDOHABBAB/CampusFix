# Official course requirements

Source: `Course Project.pdf`, three pages. Native verification runs against the compiled C++ executable using [HTTP integration checks](../../scripts/check-cpp.mjs) and the [Chrome scenario](../../scripts/browser-check.cjs). The [live guide](../presentation/live-demo.md) gives the click sequence. The [report](../report/CampusFix.md) follows the ten required headings. The [course alignment](course-alignment.md) documents the lecture evidence.

| Official requirement | Source | Status | Source, feature, and participants | Evidence, documentation, and demonstration | Limitations |
|---|---|---|---|---|---|
| Identify a real-world problem | §2 item 1 | Implemented and verified | Landing and About describe fragmented campus maintenance reporting | Report §1 and presentation opening | Scenario is fictional |
| Explain a proposed solution | §2 item 2 | Implemented and verified | Reporter, technician and administrator interfaces share a persistent Incident | Report §2. Open the three dashboards | Local campus deployment model |
| Select one or more studied patterns | §2 item 3 | Implemented and verified | Four active implementations in `cpp/patterns.hpp` and `cpp/service.hpp` | Report §3 and course alignment. Show the four workflow entry points | Academic scope is four patterns |
| Justify each pattern against its design problem | §2 item 4 | Implemented and verified | Creator isolates category validation, contexts isolate policy, publisher isolates reactions, invoker records undo | Report §4 and discussion guide. Explain the lifecycle choices | No quantitative maintainability study |
| Explain component responsibilities | §2 item 5 | Implemented and verified | Creator and products, strategy contexts, observer interfaces, command client and receiver | Report §5 and focused UML. Walk through review and assignment | Individual team explanation is assessed live |
| Provide a UML class diagram | §2 item 6 | Implemented and verified | Integrated model in `docs/diagrams/class-model.mmd` and four focused diagrams | Report §6 and diagram index. Trace arrows from route dependencies to the incident model | Framework internals and every ORM property are omitted |
| Develop a working application | §2 item 7 | Implemented and verified | `cpp/server.cpp`, `MaintenanceService`, SQLite, and role-specific HTML views | Native HTTP integration checks and browser evidence. Launch the demo | Local single-instance classroom application |
| Demonstrate design pattern interactions during operation | §2 item 8 | Implemented and verified | Shared submission, independent ranking policies, assignment reactions, compensating undo | Report §§7–8, live guide, Native HTTP integration checks and browser evidence | Session uses in-app notifications |
| Evaluate design with and without patterns | §2 item 9 | Implemented and verified | Comparisons with direct construction, service conditionals, direct notifications, direct mutation | Report §9 and discussion guide. Describe one benefit and one cost per pattern | Qualitative comparison |
| Supply all ten report sections | §3 | Implemented and verified | Markdown report, with code excerpts and linked UML | Report headings 1–10. Complete the cover before submitting | Institutional and team fields are placeholders |
| Present the problem, solution and application features | §4 items 1–2 | Implemented and verified | CampusFix presentation and live guide | Start with the campus maintenance scenario, then submit a projector incident | The team must give the presentation |
| Present pattern rationale, roles, interaction, design problem and benefits | §4 items 3–7 | Implemented and verified | Presentation modules for all four patterns and discussion guide | Show a recorded workflow, then use UML and the discussion guide to explain its decisions | The team must answer questions in person |
| Use practical patterns and demonstrate low coupling and high cohesion | §5 design instructions | Implemented and verified | MaintenanceService depends on Subject, strategies implement abstract C++ interfaces, factory products own category rules | Report §§4–9 and tests for creators, strategies, and observers | A new policy also needs a settings key |
| Submit materials to Eng. Rahma before discussion day | §5 submission instruction | Requires manual action | Project workspace, report, presentation and evidence | Fill in the cover and submit using course instructions | Schedule and submission channel are unspecified |
| Attend discussion and ensure participation by all team members | §5 attendance and participation | Requires manual action | Live guide and discussion guide | Agree on the team split and prepare each member to explain actual contributions | Team size, attendance and contributions are determined by the team |

## Additional brief verification

The implementation brief and C++ revision add the Windows stack, multiple access roles, maintenance workflow, attachment handling, recommendations, duplicate handling, analytics, and documentation formats. These extend the course's formal academic minimum.

| Feature group | Evidence |
|---|---|
| Role isolation, report creation, all five categories and lifecycle | Native HTTP integration checks for report creation, authorization, rollback, and image access. Demo data covers all five products. |
| Eligibility, priority policies and algorithm changes | Native policy switching checks and browser recommendation screenshot |
| Notification deduplication, rollback, assignment and history | Native checks for assignment and resolution notifications and failed-submission rollback |
| Reassignment, safe undo and conflict detection | Native checks for reassignment, successful undo, stale undo, and analytics |
| Duplicate review and reporter reopening | Native checks for duplicate consolidation, original report access, and reopening |
| Actual browser journey | `scripts/browser-check.cjs`, screenshots 01–06 in `evidence/` |
