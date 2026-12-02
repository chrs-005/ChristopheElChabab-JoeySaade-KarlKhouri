# Sprint II submission checklist

Authority: `Final_Project_2026-2027-Sprint II.pdf` and the professor's later Git/report/submission clarification. Deadline supplied by Christophe: Friday, 4 December 2026; verify the exact Moodle cutoff time. This checklist supersedes the former Sprint I ZIP/individual-upload instructions for this sprint.

## Implementation and verified execution

- [x] Existing repository and original nine services retained; `sprint1-final` identifies commit `7779ab2c8f2d5c4d464d95c0293f179d0a0f16fb`; `sprint2` descends from it. No copied Sprint II runtime.
- [x] Original Sprint I final report PDF is byte-identical to the tagged version.
- [x] All nine services have service-specific PyBuilder/Makefile, dependencies, tests and Dockerfiles.
- [x] All nine services have before/after CPU, line, memory and coverage outputs. Explain three justified optimization opportunities and the implemented improvement for each service in the final report.
- [x] Latest complete team suite: 862 passed. All nine APIs plus the mock provider were healthy in the combined deployment; real peer, failure/recovery and persistence checks passed.
- [x] Nine distinct enhancement selections are assigned to the three owners. Existing Sprint I functionality is not claimed as a new enhancement.
- [x] Christophe's current suites: 32/31/21 passed, module coverage 97%/97%/100%; 40 terminal and 34 Postman frames reviewed locally.
- [x] All six required HTTP statuses have evidence for Christophe's three services; controlled failures use the actual applications and disposable databases, not public debug endpoints.
- [x] Joey and Karl supplied their Word contribution sections with 76 and 92 embedded images respectively. These are contribution sections, not the final combined report.

## Required final report and submission files

- [ ] Assemble `Christophe ElChabab-Joey Saade-Karl Khouri-Sprint2.docx` with all three owners' material.
- [ ] Include the title page with all names, course/term and project title; one automatically generated contents structure covering requirements 1–6.
- [ ] Provide each student's Sprint II overview; per-service build, Pytest, Docker, CPU/line/memory/coverage and HTTP sections; and all nine enhancement demonstrations grouped under the three professional-enhancement chapters.
- [ ] Embed execution images beside their explanations, including generated-file content where applicable. Every caption identifies full student name, service, requirement and operation. Check readability at the actual report size.
- [ ] Match each measurement table to its displayed run. Christophe's captured run is `profiling/recorded-20261202/`; distinguish its timing medians from cProfile time and current coverage from archived-code coverage. State workload, tools, environment, assumptions and memory-sampling limits.
- [ ] Explain expected 400/401/403/404/500/503 circumstances, safe error messages, controlled database/schema faults and temporary demonstration ports. Caption the recorded feed import accurately as a repeat (0 imported, 2 skipped), with normalization/source/failure evidence alongside it.
- [ ] Add limitations/lessons and references to tools, libraries and other resources used.
- [ ] Embed real GitHub-history images for both Sprint I and Sprint II in the report.
- [ ] Produce the separate Word version of the Sprint I report without changing its submitted content; the preserved source is currently a PDF.
- [x] Prepare a TXT containing all three full names, repository URL and a direct link to the `sprint2` branch.
- [ ] Confirm TA access. The connected GitHub integration returned 403 for collaborator-permission inspection, so access has not been verified by that tool.
- [ ] Verify all final files and push before the deadline; one team member uploads once to Moodle. Submit the requested files individually; do not upload a ZIP.

Raw Christophe screenshots remain local for report assembly; the submitted Word report must contain the actual images, not merely links to the local directory. Original Sprint I report content must remain unchanged. The professor's later clarification permits source-file changes on `sprint2` while preserving the original tagged version.
