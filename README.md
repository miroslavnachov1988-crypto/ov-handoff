# OV Handoff — evidence-first task continuity

A small, offline reference implementation inspired by Operational Imagination
(Оперативно въображение): make a handoff verifiable when a person or AI assistant
stops, loses context or resumes work on another device.

The handoff binds a task, version, review scope, artifact size and SHA-256,
expected reviewers, recorded reviews, and next step. It checks actual bytes,
not a visual preview; separates synthetic review records from observed ones;
and does not count repeated records as additional reviewers.

**This is an early independent utility, not the live system or a production
authorization service.** Identity, independent work, completeness and
permission to execute are not proven by a manifest. This tool never executes
tasks or connects to an AI service. A completed set of review records is
not proof that those reviews were performed independently.

## Quick start (Python 3.10+, standard library only)

```sh
python3 -m unittest -v
python3 ov_handoff.py freeze examples/note.txt --task demo --version v1 --scope "read-only review" --reviewer reviewer-a --reviewer reviewer-b --next-step "review exact bytes" 
python3 ov_handoff.py check examples/record.json examples/note.txt
```

The example is synthetic and should report SYNTHETIC_REVIEW_COMPLETE.
To create a new record, redirect the output of freeze into a new JSON file.
Add review records with unique IDs, reviewer, task/version/scope/mode, the
observed artifact bytes and hash for a confirmation, decision and reason.
For a blocked or objected review the artifact reference may be null.
Use the same exact task, version and scope as the manifest. See the example.

| Status | Meaning |
| --- | --- |
| BLOCKED | Original bytes cannot be read. |
| MISMATCH | Actual digest or length differs. |
| CONFLICT | Contradictory records, incorrect context or unexpected reviewer. |
| OBJECTED | At least one consistent objection remains. |
| PENDING | Not every required reviewer has a matching confirmation. |
| SYNTHETIC_REVIEW_COMPLETE | All listed synthetic confirmations match. |
| REVIEW_RECORDS_COMPLETE | All listed observed confirmation records match; identity unverified. |
| INVALID | Invalid input or malformed manifest. |

Exit codes: 0 = recorded reviews complete (or manifest produced), 1 = incomplete
check, 2 = invalid input. All results of check have execution_allowed=false.
No automated action should depend only on this output.

## Trust boundaries and limitations

- The caller must obtain the manifest, roster and artifact from a trusted source;
  an attacker who can replace them together can fabricate a successful check.
- Reviewer labels are not credentials; this tool does not sign or authenticate
  review records and cannot know whether an observed record is truthful.
- No automatic last-write-wins; contradictory reviews must be resolved outside
  the tool and a deliberate new manifest version may be created.
- Use immutable or separately secured local copies for review. The byte digest
  describes bytes read during the check, not a future file state.
- Inputs are expected to be reasonably sized and local. No sandbox for
  untrusted file paths, no network retrieval, no safe execution of artifacts.
- No private conversation archive, credentials, device information, production
  configuration or live project source is included.

## Maintenance

This initial release demonstrates a narrow mechanism from Operational
Imagination. The next steps are feedback from actual users, schema compatibility,
signed record envelopes and reproducible independent review across environments.
Use issues to propose concrete reproducible examples and report defects.
No usage, adoption, or production reliability claims are made.

**Български:** Независим инструмент за проверка на предаването на задачи между
хора и ИИ. Сверява действителни байтове, версия, обхват и записаните проверки;
не дава права за изпълнение. Примерите са синтетични.

## Current development direction — 2026-12-26

The project explores continuity when work moves between humans, AI assistants
and different environments. OV Handoff is deliberately provider-neutral:
it validates the *record of a handoff*, not the assistant's identity or
an external operation. Memory and execution permissions are separate concerns.

Practical use cases for the current tool:

- A reviewer receives a local artifact and checks its exact bytes against a
  frozen task/version/scope before recording a decision.
- A successor resumes from the recorded next step instead of repeating an
  already reviewed artifact.
- A synthetic example exercises conflicting or missing evidence without
  providing credentials, network access, or real-world execution rights.

For reproducible bug reports, provide a minimal **synthetic** input, the command,
expected and actual status, Python version, and whether the artifact was missing
or mismatched. Do not include real conversations, access tokens, private URLs,
or identifying information. Contributions should include a focused regression
test. A proposed enhancement is a verifiable handoff checkpoint with explicit
owner, remaining scope and separately recorded delivery/acknowledgement; that
is a roadmap item, not implemented functionality or a claim of deployed security.

The repository is MIT-licensed. There is no paid service dependency and no
requirement to connect a particular AI provider in order to run the checker.
