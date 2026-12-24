# UML Diagrams — Entretien Garanti

This directory contains three PlantUML diagrams representing the actual
implementation in `app.py`, `src/*.py`, and the SQLite schema in
`src/database.py`.

| File | Type | Purpose |
|---|---|---|
| `use_case.puml` | Use case diagram | Functional scope — actors and use cases |
| `class_diagram.puml` | Conceptual domain class diagram | Domain entities — data model, NOT Python classes |
| `sequence_diagram.puml` | Sequence diagram | Runtime interaction for the "save application" flow, including the plan limit check, stopping-rule check, and the interview-triggered persistence |

## Rendering

To render any `.puml` file to SVG/PNG:

```bash
# Local (Java required)
java -jar plantuml.jar docs/uml/use_case.puml

# Online (paste the content)
https://www.plantuml.com/plantuml/uml/