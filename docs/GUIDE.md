# PatchPilot user guide

[Back to the project](../README.md) · [Demo script](DEMO.md) · [Run the dashboard](#try-the-demo) · [Bring a function](#try-your-own-function) · [Developer approval](#a-passing-patch-still-needs-my-approval)

After downloading the project, open any linked HTML report from the local copy in a browser. Reports are read-only. The live dashboard starts with `python -B run.py` and supports new repairs and reviews.

## Phase 5 · Projects

Choose **Projects** for several linked modules and existing tests. Start with the [project walkthrough](PROJECTS.md) and [recorded checkout run](reports/Project-Review.html). The remaining sections describe the single-function Workbench, saved benchmarks and shared approval rules. The Groq selector applies to Workbench and Benchmark. Projects runs locally.

## Phase 4 · Practical Python

Start with [the six saved repairs](reports/Practical-Review.html). Select **Order summary → Attempt 1 → Show change** to find the wrong comparison. The old function skips rows from the requested region. The new one skips rows from other regions. Check both the totals and the per-product breakdown. Open **Ticket queue** to compare two different passing solutions. The report is read-only.

In a live session, choose **Try your function → Start from an example**. Select one of the six tasks and click **Load example**. After you confirm, this replaces the editor contents, goal and both test groups. Save your own work first. Try **Test my function** with offline search. For a new model draft, select **AI · full function**. Use **Review proposal** to inspect a passing version. Changes remain pending until a developer approves them separately.

![Offline search and Qwen both correct a tag counter](images/practical.png)

### What I measured

The [recorded results](reports/practical.json) pair offline search (up to three attempts) with local Qwen 2.5 3B generation (up to two). Both methods passed five examples on the first attempt and all six within two attempts. The tag counter needed two tries. The recorded Qwen attempts took about 276 seconds in total, including testing. An earlier full rewrite of the order function timed out after 180 seconds on CPU. I switched to a focused change for longer functions and reran that example. Its successful run took about 97 seconds. The total excludes the timeout and keeps the other five runs. These are development measurements on known examples. Phase 4 provider tests used mock responses for Groq.

[Independent calculations](../tests/test_practical_benchmark.py) check each method's recorded corrections against 64 tag combinations, 48 titles, 125 contact lists, 192 stock settings, 64 ticket arrangements and 324 order cases. These 817 inputs per method exercise boundaries and missing data. Some can overlap with the original examples. They do not prove correctness for arbitrary data. A separate check brings all 12 proposals to pending review in a temporary workspace.

### Command line for the new examples

Run from the project root. The first three commands use offline search. The last asks your locally installed model. Use fresh names for output files.

```sh
python -B run.py --practical --report practical-offline.html
python -B run.py --classic --json classic-offline.json
python -B run.py --all --limit 3 --report all-offline.html
python -B run.py --case orders --mode generate --model qwen2.5:3b --limit 2
```

Individual case IDs are `tags`, `slug`, `contacts`, `restock`, `queue` and `orders`. All three suite selectors work with the model flags below. A fresh model response can differ from a recording.

## Phase 3 · Compare local and cloud models

Start with [the recorded average example](reports/Model-Comparison.html). Click each card and open the holdout step. These are saved measurements. Open the live app to generate new proposals or review them.

**Which model runs?** The AI model selector starts on Ollama. Groq offers `openai/gpt-oss-20b` and `openai/gpt-oss-120b`. Both support [strict JSON schemas](https://console.groq.com/docs/structured-outputs). The local interpreter still checks the syntax, signature and behavior of every proposed replacement. No tool calls are enabled.

- **Compare models** generates two independent functions, local first and then Groq. They see the same initial source, goal and visible tests. Each has its own attempt budget. Neither receives the other model's proposal. Select a result card before starting its review.
- **Compare edits** compares offline search with the selected AI ranking candidate edits. The other methods work with a single provider. The model selector applies to future AI requests, including explanations and revisions. Changing it does not change the author of existing results.
- **Check key** contacts the official models endpoint with your key. There is no automatic connection at startup. Local Ollama availability is shown separately. If Ollama is unavailable you can still run Groq on its own.
- **Cloud privacy** requires your confirmation for each task. A suite counts as one task. At three attempts each, allow up to 18 Groq requests for **Practical Python**, 30 for **Original ten**, or 48 for **All examples**. Stop after the current case if needed. Use local mode for sensitive data. Provider confirmation gives no permission to write a file.

In the [recorded comparison](reports/Model-Comparison.html) both models divided the sum by the list length on their first attempt. Qwen took 19.84 seconds and Groq GPT-OSS 20B took 1.06 seconds, including testing. One function on one machine cannot establish general speed or accuracy.

![Local Qwen and hosted Groq solve the same synthetic average function](images/model-comparison.png)

### Groq setup and privacy

Groq is optional. No additional Python package is required. If using Groq, check your [account limits](https://console.groq.com/docs/rate-limits) first. Hosted requests use your account quota and may incur charges depending on your plan.

1. Create a key in the [Groq Console](https://console.groq.com/keys) if needed. On a fresh extraction, copy [.env.example](../.env.example) to `.env` beside `run.py`. Keep the template blank.
2. In the private `.env`, add your key immediately after `GROQ_API_KEY=` on one line. Keep this plaintext file private. The server reads it only when you request Groq. If the file is absent it can use the process environment variable instead. After editing the file, use **Check key** again.
3. Launch the dashboard and choose **Groq · GPT-OSS 20B** or **Groq · GPT-OSS 120B** under **AI model**. Click **Check key** to request the model list without sending any code. A successful list check does not guarantee remaining inference quota.
4. Choose **Median of a list → Compare models**. Confirm the cloud disclosure only for code you can share. Select each result card to inspect the attempts, diff, time and tests. Choose **Review proposal** on the passing result you prefer. Every revision still requires a fresh desktop confirmation.
5. For Groq alone, select **AI · full function → Run repair**. You can also rank edits, explain a verified change, respond to a review request, or run a benchmark. Switch back to **Local** at any time. **Offline search** never needs a model.

**Data sharing** depends on your chosen action. A cloud repair may send the function including comments, goal, visible examples and outcomes, candidate edits, earlier drafts and retry feedback. A revision may include your feedback and the previous proposal. An explanation sends the diff and a visible failure. Holdout groups, reviewer identity, decision history and workspace files outside the selected task stay local. Never put private examples or secrets in the text you choose to share. The key is used for authentication on the Python server. It is excluded from the browser, saved reports and release ZIP.

The dashboard asks once per cloud action, including a separate confirmation for an entire benchmark with the maximum request count. Canceling sends nothing. If a provider fails, a comparison preserves the other result and shows the error. There is no automatic switch to another provider. See the [command line](#command-line) and [troubleshooting steps](#if-groq-is-unavailable).

Never paste a real key into chat, the dashboard, a screenshot, source code, documentation or Git. If exposed, revoke the key and generate a replacement.

### Command line

Run these from the project root. The first command stays local. The next two deliberately send the selected task to Groq. Read [the sharing details](#groq-setup-and-privacy) before using the two cloud flags.

```sh
python run.py --case median --mode generate
python run.py --case median --mode generate --groq-model openai/gpt-oss-20b --allow-cloud --limit 1
python run.py --custom examples/inputs/mean-demo.json --mode models --groq-model openai/gpt-oss-120b --allow-cloud --limit 1 --report comparison.html
```

Use `--model` only for the local Ollama model. The original `--mode ollama` name selects AI ranking. With both cloud flags, Groq ranks those edits. `--mode compare` pairs ranking with offline search. `--mode models` pairs Qwen and Groq generation. The `provider` and `model` fields identify the actual provider and model in new results. CLI exports cannot approve changes.

### If Groq is unavailable

| Symptom | Next step |
| --- | --- |
| Missing or rejected key | Check the private `.env` beside `run.py`. Use one `GROQ_API_KEY=` line. Replace an invalid key using the [Groq Console](https://console.groq.com/keys). |
| Model unavailable or access denied | Check the account permissions. Choose another listed model or local Qwen. |
| Rate limit | Wait for the displayed interval if present. Reduce attempts or switch to local. The app stops the cloud suite on a provider error. |
| Timeout or invalid response | Review the error. Retry deliberately or use a local method. No provider can mark an untested change as verified. |

Store keys according to [Groq's key guidance](https://console.groq.com/docs/production-readiness/security-onboarding). The app uses the standard library over HTTPS to a fixed Groq host. It refuses redirects. Never put keys in the code, review comments or screenshots. Tests use dummy credentials and mocked responses. The earlier generation and ranking reports below preserve the original local measurements.

## Full-function generation

I added a third method for bugs that need new logic. Open [the recorded Qwen run](reports/Generation-Review.html) and select **Median of a list**. The original function returns one middle value for every input. A token swap cannot add the missing case for even lengths. Qwen wrote a complete function that chooses between one middle value and the average of the middle pair.

![Local Qwen generated a full replacement for the median function](images/generated-median.png)

For a live demonstration, select **Median of a list → Generate fix** or choose **AI · full function → Run repair**. Look at the full source and diff, inspect each attempt and its results, then open **Review proposal**. Generation never grants permission to change a file.

For custom code choose **Try your function**, enter your intended behavior in plain English (up to 600 characters), add visible and holdout tests, and select **AI · full function**. [A mean calculation](../examples/inputs/mean-demo.json) shows the JSON format. This example starts with a sum and needs a division that the old edit list cannot supply.

The selected model receives the original function, the requested behavior and visible test outcomes. For source up to 2,000 characters it supplies one replacement function and a short explanation. For longer source it receives the visible failures and proposes one exact before/after edit and a reason. PatchPilot requires a unique match and reconstructs the entire replacement. An ambiguous, missing or unchanged edit fails validation. The explanation is an unverified model suggestion. PatchPilot checks the signature and permitted syntax and evaluates the replacement in a separate restricted interpreter process. Raw model text never goes to the native Python runner. Invalid proposals use an attempt without running. Failed visible checks can inform a retry. For shorter functions, when the second draft is blocked, the third attempt starts with the signature, docstring, goal and visible examples. Leaving out the failed function body can help Qwen stop repeating it. Holdout failure ends the search immediately. A passing baseline skips generation. No silent fallback is used.

This mode handles one valid function in the [supported Python subset](#supported-python). It can add branches, loops, calculations, local variables and data transformations. It does not repair syntax errors in input files, execute unrestricted code or change a repository. Local inference can take minutes on CPU. A model can also repeat a wrong solution.

## Try the demo

**No installation needed to explore the recorded results.** Open [PatchPilot-Review.html](reports/PatchPilot-Review.html) in a browser. Choose **Page count**, switch between the two methods, then open **Benchmark** to see all ten results. The HTML is self-contained and works offline. For the talk track, see [DEMO.md](DEMO.md).

**Run it live** with Python 3.10 or newer. Extract the project ZIP first. The Python standard library is sufficient for offline mode.

```sh
python run.py
```

On Windows, double-click `start-local.cmd` or run `cmd.exe /d /c start-local.cmd` from the extracted directory. It keeps temporary worker files beside the project under `.local-temp`. On systems that use `python3`, substitute that command for `python`. The dashboard binds to 127.0.0.1 on a free port. Open the printed address if a tab does not appear. Press Ctrl+C in the launch terminal to stop the server.

### Optional local model

I used Ollama with `qwen2.5:3b`. Start Ollama and check `ollama list`. If you need that model, `ollama pull qwen2.5:3b` is a separate download. No download is triggered by PatchPilot. Choose a different installed local model with `python run.py --model MODEL_NAME`. Use a model that supports structured JSON responses. Use locally installed models only if you want your data to stay on the machine.

- **Offline search** prioritizes equality and inequality reversals, then tries other candidate edits in source order.
- **AI · rank edits** asks the selected model for an edit number. If a visible test fails, it can choose again from remaining edits.
- **Compare edits** runs offline search and AI ranking independently against the same source with the same attempt budget. Click either result card to inspect its own history.
- **Explain with local AI** or **Explain with Groq** sends the verified patch and one original visible failure to the configured model. Its explanation is commentary and cannot change a test outcome. The server retains references to the last 32 verified runs in memory. Rerun an example if its reference expires.
- **Benchmark** offers **Practical Python** (6), **Original ten** (10) and **All examples** (16). Choose a group, method and limit, then **Run suite**. Select **AI · full function** for generation. You can stop between examples. The benchmark uses its own last suite until you run another. Use **Inspect** to reopen a result.

## A passing patch still needs my approval

I chose to keep the final decision with the developer. A passing test suite can miss a business requirement. The model gets to suggest a change, and the human gets to decide whether that exact change belongs in the working copy.

![Developer review with the file, risks, change and verification results](images/developer-review.png)

1. Use the live **Workbench** and select **Review proposal** on a passing candidate. This saves a local review with fresh visible and holdout checks. No Python file changes at this point.
2. Check the failure, its impact, the exact diff, method, target, risk estimate and test table. A regression means that a previously passing visible test now fails. Workbench shows a single target. A project review lists all affected files. Check callers, integrations and business policies yourself.
3. Enter your name. **Reject** closes the proposal. **Request changes** records feedback and pauses approval. **Edit & retest** accepts a new version of the same function. After requesting changes choose **Generate a revised function** for a new draft, or **Rank an alternative edit** to choose from the existing list. Both use your feedback, so keep private test inputs out of the note. A new draft reruns the same tests and always needs a fresh decision.
4. Every revision must pass the original tests and receive its own approval. A failed revision is blocked. A simple keyword heuristic flags potentially sensitive code. High and critical risk revisions are escalated and cannot be applied in this version. Low and medium risk still require approval.
5. For an eligible revision, check the acknowledgment and choose **Approve & apply**. A separate Python Tk desktop window shows the local operation, exact file path, changed content and SHA-256 fingerprints. Confirm there only after checking them. The window closes after three minutes. Cancellation, missing Tk support and stale versions grant no permission.
6. Open **Reviews** to revisit decisions, versions, feedback and recovery options. **Review rollback** has a separate desktop confirmation. It restores the original bytes or removes a file created by this review. It refuses to overwrite newer work. A failed immediate post-write check attempts to restore only the bytes PatchPilot just wrote.

### Local scope

- The Workbench target is a plain, small Python file directly under `workspace/` in this project. Bundled demonstrations create a working copy such as `workspace/pagination.py`. For custom functions the filename is the function name plus `.py`. To patch an existing working copy, place it there before starting review, then load its matching source and supply tests. Other imported files and the bundled examples stay unchanged. A different target version blocks the operation. Close other editors during the final write.
- Review storage is local SQLite in `.patchpilot/reviews.sqlite3`. It contains source, test inputs, recovery copies, timestamps, self-entered reviewer names and feedback. It persists after restart. Keep this folder private. Treat it as sensitive plaintext and preserve it for rollback. Names are audit labels, not authenticated identities. This single-user application does not protect against someone who controls the machine or modifies the program or database.
- The approval boundary is a local write only. There is no approval switch in the CLI or model protocol. Git commits, merges and deployments require separate future authorization. The [engineering policy](../AGENTS.md) and unit tests carry these rules into future changes.
- Saved HTML, JSON, the CLI and benchmark results display proposed code for inspection. They cannot authorize an application. Manual copying outside PatchPilot is outside this control. The live review lists approved downloads only after local application.

## What the original ten-function generation run showed

The [raw full-function run](reports/generation.json) recorded 9/10 verified fixes, 7 on the first attempt. Qwen used 15 drafts and 301.59 seconds in total, including tests and any model loading. It added the missing median branch and the upper age limit, two tasks the original search missed. The page count example needed a fresh implementation on attempt three. The discount cap still failed after three attempts. Offline search handles that example. Use the method selector to rerun it explicitly.

I refined the retry prompt after seeing failures on this same set of exercises. The earlier runs solved 8/10 and missed both page count and discount. The generation run and original comparison use different strategies and were recorded at different times. These demonstrations cannot predict accuracy on unfamiliar code. The nine successful recorded functions also pass 2,271 input checks against independent rules in `tests/test_recorded.py`. Some overlap with the bundled inputs. Future model replies may differ.

## What I measured with the original two methods

![PatchPilot comparing two repairs of the same Python function](images/workbench.png)

I chose a three-attempt limit for the recorded comparison. The machine ran Windows 10 Pro with a Ryzen 5 PRO 3500U and 24 GiB of RAM. Ollama served Qwen 2.5 3B locally on CPU. [Raw results](reports/benchmark.json) include every attempt.

| Method | Verified on first try | Verified within three tries | Total edit attempts | Total measured search time |
| --- | ---: | ---: | ---: | ---: |
| Offline search | 5/10 | 8/10 | 14 | 2.97 s |
| Qwen 2.5 3B | 6/10 | 8/10 | 12 | 154.86 s |

The model saved two attempts. The cheaper search was much faster on these short functions. Both methods found identical patches on all eight successes. Each method withheld the age eligibility patch and left the median task unresolved. The sample covers ten deliberately small examples, with one run per method. The times include workers and model startup when applicable, so they are unsuitable for estimating general model latency or accuracy.

![Recorded comparison and example results](images/benchmark.png)

## Try your own function

In **Workbench**, select **Try your function**. Paste one function or open a small UTF-8 `.py` file. The form starts with a working example. Each test is a pair containing a list of arguments and an expected value.

```python
def can_vote(age):
    return age > 18
```

| Test group | JSON |
| --- | --- |
| Visible | `[[[17], false], [[18], true], [[21], true]]` |
| Holdout | `[[[12], false], [[30], true]]` |

With the default local provider the form starts in offline mode. Select **AI · full function** in the form to ask the selected model for a complete replacement. Use **Compare edits** for the two original methods. This is one custom slot, so save your current report before loading another function. Reloading the page clears the tab's history.

### Supported Python

- Supply **one syntactically valid function** with 1–8 positional parameters, no defaults, and at least one return. Keep its name, parameters and optional type hints identical in revisions. Use built-in hints like `list[dict]`, `dict[str, int]` or `int | None`. PatchPilot preserves annotations without enforcing them as runtime checks.
- Use numbers, booleans, strings, lists, dictionaries with string keys and `None`. In JSON write `true`, `false` and `null`. Test inputs must be distinct across both groups. Outputs must match in value and type at every level. For example, `{"count": true}` fails against `{"count": 1}`.
- Use assignments, arithmetic, comparisons, membership, conditionals, indexing, slices, basic f-strings, single-clause list or dictionary comprehensions, `for`, `while`, `break` and `continue`. Use `range`, `zip`, `enumerate` and dictionary views in loops. Loop variables can unpack key/value pairs.
- Available calls include `len`, `min`, `max`, `abs`, `sum`, `round`, `all`, `any`, `sorted`, basic value conversions, text operations such as `strip`, `lower`, `split`, `join` and `replace`, and dictionary `get` and `copy`. Append to a new list or update a local dictionary. Input objects stay read-only, including through aliases.
- Use positional arguments for calls. Workbench excludes imports, classes, decorators, recursion, arbitrary attributes, keyword arguments, files and external calls. Projects supports selected local imports and unittest classes. See the [syntax and method list](../pilot/lab.py) and [interpreter](../pilot/runtime.py) for exact behavior. When a check hits a limit, simplify the example or use smaller inputs.

| Limit | Maximum |
| --- | --- |
| Source | 8,000 characters including final newline, 800 syntax nodes |
| Visible and holdout tests | 1–24 per group |
| Local file and request | 32 KiB for a .py upload, 128 KiB for one API request or custom JSON file |
| Data | 256 entries per list or dictionary, 4,096 characters per string, numeric magnitude 10¹² |
| Expanded value | 8 nesting levels, 2,048 values including keys, 32,768 total text characters |
| Execution | 4 nested loops, 2,048 loop iterations and 50,000 interpreter steps per input, 8 seconds per worker group |

For a quick custom text example, try this function and paste the two groups below. Offline search can replace `upper` with `lower` here.

```python
def normalize_label(label: str) -> str:
    return label.strip().upper()
```

| Test group | JSON |
| --- | --- |
| Visible | `[[[" Urgent "], "urgent"], [[""], ""]]` |
| Holdout | `[[["  ÉTÉ "], "été"], [["dev 2"], "dev 2"]]` |

### Files and privacy

**Download patch** and **Save .py** are available in applied single-function reviews. The patch compares the proposed function with the original input. For new files use **Save .py**. File names are relative to the workspace.

**Save report** includes all currently loaded workbench results or the results in the benchmark view. **Export JSON** covers one example. Reports can contain code, comments, test cases, model notes and rejected attempts. Check the contents before sharing. The local session token is excluded. Use the included example-only report for a public demonstration.

## Run your own checks from the project root

```sh
python -m unittest discover -s tests -v
python run.py --case inventory
python run.py --custom examples/inputs/demo-input.json
python run.py --custom examples/inputs/mean-demo.json --mode generate
python run.py --case median --mode generate --model qwen2.5:3b
python run.py --all --mode generate --json local-generation.json --report local-generation.html
python run.py --all --mode offline --limit 3 --report offline.html
python run.py --all --mode compare --model qwen2.5:3b --limit 3 --json runs.json --report review.html
```

Choose unused filenames for CLI reports and JSON exports. Existing files are never overwritten. Use `--limit 1` for a first-choice experiment. The supported range is 1–6. When Ollama fails in a comparison, the report keeps the offline run and the model error. The CLI writes requested files and exits with a failure code for incomplete comparisons. The optional browser checks use `python tests/browser_smoke.py PATH_TO_CHROME` and temporary browser profiles.

## How it works

1. **Describe the task.** `pilot/cases.py` separates visible examples from holdout inputs. A custom exercise supplies its own two groups.
2. **Generate edits.** `pilot/edits.py` locates tokens in function bodies. It proposes changes to operators, min/max calls and selected string methods, then pairs on different lines if space remains. At most 12 candidates enter the search.
3. **Choose and test.** `pilot/engine.py` gives each method the same starting problem. Ranking accepts only a valid candidate ID. Generation accepts a function or a focused replacement and explanatory text. Both use visible failures as feedback. Neither receives the holdout test group.
4. **Decide.** A candidate must pass visible tests and then every holdout. A holdout failure stops the run. A clean baseline needs no patch. Exhausting the budget or candidates leaves the case unresolved. Passing tests only establishes behavior on those inputs.
5. **Review.** `run.py` serves the loopback API and renders standalone HTML from `web/dashboard.html`, `web/theme.css` and `web/desk.js`. The live review UI in `web/review.js` submits a decision to `pilot/reviews.py`. The separate `pilot/confirm.py` process collects the final vote. Only the approved service path uses the local file operations in `pilot/approval.py`.

### Execution boundaries

All bundled functions, custom inputs, offline edits, generated proposals and developer revisions pass through the same validator and restricted interpreter. Each test group runs in a separate Python process with a temporary directory, an eight-second timeout and resource limits in the interpreter. The worker does not import the submitted function as a module. These controls do not provide an operating-system sandbox. Keep the service on localhost. Review any proposed file before using it in another project.
