# Course alignment

The official project brief requests at least one appropriate pattern studied in the course. Its nine requirements, ten report sections, and presentation and submission obligations are mapped in [requirements traceability](requirements-traceability.md).

| Lecture file inspected | Actual content | CampusFix application |
|---|---|---|
| Lec 1 Design_Patterns_ch1.pdf | Introduction, changing behavior in the duck example, encapsulation, references | Separates changing validation and ranking rules |
| Lec 2 Design_Patterns.pdf | Design principles, duck behavior composition, formal Strategy definition | Priority and assignment families, replaceable at runtime |
| Lec 3 Observer_Pattern.pdf | Weather monitor, subject and observer protocols, notifications and loose coupling | Publisher decouples the maintenance receiver from audit and notification reactions |
| Lec 4 Decorator_Pattern_ch3 part1.pdf | Starbuzz, class explosion, composition, Open/Closed Principle | The principle motivates independent extension points |
| Lec 5 Decorator_Pattern part2.pdf | Starbuzz recap and decorator composition examples | Reviewed for composition trade-offs |
| Lec 6 Factory_Pattern.pdf | Pizza store products, Simple Factory, Factory Method, dependency inversion | Creator subclasses instantiate validated products through the common workflow |
| Lec 7 Singleton_Pattern.pdf | Shared logger, cache, pool, and single-instance construction | Application dependencies belong to the C++ Application instance |
| Lec 8 Singleton_Pattern part2.pdf | Lazy initialization and synchronization approaches | Reviewed when defining application and transaction scopes |
| Lec 9 Command_Pattern.pdf | Home automation remote, command participants, encapsulation and undo | Persistent command records with compensating request events |
| Lec 10 Adapter_Pattern.pdf | Command recap and saved-state undo, followed by Adapter examples and UML | Saved-state discussion supports Command. The filename identifies Adapter and omits the opening Command material. |

The workspace was initially empty. The official brief was found in the neighboring HAM folder and the ten numbered lectures on the Desktop. The verified copies of Lectures 2 and 3 lack the `(1)` suffix in the pasted brief. Lecture 6 uses an Observer running header on Factory slides, and Lecture 10 uses an Observer running header during its early Command recap. The section contents determine the mapping.

## References given in Lecture 1

- Eric Freeman and Elisabeth Robson. *Head First Design Patterns*. 2nd ed. O’Reilly Media, 2020.
- Erich Gamma, Richard Helm, Ralph Johnson, and John Vlissides. *Design Patterns: Elements of Reusable Object-Oriented Software*.

