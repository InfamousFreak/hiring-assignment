# Crash Report Categoriser

`crashcat` reads weekly crash report files, groups the reports into issues,
follows each issue from week to week, and lists the issues hurting the most
people first. The design is explained in [DESIGN.md](DESIGN.md).

## Install

You need **Python 3.11 or newer** and Git. There are no other dependencies and
there is nothing to build.

1. Install Python from <https://www.python.org/downloads/>. On Windows, tick
   "Add python.exe to PATH" in the installer.
2. Get the code:

   ```
   git clone https://github.com/InfamousFreak/hiring-assignment.git
   cd hiring-assignment
   ```

3. Check the version with `python --version`. On macOS and Linux the command
   may be `python3`; use it wherever this file says `python`.

Developed on Windows 11. Tests pass there on Python 3.13.7 and 3.14.5. It has
not been tried on macOS or Linux.

## Run

The sample data is not part of this repository. Unzip it into a folder named
`data` inside the project, or use the path to wherever you put it.

Run these from the project folder, adding the weeks oldest first:

```
python -m crashcat reset
python -m crashcat add data/reports-week1.txt
python -m crashcat add data/reports-week2.txt
python -m crashcat add data/reports-week3.txt
python -m crashcat add data/reports-week4.txt
```

## Directories: the repo pushed here is just one folder of the 3 in my root, this repo pushed here was solely crash-report-categoriser, in the same dircetory I also had friend folder 
  
  sample-data (zip file extracted) 
    - crash-report-categoriser
      - data
        - labelled-sample.txt
        - reports week 1
        - reports week 2
        - reports week 3
        - reports week 4
        - pdf file of the assignment


After each file it prints how many reports were added, how many were duplicates
and how many were invalid, then every issue in order of importance. Several
files can also be given to one `add`; the output follows each file in turn.

| Command | What it does |
| --- | --- |
| `python -m crashcat add FILE...` | Read weekly files, oldest first |
| `python -m crashcat list` | Show the issues again |
| `python -m crashcat show ID` | One issue: totals, example stack trace, latest reports |
| `python -m crashcat reports ID` | Every report of an issue |
| `python -m crashcat reports ID --traces` | The same, with each stack trace |
| `python -m crashcat reset` | Forget every file read so far |

`ID` is the code shown in the list, such as `CR-313aacf8`.

State is kept between runs in `crashcat.db` in the current folder. To keep it
somewhere else, put `--db PATH` before the command:
`python -m crashcat --db other.db list`.

### Web page

The same program can be used in a browser, with the same saved state:

```
python -m crashcat serve
```

Open <http://127.0.0.1:8765>, choose **Add weekly files**, and pick one week or
several. Several are read in name order. The page shows the summary for each
file added there and the ranked issues. Click an issue for its stack trace and
all its reports. **Reset** clears the state. Press Ctrl+C in the terminal to
stop; `--port` picks another port.

The page is served to your own computer only.

## Test

```
python -m unittest discover -s tests -t .
```

To measure grouping against a file whose reports carry an `issue_id` line:

```
python -m crashcat.score data/labelled-sample.txt
```

On the 500 labelled sample reports: precision 1.000, recall 0.984, F1 0.992.
The grouping rules were chosen while looking at this sample, so expect lower
scores on data they have not seen.

## Assumptions

**Input**

- Reports follow the format in the assignment, with Java or Kotlin stack traces.
- A report is invalid if a required line is missing or empty, the time is not a
  readable date and time, `crashed` is not `yes` or `no`, or there is no
  `at ...(...)` line.
- A time without a time zone is UTC. All times are shown in UTC.
- Only valid reports count as "already read". A report whose ID appeared
  earlier in an invalid block is not a duplicate.

**Weeks**

- Each `add` of a file is the next week. Adding the same file twice counts all
  its reports as duplicates and leaves every issue `quiet`.

**Grouping and ranking**

- Code outside the usual Android, Java, Kotlin and common library packages is
  taken to be the app's own. The list is in `crashcat/trace.py`.
- Release numbers are ordered by their numeric parts: 4.10.0 is after 4.9.1.
- Importance is the number of users in the latest file, with a user who only
  had caught errors counting as a quarter. Reports without a user ID are
  counted as reports but not as people.
- Issues with no reports in the latest file are listed last.

## Use of AI tools

I used Claude Code to analyse the sample data, work on design, and write
the code, tests and documents. I directed the work, proposed the design, decided when each feature
was ready and tested them manually end to end,  and made the commits. I reviewed the main design decisions and can
explain them.
