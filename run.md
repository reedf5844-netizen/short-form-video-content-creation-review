# Running the review

From the skill directory, run the following commands. Save the new ledger to an unused path in the project workspace.

```sh
python3 gate.py tags
python3 gate.py new "Candidate-v1" opening egypt
python3 gate.py check "/path/to/ledger.json"
python3 frames.py "/path/to/video.mp4" "/path/to/new-evidence-directory"
```

Stages are idea, board, opening, film and audience. Profiles are general and egypt. The checker validates record structure and timing. A reviewer must verify the truth of observations.

Set source and constraints. Each gate needs a status, a location or timestamp (at), an observed fact (fact) and the reasoning (reason). Use PASS, FAIL, UNKNOWN or PENDING. For UNKNOWN specify the missing evidence. For M04 fill the four factors. For H01–H03 give a two-element interval in seconds. H04 checks overlap within the first half-second.

For film review, events must cover the full duration in contiguous spans. Each event includes span, beat (null if no payoff), evidence, payoff, next, strength, change, motion and sound. List transitions in time order with t, before, carrier, after and sound. If there are no transitions, explain why in no_transition_reason. Set max_gap only when the user specifies a maximum interval between payoffs. For audience testing, provide joint and total counts for A02.

Exit codes are 0 for stage approval, 1 for invalid input, 2 for a failed gate, 3 for missing evidence and 4 for a pending gate. Review stops at the first blocking gate. A structural pass does not validate the semantic claims. Explicit user changes to constraints should be documented and reviewed against the revised requirements.
