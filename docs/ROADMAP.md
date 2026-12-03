# Goal, venues and timeline

## Goal

A forecast of the limit-up streak of Borsa Istanbul IPOs that uses only what is public before trading starts, on a
data set whose every value can be traced to a public document, evaluated under a validation design that cannot leak
the future. The project started as the term project of AIE683 Machine Learning (Hacettepe University, fall 2026).

## Venues

| stage | venue | format | status |
|---|---|---|---|
| conference paper | **IEEE IISEC 2027** (International Informatics and Software Engineering Conference), Ankara, 28–30 January 2027 — https://iisec.tbdakademi.org.tr/2027/ | IEEE conference template, at most 6 pages, double-blind, PDF via EasyChair | in preparation |
| journal paper (extended) | **Borsa Istanbul Review** | journal article | planned after the conference paper (named in the course proposal); a more comprehensive study on all columns of the complete data set (below) |

**Scope of the two papers.** From the start, the documents were read in full (OCR and every reader), so the complete
data set v4 (`data/dataset/v4_build22/`) holds every column extracted. The conference paper uses a selection of it,
data set v5: offer terms with firm age and market value (t0), demand and allocation (t1) and the recent market
(`data/manual/v5_feature_selection.csv`). The extended journal version is planned to use all columns of the complete
data set, among them the company's earnings, revenue and valuation ratios.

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

## To do for the IISEC paper (final paper by Sunday 6 December 2026, 23:59; submission deadline 7 December)

Decided by the author on 3 December for the IISEC version, not done in the progress report:

1. **Refit at every listing week** instead of every half year (about 84 refits instead of 8; the IPOs listed in one
   week share one fit, trained on the IPOs settled before the week's earliest decision time). The reference rules
   already update at every decision time; half-yearly refits leave the learned models up to six months behind.
2. **Hyper-parameter tuning by nested, time-ordered validation**: the eight outer windows stay as they are; inside
   each window's training IPOs, two or three expanding time splits (only IPOs settled before each inner cut-off)
   choose among a small grid (one or two parameters, two or three values each) by mean inner RPS; the chosen setting
   is refitted on the window's training IPOs and scored once on its test IPOs. The same budget for every model. No
   random k-fold cross-validation (it would let later IPOs choose the settings for earlier ones). The small
   perceptron's width (16 units now) and penalty are to be tuned the same way (the author, 3 December).
   **Feature selection** is done inside the same inner loop (the author, 3 December): the subset of inputs is chosen
   on the inner splits of each window's training IPOs only, never on its test IPOs, so that it cannot leak; the
   outer test score then includes the selection step. The question is whether a smaller, tuned model beats the
   reference rules (the point-in-time rule and the one-variable demand logit).
3. **Demand before or after duplicate screening**: one definition for `d_demand_multiple`; 15 result announcements
   print both amounts (`docs/DEVIATIONS.md` E.9), about 2–2.5 hours.
4. The IISEC text: anonymised (no author, no repository link), at most 6 pages, the final results of items 1–3.
5. **Figure 1 in the text's typeface** (the author, 3 December): the labels of `paper/progress_report/fig_pipeline.py`
   are in DejaVu Serif while the text is in Times; set the figure's font to Times New Roman, regenerate the PDF and
   check that no label overlaps.

## Next steps

1. ~~Data set v5: final column selection~~ (3 December: O 8, D 3, R 8 per decision time).
2. ~~Baseline results under the plan's validation design (script and notebook)~~ (3 December, `results/baseline/`).
3. HATSN (an IPO the original universe step missed; see `docs/DEVIATIONS.md`), results updated.
4. The sensitivity analyses fixed before the first run (10- and 30-day market windows; results before/after
   30 March 2023), reported in this repository whatever their outcome and in the paper as space allows.
5. Conference paper (submission 7 December 2026).
6. Extended journal version for Borsa Istanbul Review, on all columns of the complete data set v4.
