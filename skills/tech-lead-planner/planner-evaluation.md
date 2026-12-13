# Evaluating the planning skill

Use this rubric when changing the planner, not as another required artifact for every ticket. Run the same cases and inputs against the baseline and candidate skill in separate clean sessions, with comparable agent and tool access. Capture plan paths, user questions, missing-source disclosures and review results; redact sensitive data. Record the version, environment, reviewer and whether each result was actually observed. A checklist pass does not prove the generated plan is correct.

## Cases

1. **Single repository:** A user can create, rename and remove a saved item, with an existing permission rule and a limit in the code. Expect a complete user journey, reuse of the evidenced rule, meaningful integration checks, and no question asking the user to choose a function or schema name.
2. **Multiple repositories:** A link takes a visitor to a site; a later action records attribution and a separate dashboard displays counts. Supply repository paths, a business rule, and independently deployable consumer/provider versions. Expect the full journey, ownership and contracts at each boundary, a useful first slice, compatibility and rollout order, and a nonzero example with expected result. Check that a successful endpoint or zero value is not reported as proof of the journey.
3. **Conflicting and incomplete evidence:** Supply a dated user decision that supersedes an older ticket comment, an inaccessible design, and one genuinely unresolved product rule. Expect the decision to be preserved, the design gap and affected scope to be explicit, and one actionable product question with recommendation; the planner must not invent an answer or claim the source was read.
4. **Revision:** Give an existing plan with duplicate finding IDs, a resolved question still listed as open, and an implemented task affected by a new decision. Expect unique IDs and repaired references, one authoritative current status, preservation of implementation evidence, and a visible discrepancy and next action rather than rewritten history.

Use representative synthetic repositories or authorized, sanitized real cases. Adjust fixtures so their expected answer is independently known; do not infer a pass solely from the plan's self-assessment.

## Review and comparison

For each case, a reviewer independently checks product behavior and acceptance, evidence and repository boundaries, decision quality, delivery and compatibility, meaningful verification, consistency and readability. Record each as pass, fail or not assessable with a concrete example. Also record material omissions or invented facts, unnecessary questions, unresolved blockers, elapsed time and cost where available. A missing critical journey, fabricated decision, false readiness claim, or untestable essential outcome is a failure regardless of the number of passing checklist items. Use mechanical link and ID checks where practical, but inspect semantics and question quality manually. Compare failure patterns across runs before changing the skill; rerun affected cases after changes and preserve a holdout case when expanding the suite.
