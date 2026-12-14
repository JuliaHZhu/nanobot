## Description:

基于 Andrej Karpathy 观察的编码指南。用于编写、审查或重构代码时，避免过度复杂化、进行精准修改、表面化假设，并定义可验证的成功标准。

This skill is ready for commercial/non-commercial use.

## Publisher:

[wasinc](https://clawhub.ai/user/wasinc)

### License/Terms of Use:

MIT-0

## Use Case:

Developers and engineering agents use this skill to keep coding, review, and refactoring work simple, precise, assumption-aware, and tied to verifiable success criteria.

### Deployment Geography for Use:

Global

## Known Risks and Mitigations:

Risk: The broad activation language may influence many coding tasks, including tasks where faster or less conservative behavior is expected.

Mitigation: Review activation fit before deployment and disable or override the skill for workflows where conservative coding guidance is not desired.

Risk: The skill suggests updating references/learnings.md after work, which may create or modify project documentation unexpectedly.

Mitigation: Require review before accepting generated learning-file changes and scope those updates to repositories that intentionally use that file.

## Reference(s):

- [ClawHub skill page](https://clawhub.ai/wasinc/skills/karpathy-guidelines)
- [Andrej Karpathy observation](https://x.com/karpathy/status/2015883857489522876)

## Skill Output:

**Output Type(s):** [Guidance, Text, Markdown, Code, Shell commands, Configuration]

**Output Format:** [Text or Markdown guidance, often reflected in code changes, shell commands, tests, and configuration edits]

**Output Parameters:** [1D]

**Other Properties Related to Output:** [No bundled tools or code; behavior is instruction-driven and broadly activates for coding tasks.]

## Skill Version(s):

1.0.0 (source: server release evidence)

## Ethical Considerations:

Users should evaluate whether this skill is appropriate for their environment, review any generated or modified files before relying on them, and apply their organization's safety, security, and compliance requirements before deployment.
