# PatchPilot · two-minute demo

[Quick start](../README.md#quick-start) · [Project guide](PROJECTS.md) · [All examples](GUIDE.md)

For a two-minute presentation, use the Parcel Shop section below. The remaining sections are alternative demonstrations. Open saved HTML reports from an extracted copy in a local browser. For a live demo, run `python -B run.py` and leave the final proposal pending.

## Phase 5 · One receipt, two bugs

**0:00 · Start with the amount.** Open [the saved project run](reports/Project-Review.html) or select **Projects → Parcel Shop → Scan & run tests** in the live dashboard.

“A member orders $50 of goods. Delivery is free at $50 and members save $2. The expected receipt is $48. The actual receipt is $56.50. Which part is wrong?”

**0:25 · Trace the call.** Expand **test_combined_receipt**. Show the two modules called by `shop.checkout.receipt`. In a live session choose **Offline search → Find fixes**.

“The discount function adds $2. That puts us $4 above the intended price. The delivery condition also excludes baskets of exactly $50, adding $4.50. The two errors explain the entire $8.50 difference.”

**0:55 · Show the evidence.** Point to the two changed lines, then show the five visible results and three held-back checks. If time permits choose local Qwen ranking and run the search again.

“I built this project workflow with Codex assistance. Python tries bounded edits. Qwen can prioritize an edit. Neither can decide whether the result belongs in my project. A separate native unittest run on this public example confirmed that both changes together pass all eight tests.”

**1:25 · Show the approval boundary.** Choose **Review 2 changed files** in the live app. Compare the proposed lines with the full set of destinations. The demo would create six working files including copies of the original tests. Stop while the review is pending. A normal project only replaces affected source files in its local copy.

“I can reject this, request changes or confirm the exact file set in a separate desktop window. If another developer edits any scanned file before that decision, PatchPilot blocks the operation.”

For a new audience, use the recorded run to avoid overwriting a working copy or waiting for local inference. The [project guide](PROJECTS.md) explains the limits.

## Phase 4 · The wrong region

Open [the practical comparison](reports/Practical-Review.html) in a browser. This is a replay with no model calls or file changes. For a live run, start the dashboard and choose **Order summary** with **Offline search**.

**0:00 · Reproduce the bug.** Choose **Original** in the repair history. Compare the first expected and actual totals.

“I asked for shipped orders from the West region. The function gave me 80 cents from the East. Two valid West lines should add up to 275 cents after the discount.”

**0:30 · Explain the fix.** Click **Attempt 1 → Show change**. Read the condition on line 22. Show the visible checks and click **Holdout**.

“This branch skips rows. The old comparison skipped the very region I requested. The fix flips one comparison and preserves the rest of the function. I asked PatchPilot to check the full result, including each product and the counts of accepted, rejected and ignored lines.”

**1:00 · Compare the methods.** In the saved report choose **Ticket queue** and switch between the two result cards.

“Offline search and Qwen wrote different versions. I checked both on 64 more ticket arrangements, including missing statuses and a valid ticket with ID zero. Both passed. There could still be a case I missed.”

**1:30 · Keep control of the write.** In the live workbench, open **Review proposal** for the order summary. Check the target, risk, explanation, changed code and evidence. Leave the review pending.

“The AI can suggest a change. Only a developer can approve that exact version in a separate desktop prompt. If I ask for changes, the next draft has to pass the checks and come back to me.”

To show how to bring your own function, open **Try your function → Start from an example → Contact list → Load example**. Show the two test groups and run **Test my function**. Pick a different demo below if the audience wants to see model comparison or a completely new branch.

## Phase 3 · One bug, two models

Open [the recorded side-by-side comparison](reports/Model-Comparison.html). Select the two cards in turn. Compare the output, check the visible tests, and show the separate holdout result.

“I gave both models a function that returned a sum when it should have calculated the average. Qwen ran on my computer and GPT-OSS 20B ran through Groq. Both wrote the same fix on the first try. On this example Groq finished sooner. I can keep private code local and decide when a cloud request is appropriate.”

For a live walkthrough use **AI model → Groq · GPT-OSS 20B → Check key**. Select **Median of a list → Compare models**. Review the disclosure and confirm only if you want to share this public example. Inspect the two cards. Choose **Review proposal** on a passing result and show the developer decision. Stop before approval to avoid writing a file. Return the selector to local for the original demos.

## Phase 2 · the missing branch

Open [the recorded Qwen report](reports/Generation-Review.html) for a recorded run. In a live session select **Median of a list** and click **Generate fix**.

“An operator swap can't add the missing branch. For [1, 3], the old function returns 3, but the median is 2. Qwen wrote a new function, including a variable for the length and a rule for even lists. I can compare the code, see the test evidence and ask for a revision. The model cannot approve its own change.”

Select **View source**, **Holdout** and, in the live application, **Review proposal**. To try a revision, enter a reviewer name, request a change with feedback such as “Use a named variable for the midpoint,” then select **Generate a revised function**. If a draft fails validation or tests, show the reason. No file changes during this walkthrough.

## Original comparison · before I start

Open [the comparison report](reports/PatchPilot-Review.html) in a browser for the measured comparison. It works without Wi-Fi or a running server. For a live custom example, also open the dashboard with **start-local.cmd** in the project root. Keep screen zoom near 100%.

## 0:00 · The problem

“I wanted to see whether a small model on my laptop could choose good code fixes. I built PatchPilot with AI assistance so I could see the evidence behind a repair, including the attempts that failed.”

## 0:20 · Show a bug anyone can understand

Choose **Page count → Offline search → Original**. Find `page_count(10, 10)`.

“Ten items fit on one page of ten. This function says two. The first edit changes the wrong plus sign, and now all six visible tests fail.”

Click **Attempt 1**, **Attempt 2**, then **Holdout**.

“The second edit subtracts one before division, so a full page doesn't spill into a new page. Three extra examples check that fix. The tests passed. The developer still has to review the change before it can be applied.”

## 0:50 · Give the model a turn

Select the **qwen2.5:3b** card. Open **Benchmark**.

“Qwen chose the correct change first on this problem. Across ten problems it picked six successful first edits versus five for offline search. Both finished with eight verified repairs. The simple search took about three seconds in total. Qwen took about two and a half minutes on my CPU. Fewer guesses didn't make it faster.”

## 1:15 · Show why a failure matters

On **Age eligibility**, click **Inspect** and select **Holdout**.

“The proposed change admits 18-year-olds. It also lets a 66-year-old through when the upper limit is 65. The model didn't see that test. PatchPilot withheld the patch.”

Open **Stock movement** to show the two-line repair. If time permits, show **Median of a list** and explain that a new branch is beyond these edit rules.

## 1:40 · Show something live

In the live workbench click **Try your function → Test my function**. The starter input checks an age boundary. Change 18 to 21 in the function and change the matching examples for a fresh experiment. Use offline mode for a predictable quick run. **Compare edits** and **Explain with local AI** need the local model and can take longer.

## Optional live demonstration · human approval

In the live application, open **Page count → Review proposal**. Show the reviewer the evidence and the destination. The sample targets `workspace/pagination.py`. Nothing outside that workspace will be patched.

“Even a passing test suite can miss a real requirement. That's why I made the developer the final decision-maker.”

For a demonstration without a file write, enter a reviewer name, choose **Request changes** with a reason and show the updated decision history. Try **Edit & retest** and submit a different expression such as `return (items - 1) // page_size + 1`. Check the new results. The developer must review that revision again.

Alternatively, tick the acknowledgment and choose **Approve & apply** to inspect the separate desktop prompt. Click **Cancel** to leave the file untouched. A genuine confirmation applies only the reviewed working copy. **Reviews → Open → Review rollback** requires another desktop decision. These controls are only in the live app.

## Questions I can answer

**What did I build?** A local Python repair tool that can search for small edits, ask Qwen or Groq to rank them or generate complete functions. I can inspect every attempt, check the tests and decide whether to apply the change.

**What did the AI do?** Codex helped me implement and test the application. In the application itself, Qwen and Groq can rank existing edits, generate whole replacement functions, suggest focused changes to longer functions and explain proposed changes. Python evaluates the results.

**Can it fix any repository?** Projects supports small Python modules, local calls and a restricted subset of existing tests. External dependencies, framework fixtures and unrestricted execution are outside this release.

**Does verified mean correct?** It means all supplied examples passed, including the held-back tests. An untested input can still reveal a bug.

**What would I improve next?** Collect unseen bugs, repeat the benchmark with warm and cold model starts separated, and compare additional selectors using the same tests.
