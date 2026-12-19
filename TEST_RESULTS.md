# Validation results

Tested using the Inito-provided `sample-data.zip` on Linux x86_64, Python 3.12.16. The supplied dataset is the development dataset, not independent holdout data.

## Labelled sample (500 reports)

| Metric | Original implementation | Revised implementation |
|---|---:|---:|
| True issues | 37 | 37 |
| Predicted issues | 34 | 37 |
| Pairwise precision | 0.9474 | 1.0000 |
| Pairwise recall | 1.0000 | 1.0000 |
| Pairwise F1 | 0.9730 | 1.0000 |

The original version merged three distinct issue pairs. The revised engine splits them by caller context, HTTP operation and malformed date representation. The supplied labelled subset also achieved precision/recall/F1 of 1.0000 when week one was imported in full (and after subsequent weekly imports). No ground-truth labels are supplied for the remaining reports, so 100% accuracy on all records is not claimed.

## Full chronological HTTP import

| Week | Total input | Added | Duplicates | Invalid | Tracked issues | New | Ongoing | Quiet | Back |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5598 | 5525 | 54 | 19 | 37 | 37 | 0 | 0 | 0 |
| 2 | 6365 | 6275 | 71 | 19 | 40 | 3 | 36 | 1 | 0 |
| 3 | 6343 | 6272 | 52 | 19 | 41 | 1 | 37 | 2 | 1 |
| 4 | 6433 | 6338 | 76 | 19 | 41 | 0 | 36 | 5 | 0 |
| Total input | 24739 | 24410 | 253 | 76 | — | — | — | — | — |

Counts reconcile for each file. Issue counts and statuses are system outputs, not externally verified ground-truth issue labels.

## Regression and HTTP checks

- 13/13 automated unit tests passed: wrappers and changed line numbers; lifecycle; duplicate/invalid handling; malformed headers; CRLF and no separator; distinct caller, HTTP and date signatures; rename tolerance; ranking and anonymous users; persistence, paging, label isolation, reset.
- Full HTTP integration passed: homepage response, four imports with correct count reconciliation, import history, issue details pagination, labelled subset evaluation and reset.
- JavaScript syntax check passed. Browser executable could not launch, so visual and interaction testing in an actual browser remains to be done before recording.
