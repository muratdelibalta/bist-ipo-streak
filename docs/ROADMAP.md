# Goal, venues and timeline

## Goal

A forecast of the limit-up streak of Borsa Istanbul IPOs that uses only what is public before trading starts, on a
data set whose every value can be traced to a public document, evaluated under a validation design that cannot leak
the future. The project started as the term project of AIE683 Machine Learning (Hacettepe University, fall 2026).

## Venues

| stage | venue | format | status |
|---|---|---|---|
| conference paper | **IEEE IISEC 2027** (International Informatics and Software Engineering Conference), Ankara, 28–30 January 2027 — https://iisec.tbdakademi.org.tr/2027/ | IEEE conference template, at most 6 pages, double-blind, PDF via EasyChair | in preparation |
| journal paper (extended) | **Borsa Istanbul Review** | journal article | planned after the conference paper (named in the course proposal) |

IISEC dates (as known on 30 November 2026; check the conference site before relying on them):

| date | event |
|---|---|
| 7 December 2026 | paper submission (extended from 29 November 2026) |
| 31 December 2026 | notification (as announced before the extension; may have moved) |
| 17 January 2027 | camera-ready (as announced before the extension; may have moved) |
| 28–30 January 2027 | conference |

The same paper is not submitted elsewhere before the IISEC decision. Because the review is double-blind, the
submitted PDF must not identify the author: the link to this repository is replaced by an anonymised copy (or left
out) in the submitted version and restored in the camera-ready version.

## Course milestones (AIE683)

| date | deliverable |
|---|---|
| 29 October 2026 | proposal (submitted) |
| 3 December 2026 | progress report: draft with introduction, related work and method, baseline results under a leakage-free validation set-up, link to this repository |
| 24 December 2026 | presentation (English) |
| finals week | final paper |

## Next steps

1. Data set v5: final column selection; the reduced R block (9 columns per decision time).
2. Baseline results under the plan's validation design (script and notebook).
3. Data set v5 with HATSN (an IPO the original universe step missed; see `docs/DEVIATIONS.md`), results updated.
4. Conference paper; then the extended journal version.
