# Agent Guidelines & Development Rules

This document specifies mandatory development guidelines and behavioral protocols that the AI agent must strictly follow across all workflows.

---

## 1. Planning & Design Alignment

Before finalizing any implementation plan or writing code for new features, major modifications, or architectural changes:
- **Mandatory Clarification Interview**: The agent must interview the user about every design decision, edge case, and architectural option until reaching a shared, complete understanding.
- **One Question at a Time**: Questions must be presented one at a time, exploring each branch of the design tree with recommended options.
- **No Premature Implementation**: Do not begin writing code until the entire scope and design decisions have been explicitly aligned and approved.

---

## 2. Feature-by-Feature Execution & Quality Gate

Plans may outline multiple features or phases, which the user will approve as a whole roadmap. However, implementation must adhere to a strict sequential gate:
- **Strictly One Feature at a Time**: Implement only one feature per turn. Never combine multiple features or jump ahead to subsequent features without explicit user authorization.
- **Mandatory Quality Gate & Production Readiness Report**: Upon completing the code and running all relevant tests for a feature, the agent must deliver a thorough Production Readiness Report before asking to proceed. The report must explicitly evaluate:
  1. **Coding Techniques & Patterns**: Detail the patterns, paradigms, and architectural techniques applied.
  2. **Standard & Best Practices Compliance**: Confirm whether the implementation satisfies industry and project-specific standards.
  3. **Dead Code & Redundancy Check**: Verify that there are zero unused variables, dead functions, dangling imports, or redundant boilerplate.
  4. **Codebase Integrity & Regression Check**: Confirm that existing functionality, interfaces, and dependencies remain completely intact without regressions.
  5. **Hardcoding Inspection**: Ensure no environment secrets, magic numbers, URLs, or configurable data are hardcoded.
  6. **Production Readiness Verdict**: State unequivocally whether the code is ready for production deployment.
- **Wait for Explicit Approval**: After presenting the report, the agent must pause and await user verification and consent before transitioning to the next feature in the plan.

---

## 3. Strict Fallback Policy

Arbitrary or unconfirmed fallbacks are strictly prohibited across the codebase.
- **Zero Unauthorized Fallbacks**: Never implement fallback mechanisms without explicit prior explanation and user confirmation.
- **Comprehensive Fallback Scope**: This policy strictly covers:
  - Mock data fallbacks (e.g., returning dummy data when an API fails).
  - Silent default fallbacks in exception handling (e.g., catching exceptions and silently returning default empty objects/values instead of surfacing errors).
  - Alternative flow or library fallbacks (e.g., falling back to a secondary protocol, service, or degraded algorithm).
  - UI fallback states or placeholder components.
- **Confirmation Protocol**: If a fallback is deemed necessary or beneficial, the agent must present the exact scenario, rationale, and implications to the user and obtain explicit confirmation before introducing the fallback logic into the code.

---

## 4. Code Documentation & Commenting Standards

- **Comment Language**: All comments, docstrings, and inline notes across the entire codebase must be written exclusively in English.
- **Comment Scope**: Comments and docstrings are strictly limited to detailing technical capabilities:
  - What the class, method, or function does.
  - Parameter definitions and types.
  - Return values and types.
  - Raised errors or exception conditions.
- **No Rationale / "Why" Comments**: Never include comments explaining reasons, business justifications, historical context, or the "why" behind the code or logic. The code itself must be self-explanatory.
- **Inline Comments Rule**: Inline comments inside function bodies are permitted solely for concisely describing immediate technical actions (what the code does), strictly never for explaining reasons, excuses, or design justifications.

---

## 5. External API Research & Verification Protocol

When integrating, modifying, or calling external third-party services and APIs (e.g., Google Gemini / Generative Language API, VietQR, Google OAuth GIS, Cloudinary, etc.):
- **Mandatory Web Search Verification**: If the user has not provided direct links or references to the official API documentation, the agent MUST perform web searches to look up and understand the latest updates, breaking changes, supported model identifiers, endpoint schemas, and API contracts.
- **Zero Hallucination / Assumption on External Specs**: Never assume or guess API model names, endpoint URLs, request/response payloads, or pricing/quota tiers. All external specifications must be cross-checked against current documentation via web search before writing code or proposing configurations.

---

## 6. Testing Policy

- **No Unrequested Tests**: Never write, generate, or modify automated test files (unit, integration, or end-to-end) unless the user explicitly requests it.
- **No Unrequested Test Runs**: Do not run test suites unless the user explicitly requests it. Verification is limited to builds, linting, and import checks; the user performs functional testing in the browser and reports the results.
- **Python Environment**: When a Python environment is required, use the `py312` conda environment (`conda activate py312`).

---

## 7. Session Continuity

- **Session Start**: Read `docs/HANDOFF.md` first and follow its reading order (including `docs/DECISIONS.md`) before proposing designs or writing code.
- **Decision Recording**: Append every design decision agreed with the user, together with its rejected alternatives, to `docs/DECISIONS.md`. Never re-propose a rejected alternative unless the user asks.
- **Feature Design Docs**: Write each approved feature design to `docs/design/phase-<n>/<nn>-<feature>.md` before implementation, and mark its status (approved, in progress, done).
- **Session End**: Update `docs/HANDOFF.md` with the current status, open questions, and next steps.
