# Suggested recording (3–4 minutes)

1. Start the server: `python3 app.py`. Open http://127.0.0.1:8000; reset first if necessary.
2. Introduce yourself and explain the problem (many crash reports, fewer underlying issues).
3. Import the official week-one TXT file. Show the actual added, duplicate and invalid counts (5525, 54, 19) and 37 tracked issues. Explain current known-user ranking.
4. Open a top issue. Point out its stable ID, first/last seen times, releases, known users, sample trace and paginated associated reports.
5. Import week two. Show its actual counts and the NEW / ONGOING / QUIET filters; open the same issue to demonstrate preserved ID.
6. Optionally import weeks three and four; compare status counts. Week three contains one BACK issue in this implementation.
7. Explain the deepest exception, normalized stack frames/message, context checks and persistent SQLite identifiers. Show the 500-report labelled-sample evaluation and explain that it is a development-set result, not a private-dataset accuracy guarantee.
8. End with the test command, README and DESIGN documentation.

Record your own real screen; no recording is included. Save the video (or an accessible recording link in the repository) following the hiring instructions. Review the generated implementation before explaining it.
