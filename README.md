# Crash Atlas — Crash Report Categoriser

Local browser dashboard for automatically grouping mobile-app crashes by likely root cause, tracking permanent issue IDs across weekly imports, and ranking issues by current user impact.

## Install and run

Requirements: Python 3.10+ and a modern browser. No third-party packages, build step, Node.js or database installation are required.

1. Extract the project and open its folder in a terminal.
2. Run `python3 app.py` (Windows: `python app.py`).
3. Open http://127.0.0.1:8000.
4. Extract Inito's official `sample-data.zip`. Inside it, open `crash-report-categoriser/data/`. Upload `reports-week1.txt`, then week 2, week 3 and week 4 **one at a time in order**. Click Process file and wait for each import.
5. Check the issue list and import history. Use View to inspect timestamps, releases, example stack trace, and all reports (25 per page). Search by title, ID or release, or filter by lifecycle status.
6. Reset clears the database and all history. Stop the server with Ctrl+C. Running it again preserves previous data unless reset.

The official dataset is not redistributed in this repository. Download it from the [assignment directory](https://github.com/Inito-Team/hiring-assignments/tree/main/crash-report-categoriser), or use the archive already provided by Inito. Copy the extracted dataset into a local `data/` folder to use the commands below. Synthetic demo fixtures are provided in `demo/` for a quick offline trial.

## Tests and evaluation

Run these commands from the project folder (replace the data path if needed):

```sh
python3 -m unittest -v
python3 evaluate.py data/labelled-sample.txt
python3 evaluate.py data/labelled-sample.txt --weekly data/reports-week1.txt
python3 verify_dataset.py data
```

The evaluation computes pairwise precision (correctly grouped pairs / predicted same-issue pairs), recall (correctly grouped pairs / true same-issue pairs) and their F1 harmonic mean. The labels are ignored by the grouping engine; they are read only for evaluation against predicted issue IDs. The integration command uses a temporary SQLite database, exercises the HTTP endpoints, imports all four files, reconciles record counts, evaluates the labelled subset and checks pagination/reset.

Validated results are in [TEST_RESULTS.md](TEST_RESULTS.md). On the supplied 500-report labelled sample, pairwise F1 improved from 97.30% to 100%. This is a development-set result after tuning; it does not establish accuracy on unseen or unlabelled reports. All four weekly files were successfully imported through the HTTP server. 13 automated unit tests passed.

## Implementation

- `engine.py`: Validation, duplicate detection, normalized signatures, similarity matching, SQLite persistence, lifecycle and ranking.
- `app.py`: Dependency-free local HTTP API and frontend hosting.
- `index.html`: Dashboard, history, status filters and paginated details.
- `evaluate.py`: Labelled pairwise evaluation.
- `verify_dataset.py`: Official dataset HTTP integration check.
- `test_engine.py`: Automated regression tests.
- `DESIGN.md`: Design decisions and limitations.
- `DEMO.md`: Suggested recording flow.

## Environment and assumptions

Developed and tested on Linux x86_64 with Python 3.12.16. Designed for Python 3.10+ on macOS and Windows, but those operating systems were not tested. JavaScript syntax checked with Node.js; visual browser testing could not be completed because the Chromium executable was unavailable. Run the UI on your own browser before recording.

Each upload represents the next week, even if no reports are added. Uploading the same file again advances the lifecycle but reports are deduplicated globally. Valid reports need a nonempty header ID, mandatory metadata, an ISO timezone-aware timestamp, yes/no crash flag and Java-style stack frames. No user ID is required; unknown users are excluded from distinct-user counts. UTF-8, CRLF and no blank line between metadata and trace are supported. One local operator is assumed. No user authentication is provided; the server listens on loopback only. Uploads are capped at 100 MB. Input file names are retained for history; raw input files are not copied.

The grouping engine is probabilistic in the sense that heuristics can make incorrect matches; it does not use a trained ML model. A major refactor, different exception type, or indistinguishable error descriptions may split or merge issues incorrectly.

## AI use

ChatGPT generated the original and revised implementation, tests, documentation and synthetic fixtures; assisted with inspecting the official development sample, correcting validation and grouping failures, and executing automated tests and full dataset evaluations. Thresholds and general-purpose matching rules were revised using the supplied labelled development sample. No issue IDs, specific application class names or labelled lookup table are embedded in grouping rules. The submitting candidate should independently review and run the code, record their own demonstration, and update this disclosure to reflect any additional work.
