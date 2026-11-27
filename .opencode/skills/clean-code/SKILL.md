---
name: clean-code
description: Clean Code principles from Robert C. Martin's book - naming, functions, comments, formatting, objects, error handling, tests, classes, and design smells
license: MIT
compatibility: opencode
metadata:
  audience: all-agents
  workflow: development
  opencode/slash: "false"
  opencode/autoinvoke: "true"
---

# Clean Code Skill

Based on *Clean Code: A Handbook of Agile Software Craftsmanship* by Robert C. Martin.

All agents MUST follow these Clean Code principles when writing, reviewing, or refactoring code.

---

## 1. Meaningful Names (Chapter 2)

### Intention-Revealing Names
- Names should answer: Why does it exist? What does it do? How is it used?
- If a name requires a comment, it does not reveal its intent.
- **Bad**: `int d;` // elapsed time in days
- **Good**: `int elapsedTimeInDays; int daysSinceCreation; int fileAgeInDays;`

### Avoid Disinformation
- Avoid words whose meanings vary from intended meaning (e.g., `hp`, `aix`, `sco`).
- Do not call a grouping `accountList` unless it is actually a `List`.
- Beware names that vary only subtly (e.g., `a` vs `a1`).

### Make Meaningful Distinctions
- `theList`, `list`, `aList` are meaningless distinctions.
- Use `source`/`destination`, `first`/`second`, etc.

### Use Pronounceable Names
- **Bad**: `genymdhms` (generation year month day hour minute second)
- **Good**: `generationTimestamp`

### Use Searchable Names
- Avoid single-letter names except for short loops (`i`, `j`, `k`).
- `MAX_CLASSES_PER_STUDENT` is searchable; `mcs` is not.

### Avoid Encodings
- No Hungarian notation (`sPhone`, `iAge`).
- No member prefixes (`m_name`).
- No interface encoding (`IShape`, `ShapeImpl`).

### Avoid Mental Mapping
- Single-letter names require readers to map back to meaning.
- Avoid `r` for `lowerCaseUrl` or `u` for `user`.

### Class Names
- Should be nouns or noun phrases (`Customer`, `WikiPage`, `AddressParser`).
- Avoid words like `Manager`, `Processor`, `Data`, `Info` unless necessary.
- Avoid verbs in class names.

### Method Names
- Should be verbs or verb phrases (`postPayment`, `deletePage`, `save`).
- Accessors, mutators, predicates use `get`, `set`, `is`.

### Don't Be Cute
- Avoid puns and culture-specific humor in names.
- Avoid `eatMyShorts` instead of `writeToFile`.

### Pick One Word per Concept
- Use `fetch`, `retrieve`, or `get` consistently across all code — not all three.
- Avoid using `controller`, `manager`, `driver` interchangeably.

### Use Solution Domain Names
- Use CS terms: `algorithm`, `account`, `visitor`, `proxy`, `factory`.
- Programmers will understand these terms.

### Use Problem Domain Names
- Use names from the problem domain when no technical term fits.
- `bankAccount`, `trade`, `userSession` instead of `dataObject`.

### Add Meaningful Context
- `firstName`, `lastName`, `street`, `houseNumber`, `city`, `state`, `zipcode`
  grouped as `Address` class provide context.

### Don't Add Gratuitous Context
- Avoid prefixing every class name: `GSDAccountAddress` vs `AccountAddress`.
- Short names are generally preferable to long ones if context is clear.

---

## 2. Functions (Chapter 3)

### Small Functions
- Functions should be small — very small.
- **Hardly ever 20 lines long.**
- Blocks within `if`, `else`, `while` should be one line — probably a function call.
- Indent level should not exceed one or two levels.

### Do One Thing
- **FUNCTIONS SHOULD DO ONE THING. THEY SHOULD DO IT WELL. THEY SHOULD DO IT ONLY.**
- If a function does more than one thing, extract until each does one thing.

### One Level of Abstraction per Function
- Mixing levels of abstraction within a function is confusing.
- If a function does "one thing," all statements should be at the same level of abstraction.

### The Stepdown Rule
- Read code from top to bottom like a newspaper.
- High-level functions first, then lower-level functions below.
- Each function should be followed by those at the next level of abstraction.

### Switch Statements
- Avoid switch statements where possible.
- Use polymorphism instead.

### Descriptive Names
- Long descriptive names are better than short cryptic names.
- Long descriptive names are better than long descriptive comments.
- Choose names that say what the function does.

### Function Arguments
- Ideal number: **zero (niladic)**.
- Next: one (monadic), two (dyadic).
- Avoid three (triadic) unless there is special justification.
- More than three requires significant justification.
- Flag arguments are a sign the function does more than one thing.
- Avoid output arguments.
- Use argument objects when you need more than 2-3 arguments.

### Verb and Keyword Pairs
- Method name + argument should form a verb/noun phrase.
- `write(field)` instead of `writeField(name)`.
- `assertExpectedEqualsActual(expected, actual)` reads clearly.

### Have No Side Effects
- Side effects are lies — they promise to do one thing but do hidden things.
- Temporal coupling: `checkPassword()` also initializes session — bad.
- If a function must have side effects, name it to reveal them.

### Command Query Separation
- Functions should either do something (command) or answer something (query), not both.
- **Bad**: `public boolean set(String attribute, String value)` — sets AND returns old value.

### Prefer Exceptions to Returning Error Codes
- Returning error codes forces callers to check immediately — easy to forget.
- Use exceptions to separate error handling from business logic.

### Extract Try/Catch Blocks
- Extract bodies of `try` and `catch` blocks into functions.
- Functions should either `try`, `catch`, or `do` — not all three.

### Don't Repeat Yourself (DRY)
- Duplication is the primary enemy of clean code.
- Eliminate duplication at every opportunity.

### Structured Programming
- Functions should have one entry and one exit.
- Avoid `break`, `continue`, and multiple `return` statements when possible.
- Small functions rarely need guard clauses.

---

## 3. Comments (Chapter 4)

### General Principle
- **Comments are always failures** — we cannot always express ourselves in code.
- Good code with few comments is superior to bad code with many comments.
- Don't comment bad code — rewrite it.

### Good Comments
- **Legal**: Copyright, license statements.
- **Informative**: Explains non-obvious regex patterns, API usage.
- **Explanation of Intent**: Why a decision was made (not what the code does).
- **Clarification**: Translating obscure arguments/return values (rare).
- **Warning of Consequences**: Alerting to non-obvious side effects.
- **TODO Comments**: Temporary — should be resolved soon.
- **Amplification**: Emphasizing the importance of something seemingly insignificant.
- **Javadocs in Public APIs**: For public API documentation.

### Bad Comments
- **Mumbling**: Vague, unclear comments.
- **Redundant**: `// The constructor` before a constructor.
- **Misleading**: Comments that imply more than they deliver.
- **Mandated Comments**: "Every function must have a javadoc" — leads to noise.
- **Journal Comments**: `// Added by Jim on 12/22/2004` — use source control.
- **Noise Comments**: `// default constructor` — obvious from code.
- **Scary Noise**: Commented-out code, HTML comments.
- **Position Markers**: `// Actions ///////////////////////////////////////////////////////`
- **Closing Brace Comments**: `} // end while` — function too long if needed.
- **Attributions and Bylines**: `// Jim added this` — use source control.
- **Commented-Out Code**: Delete it — source control keeps history.

### Don't Use a Comment When You Can Use a Function or Variable
- **Bad**: `// Check if employee is eligible for full benefits`
  `if ((employee.flags & HOURLY_FLAG) && employee.age > 65)`
- **Good**: `if (employee.isEligibleForFullBenefits())`

---

## 4. Formatting (Chapter 5)

### General Principle
- Code formatting is about **communication** — the professional developer's first order of business.
- Team should agree on ONE set of formatting rules.
- Use automated tools (formatters, linters) to enforce rules.

### Vertical Formatting
- **Small files**: Typically under 200 lines, rarely over 500.
- **Newspaper Metaphor**: Name tells you what it's about; top = high-level concepts, bottom = details.
- **Vertical Openness**: Blank lines separate concepts — each blank line is a visual cue.
- **Vertical Density**: Lines closely related should appear vertically close.
- **Vertical Distance**: Local variables should be declared close to their usage.
- **Vertical Ordering**: Caller above callee; dependent functions close together.

### Horizontal Formatting
- **Horizontal Openness**: Use whitespace around operators and assignments.
- **Horizontal Alignment**: Avoid excessive alignment — it becomes noise when code changes.
- **Indentation**: Consistent indentation to show scope.
- **Dummy Scopes**: Avoid empty scopes (`{}`) just for formatting.
- **Team Rules**: Follow team-agreed formatting rules.

### Uncle Bob's Formatting Rules
- Keep vertically dense but not crowded.
- Use blank lines to separate related concepts.
- Declare variables close to use.
- Instance variables at top of class.
- Called functions below calling functions.

---

## 5. Objects and Data Structures (Chapter 6)

### Data Abstraction
- Hide implementation details behind abstractions.
- A class doesn't just push variables out through getters/setters — it exposes abstract interfaces.
- Don't blithely add getters and setters.

### Data/Object Anti-Symmetry
- **Objects**: Hide data behind abstractions, expose functions that operate on data.
- **Data Structures**: Expose data, have no meaningful functions.
- They are virtual opposites — use the right one for the job.

### Law of Demeter
- A method `f` of class `C` should only call methods of:
  1. `C`
  2. Objects created by `f`
  3. Objects passed as arguments to `f`
  4. Objects held in instance variables of `C`
- **Train Wrecks**: Avoid `a.getB().getC().getD()` — too many navigations.

### Hiding Structure
- Expose abstractions, not implementation details.
- `getPercentFuelRemaining()` instead of `getGallonsOfGasoline()`.

### Data Transfer Objects (DTOs)
- Data structures with public variables and no functions.
- Valid for crossing boundaries (database, network).
- Don't mix DTOs with objects that have behavior.

### Active Record
- Special case: objects that are data structures with navigation methods (find, save).
- Business rules should not be in Active Record objects — keep them separate.

---

## 6. Error Handling (Chapter 7)

### Use Exceptions Rather Than Return Codes
- Return codes clutter callers — easy to forget to check.
- Exceptions separate error handling from business logic.

### Write Your Try-Catch-Finally Statement First
- Try blocks define transaction scope — catch leaves program in consistent state.
- Start with try-catch-finally when writing code that could throw exceptions.
- Drives what callers should expect no matter what goes wrong.

### Use Unchecked Exceptions
- Checked exceptions violate OCP (throwing new exception requires catching everywhere).
- Prefer unchecked (runtime) exceptions where possible.

### Provide Context with Exceptions
- Include enough information to diagnose the error.
- Include operation that failed and type of failure.
- Create specific exception classes.

### Define Exception Classes in Terms of a Caller's Needs
- Name exceptions for what caller needs to know, not for where error occurred.
- **Bad**: `DeviceShutDownError` (focuses on source)
- **Better**: `StorageException` (focuses on caller impact)

### Define the Normal Flow
- Don't use exceptions for control flow.
- Use exceptions for exceptional cases only.

### Don't Return Null
- Returning null creates work for caller and potential NPE.
- Return empty collections, Option/Maybe, or Special Case object.
- **Never pass null** either — throw `IllegalArgumentException`.

---

## 7. Boundaries (Chapter 8)

### Using Third-Party Code
- Don't let third-party code leak into your codebase.
- Wrap third-party APIs in your own classes/interfaces.
- Write learning tests to understand third-party boundaries.

### Clean Boundaries
- Keep boundaries clean — your code should not know about third-party details.
- Use Adapter pattern to translate between third-party and your domain.

---

## 8. Unit Tests (Chapter 9)

### The Three Laws of TDD
1. You may not write production code until you have written a failing unit test.
2. You may not write more of a unit test than is sufficient to fail (not compiling is failing).
3. You may not write more production code than is sufficient to pass the currently failing test.

### Keeping Tests Clean
- **Tests must be maintained to the same standards as production code.**
- Dirty tests are equivalent to, or worse than, no tests.
- As production code evolves, tests must change — dirty tests make this hard.

### Clean Tests
- **Readable**: Tests should be clear and expressive.
- **Domain-Specific Testing Language**: Use helper functions to make tests read like domain specifications.
- **One Assert per Test**: Each test should verify one concept.
- **Single Concept per Test**: Don't test multiple unrelated things in one test.

### F.I.R.S.T Principles
- **Fast**: Tests should run quickly — slow tests won't be run.
- **Independent**: Tests should not depend on each other.
- **Repeatable**: Tests should pass in any environment.
- **Self-Validating**: Tests should return boolean pass/fail — no manual inspection.
- **Timely**: Tests written just before production code (TDD).

---

## 9. Classes (Chapter 10)

### Class Organization
- Public static constants first, then private static, then private instance variables.
- Public functions follow variables.
- Private utilities called by a public function should follow immediately after (stepdown rule).

### Encapsulation
- Keep variables and utility functions private.
- Loosen encapsulation only as last resort (tests rule — make protected if needed).

### Classes Should Be Small
- Count responsibilities, not lines.
- **Single Responsibility Principle (SRP)**: A class should have one reason to change.
- Cohesion: Methods should use instance variables — high cohesion means many methods share same variables.
- Maintaining cohesion results in many small classes.

### Organizing for Change
- Isolate from change using interfaces and abstraction.
- Depend on abstractions, not concretions (Dependency Inversion Principle).

---

## 10. Systems (Chapter 11)

### Separate Constructing a System from Using It
- Startup: construction phase — wire dependencies.
- Runtime: logic phase — use constructed system.
- Use Dependency Injection, Factories.

### Dependency Injection
- Separates concerns — construction from use.
- Enables testing with mocks.

### Scaling Up
- Systems grow by adding small, focused classes — not by making classes bigger.
- Use Aspect-Oriented Programming for cross-cutting concerns sparingly.

### Test Drive the System Architecture
- Architecture should emerge from tests — testable design drives good architecture.

### Use Standards Wisely
- Only when they add demonstrable value.
- Don't let standards drive design.

---

## 11. Emergence / Simple Design (Chapter 12)

### Kent Beck's Simple Design Rules (in order of importance):
1. **Runs all the tests** — system verifiably works as intended.
2. **Contains no duplication** — eliminate all duplication.
3. **Expresses the intent of the programmer** — names, structure reveal intent.
4. **Minimizes the number of classes and methods** — keep it small.

### No Duplication
- Duplication is the primary enemy of clean code.
- Lines that look alike = duplication.
- Lines that are similar → refactor to be alike.
- Duplication of implementation: `isEmpty()` returning `0 == size()`.
- Eliminate duplication even in tiny amounts — it leads to SRP violations.

### Expressiveness
- Code should clearly express what it does.
- Names, structure, comments all contribute to expressiveness.

### Minimal Classes and Methods
- Keep system small — but not at the expense of rules 1-3.

---

## 12. Concurrency (Chapter 13)

### Single Responsibility Principle
- Concurrency-related code should be separated from other concerns.

### Limit Scope of Data
- Minimize data shared between threads.

### Use Copies of Data
- Prefer copying data over sharing mutable data between threads.

### Threads Should Be Independent
- Each thread should have its own client view of data.

### Know Your Library / Execution Models
- Producer-consumer, readers-writers, dining philosophers.
- Beware dependencies between synchronized methods.
- Keep synchronized sections small.

---

## 13. Smells and Heuristics (Chapter 17)

### Comments (C1-C5)
- C1: Inappropriate information in comments.
- C2: Obsolete comment.
- C3: Redundant comment.
- C4: Poorly written comment.
- C5: Commented-out code — **delete it**.

### Environment (E1-E2)
- E1: Build requires more than one step.
- E2: Tests require more than one step.

### Functions (F1-F4)
- F1: Too many arguments.
- F2: Output arguments.
- F3: Flag arguments.
- F4: Dead function.

### General (G1-G36)
- G1: Multiple languages in one source file.
- G2: Obvious behavior is unimplemented.
- G3: Incorrect behavior at boundaries.
- G4: Overridden safeties.
- G5: Duplication — **eliminate it**.
- G6: Code at wrong level of abstraction.
- G7: Base classes depending on derivatives.
- G8: Too much information.
- G9: Dead code — **delete it**.
- G10: Vertical separation — related concepts close together.
- G11: Inconsistency — follow conventions.
- G12: Clutter — remove unused code.
- G13: Artificial coupling — hide unrelated features.
- G14: Feature Envy — method more interested in other class.
- G15: Selector arguments — flag arguments.
- G16: Obscured intent — make intent clear.
- G17: Misplaced responsibility.
- G18: Inappropriate static.
- G19: Use explanatory variables.
- G20: Function names should say what they do.
- G21: Understand the algorithm.
- G22: Make logical dependencies physical.
- G23: Prefer polymorphism to if/else or switch/case.
- G24: Follow standard conventions.
- G25: Replace magic numbers with named constants.
- G26: Be precise.
- G27: Structure over convention.
- G28: Encapsulate conditionals.
- G29: Avoid negative conditionals.
- G30: Functions should do one thing.
- G31: Hidden temporal couplings.
- G32: Don't be arbitrary.
- G33: Encapsulate boundary conditions.
- G34: Functions should descend only one level of abstraction.
- G35: Keep configurable data at high levels.
- G36: Avoid transitive navigation.

### Java (J1-J3)
- J1: Avoid long import lists — use specific imports, not wildcards.
- J2: Don't inherit constants.
- J3: Constants vs Enums — use enums for related constants.

### Names (N1-N7)
- N1: Choose descriptive names.
- N2: Choose names at appropriate level of abstraction.
- N3: Use standard nomenclature where possible.
- N4: Unambiguous names.
- N5: Use long names for long scopes.
- N6: Avoid encodings.
- N7: Names should describe side-effects.

### Tests (T1-T9)
- T1: Insufficient tests.
- T2: Use a coverage tool!
- T3: Don't skip trivial tests.
- T4: An ignored test is a question about ambiguity — fix or delete.
- T5: Test boundary conditions.
- T6: Exhaustively test near bugs.
- T7: Patterns of failure are revealing.
- T8: Test coverage patterns can be revealing.
- T9: Tests should be fast.

---

## How to Apply This Skill

1. **Before writing code**: Review naming conventions and function size limits.
2. **While writing**: Apply single responsibility, DRY, and command-query separation.
3. **After writing**: Run formatter, check for smells, ensure tests pass.
4. **During review**: Check for commented-out code, long functions, duplicated logic, and misleading comments.