# PS-194 RTE Admission Lottery and Waitlist Engine

Python 3.10+ implementation of a seeded, command-file-driven RTE 25% school
admission lottery.

## Run

From the repository root:

```powershell
python -m rte_engine commands.txt
python -m unittest discover -s . -v
```

Start the browser interface with:

```powershell
python -m rte_engine.web
```

Then open `http://127.0.0.1:8765/`. It can run the bundled sample or accept
custom schools, applicants, and reporting CSV files. Step through each round,
choose confirmation outcomes, and inspect allotments, ranked waitlists, and
seat-matrix utilisation. The demo server binds to localhost only.

The sample command script reads `schools.csv`, `applicants.csv`, and
`reporting_events.csv` from the repository root. See [DESIGN.md](DESIGN.md) for
the business-rule registry, module ownership, and lottery/upgrade design.

## Module ownership

- **Kashish — Student Module:** applicant validation, eligibility, and distance.
- **Jon — School Module:** school metadata and reserved-seat matrix.
- **Leon — Lottery Module:** pools, seeded lottery, allotments, rounds, and reports.

The integrated command runner and sample inputs live at the repository root;
engine implementation is in `rte_engine/`.
