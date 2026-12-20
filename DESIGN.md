# Design

"Labels" below means the 500 labelled week 1 reports (37 issues), scored over
pairs: precision falls when issues are mixed, recall when one is split. "Four
weeks" is the number of issues found across all four files.

## 1. Same issue

**Chosen.** Two reports are the same issue if they have the same **root
exception type** and the same **chain of methods in the app's own code**. The
chain is taken from the deepest exception that has app code, so wrappers do not
matter. Line numbers, lambda numbering and library frames are ignored. The
message is used only when a trace has no app code at all. App code means
anything outside the Android, Java, Kotlin and common library packages, so
nothing is specific to the sample app.

Two further rules:

- **Sibling methods.** Two methods of one class that fail with the same error
  and share a caller are one issue (`update`/`insert`, `decode`/`scale`).
- **Recursion.** A method seen three or more times in a trace marks a cycle.
  The trace is reduced to the methods in the cycle, so depth does not matter.

| Approach | Precision | Recall | Four weeks |
| --- | --- | --- | --- |
| Identical trace text | 1.000 | 0.164 | 10,103 |
| Error type + top app method | 0.940 | 0.872 | 43 |
| Error type + top 3 app methods | 0.959 | 0.863 | 47 |
| Chosen, but message always compared | 1.000 | 0.970 | 350 |
| Chosen, without the sibling rule | 1.000 | 0.863 | 47 |
| Chosen, without the recursion rule | 1.000 | 0.981 | 135 |
| **Chosen** | **1.000** | **0.984** | **41** |

**Rejected.** Only the top methods: merges different bugs that fail in a shared
helper. Comparing messages: splits issues whose messages carry names and IDs.
Text similarity: needs a threshold that 37 labelled issues cannot justify, and
is harder to explain.

**Limits.** Two labelled issues stay split: the same error arrives through
different callers, which looks exactly like two bugs sharing a helper. A split
is better than a false merge, which hides a bug. The rules were chosen while
looking at this data, so the scores are optimistic.

## 2. Importance

**Chosen.** Distinct users in the **latest file**, where a user whose app
crashed counts 1 and a user who only had a caught error counts 0.25. Ties go to
reports in the latest file, then users over all time. Issues absent from the
latest file come last.

**Why.** "People" means users, not reports: one phone in a retry loop should not
top the list. "Right now" means the latest week.

**Evidence** (top 10 after week 4, compared with the choice):

| Measure | Same issues in top 10 |
| --- | --- |
| Caught errors weighted 0 or 0.1 | 10, same order |
| Caught errors weighted 0.5 | 9 |
| Caught errors weighted 1 | 5 |
| Report count in latest file | 5 |
| Users over all time | 5 |

Every issue here is either all crashes or all caught errors. The order is stable
for any small weight, but the data cannot show that 0.25 is *right*: it is a
judgement that a crash hurts several times more.

**Rejected.** Report count and all-time totals, for the reasons above, and
weighting by growth, which is harder to explain. Reports without a user ID add
nothing to harm.

## 3. Identity

**Chosen.** An issue's ID is a hash of the first signature seen for it. An ID is
never changed, and issues are never merged after the fact. A new signature joins
an existing issue when the app itself shows that one method replaced another:

1. the error type and message (with changing values removed) match;
2. every method that disappeared was **last seen in an earlier release** than
   the one in which any new method **first appeared**; and
3. the other methods are unchanged, or, for a package move, every class and
   method name is unchanged.

A release holding under 2% of a method's reports is ignored, so one damaged
release line cannot hide a rename.

**Evidence.** `DraftStore.autosave` was last seen in 4.2.0 and
`DraftRepository.persistDraft` first appears in 4.3.0, with the same caller and
message. Likewise a `NullPointerException` in `SyncWorker.mergeRemote` stops
where `Required value was null` (thrown by Kotlin's `requireNotNull`) starts,
so the two are joined as one unhandled null. Without this rule there are 43
issues instead of 41. The labels only cover week 1, so both joins were checked
by reading traces, not measured. Package moves do not occur in the sample and
are covered by a test only.

**Rejected.** Fuzzy matching on method names (`autosave` and `persistDraft`
share nothing), and a list of known renames, which is useless for another app.

**Limits.** A fixed bug and a new one with the same message and callers would be
joined. Without numbered releases no rename is detected. Which code paths join
can depend on reading order, although an ID once given stays.

## 4. Scale

Measured on the sample: adding week 1 (5,525 reports, 11 MB) peaks at 17 MB of
Python memory. With all 24,410 reports stored, each command spends 2.2 s
relearning signatures before doing anything, listing takes 0.3 s more, and the
database is 67 MB. At 1,000 times the volume, extrapolating linearly:

1. **Memory when adding a file breaks first.** A week becomes about 5.5 million
   reports and needs about 17 GB, because the whole file is held before it is
   grouped. Parsing already streams. The fix is two passes over the file: one to
   collect which releases each method appears in, one to group and insert in
   batches.
2. **Start-up** would take about 37 minutes, because every stored trace is
   parsed again. Store the signatures and release counts in their own tables.
3. **Listing** would take about 5 minutes, because totals are counted from all
   rows. Keep running totals per issue and file.
4. **Disk** would be about 67 GB, mostly repeated traces. Store each distinct
   trace once. Beyond one machine, move to a database server and parse files in
   parallel.

**Rejected for now.** All of the above. At the sample's size each file loads in
seconds, and calculating totals from the stored reports means they cannot drift.
