# PS-194: RTE 25% Quota School Admission Lottery and Waitlist Engine

**Module Focus:** Leon's Lottery Module (`Lottery · Allotment · Waitlist`)
**Language:** Python 3.10+ (verified on Python 3.13)

## Module Ownership

| Team Member | Module | Responsibilities |
| :--- | :--- | :--- |
| **Kashish** | Student Module | Applicant loading, Aadhaar duplicate detection, age/income/category/previous-cancellation eligibility, Haversine/straight-line distance & distance band calculation |
| **Jon** | School Module | School & entry-class loading, ward metadata, 25% seat matrix calculation (`ceil`/`floor` SC/ST/General RTE quotas), seat inventory tracking |
| **Leon** | **Lottery Module** | Priority pool construction, deterministic seeded lottery per school/class, preference-ordered allotment, single-seat invariant & cascading waitlist upgrades, reporting event processing, Round 2 SC/ST conversion, Round 3 lapse, and reporting |
| **All** | Final Integration | Wiring Kashish's `StudentModule` + Jon's `SchoolModule` + Leon's `LotteryModule` into the command-file CLI |

---

## Business Rules Registry

| Rule ID | Title | Summary | Primary Owner |
| :--- | :--- | :--- | :--- |
| **BR-01** | Seat Matrix & Conversion | Reserved = `ceil(0.25 * intake)`; SC = `floor(0.075 * intake)`; ST = `floor(0.015 * intake)`; General RTE = `reserved - SC - ST`. Unfilled SC/ST seats after Round 2 convert to General RTE. | Jon (calc), Leon (R2 conversion & utilisation) |
| **BR-02** | Age Eligibility | On 1 June of academic year: LKG `[4, 5)` years, Class 1 `[6, 7)` years. Outside band -> `INELIGIBLE`. | Kashish |
| **BR-03** | Income & Category Ceiling | Weaker section requires family income `<= Rs 3,50,000`. Disadvantaged groups (`SC`, `ST`, `ORPHAN`, `CWSN`, `HIV_AFFECTED`) have no income ceiling. | Kashish |
| **BR-04** | Distance Bands | Straight-line distance: Band 1 `<= 1.000 km`, Band 2 `(1.000, 3.000] km`, Band 3 `(3.000, 6.000] km`. `> 6.000 km` cannot be chosen. | Kashish (distance), Leon (pool filtering) |
| **BR-05** | Pool Precedence | Per school: Band 1 -> Band 2 -> Band 3. Within each band: (1) CWSN & Orphans, (2) Sibling of currently enrolled RTE student at that school, (3) Girl child, (4) Rest. | Leon |
| **BR-06** | Seeded Lottery | Within each `(band, sub_group)` bucket at a school, sort canonically by `applicant_id` and run deterministic shuffle with `seed + school_id`; assign sequential school ranks `1..N`. | Leon |
| **BR-07** | Preference Processing | Allot in order of applicant's preference list (`1..5`). Allotting preference `k` removes applicant from pools `k+1..5` while keeping them on waitlists `1..k-1`. | Leon |
| **BR-08** | One-Seat Invariant | Applicant holds at most one allotted seat at any time. Upgrading from `k` to `h < k` immediately releases the lower seat into that school's waitlist cascade. | Leon |
| **BR-09** | Confirmation, NO_SHOW, Decline | 7-day reporting window. `NO_SHOW` vacates seat for next round; `DECLINE` exits all pools. | Leon |
| **BR-10** | Document Verification | `DOC_FAIL` (income/category) at reporting cancels allotment and returns seat to waitlist; prior-year cancelled repeat applicants are rejected. | Kashish (prior check), Leon (reporting `DOC_FAIL`) |
| **BR-11** | Rounds & Lapse | Up to 3 rounds at 7-day intervals; seats unfilled after Round 3 are `LAPSED` (never converted to general admission). | Leon |
| **BR-12** | Duplicate Applications | Duplicate Aadhaar hash keeps earliest application and rejects later ones (even with different preferences). | Kashish |

---

## Leon's Design & Viva Explanation Notes

### 1. How the Seeded Lottery Stays Reproducible
1. Applicants eligible for `(school_id, entry_class)` within `<= 6.000 km` are partitioned into 12 ordered precedence buckets: `(Band 1..3) x (CWSN_ORPHAN, SIBLING, GIRL, OTHER)`.
2. Before shuffling, each bucket is sorted canonically by `applicant_id` so input file ordering or dictionary iteration never alters results.
3. For each school, a dedicated PRNG instance `random.Random(f"{seed}{school_id}")` is created (Python's `Random(str)` uses SHA-512 seeding with `version=2`, making it deterministic across OSes and runs).
4. Each non-empty bucket is shuffled with `rng.shuffle(bucket)` in strict precedence order `(1,0) .. (3,3)`, then concatenated into the school's ranked pool (`rank = 1, 2, ...`).

### 2. How Upgrades Cascade Without Double Allotment
1. Every applicant has a single `current_allotment: Optional[Allotment]` field (`None` or `(school_id, preference_rank, seat_category)`).
2. A waitlist/allotment pass processes a FIFO queue of schools that currently have open seats (in Round 1, all schools start in the queue; in Rounds 2–3, schools with vacancies from `DECLINE`, `NO_SHOW`, `DOC_FAIL`, or SC/ST conversion enter the queue).
3. When scanning a school `S` in lottery rank order (`1..N`), an active waitlisted applicant `A` (whose preference index for `S` is `k`) can take an open matching seat if and only if:
   - `A` is still active on `S`'s waitlist, AND
   - `A.current_allotment is None` OR `k < A.current_allotment.preference_rank`.
4. Assigning `A` to `S` atomically:
   - If `A.current_allotment` is set (upgrade from `S_old`), immediately releases the seat at `S_old` and pushes `S_old` onto the vacancy queue.
   - Records `A.current_allotment = Allotment(S, k, bucket)` and removes `A` from waitlists of preferences `> k`.
5. Because every transition strictly increases preference rank (`k` decreases towards `1`, bounded by `5`), cycles are impossible, the fixpoint loop always terminates, and no applicant ever holds two seats simultaneously.
