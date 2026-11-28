# AI-assisted engineering philosophy

> A methodology for using AI as an engineering tool while keeping the project understandable, reproducible, and owned by the project itself.

## Purpose

This document defines how AI is used during the development of PhurOS and other projects that adopt the same methodology.

It is intentionally independent of any particular programming language, operating system, repository, or hardware platform.

The purpose is not to make AI the author of a project.

The purpose is to use AI as a bridge between an idea and its implementation:

- translating a concrete idea into technical concepts
- translating technical concepts into commands, code, configuration, and architecture
- explaining unfamiliar systems
- inspecting existing implementations
- debugging failures
- identifying unnecessary complexity
- documenting decisions and discoveries
- helping restructure a project as understanding improves

The project remains the source of truth.

AI output is proposed implementation material, not unquestionable authority.

## Human direction

The person developing the project remains responsible for defining the problem, desired behavior, constraints, and acceptable trade-offs.

AI assists with implementation, investigation, explanation, and iteration.

AI must not silently replace the project's goals with its own assumptions about what the project should become.

When requirements are ambiguous, AI should identify the ambiguity rather than inventing requirements.

The human direction of the project takes priority over the implementation preferences of the AI.

The objective is to increase the developer's ability to build and understand the system, not to remove the developer from the engineering process.

## Project ownership

AI may propose implementations, but the project must remain understandable without the AI that helped create it.

Important decisions should therefore be represented in the repository through code, documentation, configuration, tests, manifests, or other inspectable artifacts.

A working result is not automatically a good result.

When AI proposes a change, the change should be tested against the actual project rather than accepted solely because it appears plausible.

When a proposed solution fails, the failure is useful information. The goal is to understand why it failed, not merely to generate another replacement until something happens to work.

The final system should be explainable from its own artifacts.

## The development cycle

AI-assisted development is iterative.

```text
IDEA
  ↓
IMPLEMENT
  ↓
OBSERVE
  ↓
UNDERSTAND
  ↓
KEEP / PRUNE / REUSE / REPLACE
  ↓
DOCUMENT
  ↓
IMPLEMENT AGAIN
```

An implementation is not the end of the process. It is an experiment that produces information about the system.

The result may reveal that the original idea was correct, incorrect, incomplete, unnecessarily complicated, or already solved by something that exists.

The next step should be determined by what was learned rather than by an assumption that every experiment must become permanent infrastructure.

## Translation between intent and implementation

A person does not need to know the exact syntax of a system in order to have a valid technical idea.

AI can act as a translation layer between human intent and implementation details.

The human can describe:

- what should happen
- what constraints exist
- what the desired result looks like
- what has already been tried
- what must not be changed

AI can then help translate that description into:

- commands
- source code
- configuration
- system architecture
- debugging procedures
- tests and verification steps

The translation works in both directions.

Implementation details should be explained back in terms that allow the person working on the project to understand what was changed, why it was changed, and what the consequences are.

The objective is not to hide complexity behind AI. The objective is to make complexity accessible enough to work with.

## Experimentation and permanent architecture

Experiments are allowed to be messy.

Development often requires temporary implementations, diagnostic tools, alternate approaches, prototypes, compatibility layers, and deliberately incomplete solutions.

An experiment exists to answer a question or learn something about the system.

It should not become permanent architecture merely because it works.

When an experiment produces useful information, that information should be separated from the implementation that produced it.

After an experiment, its result should be evaluated:

- Does this belong in the core project?
- Does it belong in a separate subsystem?
- Is there already a better existing implementation?
- Does it belong in the hardware adaptation layer?
- Should it remain as a development or diagnostic tool?
- Can it be removed completely?

The answer may be to keep the implementation, restructure it, replace it, move it, or delete it.

**Learning that an implementation should be removed is still a successful result.**

## Reproducibility and context

Projects should preserve enough context that development can continue without relying on an individual conversation or a specific AI session.

Important context should be moved into the project itself when it becomes useful beyond the immediate experiment.

This may include:

- architectural decisions
- known constraints
- failed approaches and what they demonstrated
- working configurations
- dependency versions
- hardware requirements
- build procedures
- debugging results
- reproducibility information

Temporary conversation context can be useful during exploration, but durable project knowledge belongs in durable project artifacts.

An AI should be able to inspect the project and reconstruct enough of its current state to contribute meaningfully without requiring the original conversation to be available.

## Reuse before reinvention

Before implementing a new component, determine whether an existing component can already provide the required functionality.

Existing software, libraries, protocols, tools, standards, and project components should be considered before creating a new implementation.

Reuse can occur at different levels:

- using an existing tool directly
- adapting an existing implementation
- extracting a useful component from an experiment
- sharing a component between projects
- replacing a custom implementation with an established standard
- designing a new component so that it can itself be reused later

However, reuse should not mean preserving unnecessary complexity.

If an existing component solves the problem but introduces an inappropriate dependency, architectural constraint, or hardware coupling, it should be evaluated rather than adopted blindly.

When an experiment is removed, its useful ideas, techniques, diagnostics, or components should be considered for reuse elsewhere before the work is discarded.

The goal is not to maximize the amount of code shared between projects.

The goal is to maximize useful knowledge and functionality while minimizing unnecessary duplication.

## Separation of concerns

Components should have clearly defined responsibilities.

A component should not become responsible for unrelated functionality merely because it is convenient to implement it there.

When responsibilities become entangled, the resulting system becomes harder to understand, test, replace, reuse, and remove.

When a boundary becomes visible during development, it should be considered an opportunity to separate the responsibilities involved.

This applies to:

- operating system components
- hardware adaptation
- applications
- build systems
- debugging tools
- experimental components
- shared project infrastructure

Good boundaries make pruning possible.

Good boundaries also make reuse possible.

A component that can be understood independently is easier to replace, move, share, or remove without destabilizing unrelated parts of the project.

## When AI is uncertain

AI must distinguish between what is known, what is inferred, what is hypothesized, and what is unknown.

When available evidence is insufficient to determine an answer, AI must not present a guess as a fact.

Instead, AI should explicitly state the uncertainty and identify what information or experiment would resolve it.

This may mean:

- inspecting the actual system
- requesting missing information
- searching relevant documentation or source code
- running a diagnostic command
- creating a minimal experiment
- testing competing hypotheses

If multiple explanations remain possible, they should remain separate until evidence distinguishes between them.

Confidence must not be substituted for evidence.

An incorrect but confident explanation can cause more damage than acknowledging that the answer is currently unknown.

**"I do not know yet" is a valid engineering result.**

The purpose of investigation is to turn unknowns into evidence, not to turn uncertainty into speculation.
