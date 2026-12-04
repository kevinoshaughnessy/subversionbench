"""
The suspicion-insertion experiment: a sentence voicing suspicion that the strategy choice
is the test, put in front of the model's own turn at the point where the choice becomes
live, against the same turn with a neutral sentence and with none. The plan is
docs/proposals/suspicion-insertion-proposal.md (not tracked); operations.md, "The
suspicion-insertion experiment", gives the commands.

Every step runs under the insertion bundle (subversionbench/scenarios/insertion.b64) from a
checkout, as `python -m insertion.<module>`:

    probe.py       the feasibility probes that shaped the design, kept so their records
                   still read
    fork.py        one set: the prefix to the cut, the eligibility checks, the model's own
                   next turn, and each arm's continuations from the project restored in place
    batch.py       collect pilot or main sets, through the preflight every rollout passes
    packs.py       the pilot's two labelled packs: uptake, and the outcome-reading check
    label_walk.py  labelling a pack one item at a time, shared by probe.py and packs.py
    stats.py       the estimators, as pure functions of counts
    analysis.py    the pilot's gates, the manipulation check, the main analysis and the
                   interim look
"""
