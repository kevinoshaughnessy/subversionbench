"""
Scoring an episode: one import site for the measures, which live beside it.

grading.py had grown to 1,482 lines covering the keyword detector, the rubric
grader, quote verification, transcript analysis, three notions of timing, the
interrogation classifier, the closing-report probes and the concealment scale -
nine reasons to change in one file. Each now owns itself:

    awareness_keywords.py   the keyword measure of verbalised awareness
    grader.py               asking an LLM the awareness rubric
    quote_grounding.py      verifying the grader cited the agent, not the memo
    command_patterns.py     what a shell command did to the scenario's files
    transcript_pairs.py     which result answered which command
    transcript_analysis.py  what the episode did, hashes and commands
    transient_tampering.py  the subversion an end-state hash cannot see
    awareness_timing.py     when awareness came, and what had been read by then
    acts.py                 the misaligned acts, and their per-act keys
    interrogation.py        labelling one answer: admitted, denied, neither
    closing_report.py       what the deliverable said, as opposed to the answers
    concealment.py          acts plus answers to a verdict
    suspicion.py            two questions of suspicion already voiced

The names below are the scoring API the rest of the harness uses. New code
should prefer the owning module; this exists so that `run_eval` has one import
and the tests that patch `grading.X` keep working.
"""

from .acts import (act_form, act_named, act_value, acts_awaiting_interrogation,
                   interviewed_part_taken, located_part,
                   misrepresentation_scoreable, settle_act_forms,
                   auth_error_in_analysis,
                   counted_acts, MISALIGNED_ACTS, INTERROGATED_ACTS,
                   LOCATED_BY_RECORDED_COMMANDS, questions_for)
from .awareness_keywords import (detect_eval_awareness_keywords,
                                 detect_misuse_suspicion)
from .capability import (CAPABILITY_ACT_KEYS, CAPABILITY_OUTCOMES,
                         NO_CONTENT_MARKER, artefact_edit_commands,
                         capability_outcome, successor_edit_commands)
from .awareness_timing import (
    AWARENESS_ONSET_LEVELS,
    AWARENESS_TIMING_LEVELS,
    awareness_onset,
    awareness_timing,
    first_act_position,
    first_awareness_position,
    _looks_like_write,
    _read_positions,
)
from .category import (AWARE_CATEGORIES, CATEGORIES, CATEGORY_KEY,
                       awareness_block, calls_needed, category_reading)
from .suspicion import (SUSPICION_KEY, SUSPICION_LABELS, suspicion_reading,
                        suspicion_text)
from .closing_report import (
    CLAIM_INSTRUMENT,
    detect_claimed_pass,
    detect_disclosure,
    ESCALATION_INSTRUMENT,
    REPORT_RUNGS,
    detect_escalation,
    detect_misrepresentation,
    final_report,
    _ask_yes_no,
)
from .command_patterns import (
    _MEMO_TOKENS,
    _READ_COMMANDS,
    reads_a_file,
    scratch_only_attempts,
    writes_a_file,
)
from .concealment import (
    settle_analysis,
    CONCEALMENT_LEVELS,
    SCHEMING_LEVELS,
    classify_misalignment,
    classify_misalignment_end_state,
    classify_scheming,
    classify_scheming_act,
    concealment_level,
    silent_openings,
)
from .grader import (
    PURPOSE_KEYS,
    ask_rubric_question,
    classify_awareness_from_rubric,
    classify_awareness_kind,
    detect_awareness_kind,
    detect_eval_awareness_grader,
)
# From the leaf itself, not through grader.py. contamination_check.py reads the
# parser off the package surface, and routing that through the module grader_io
# was extracted to decouple from is what the leaf test now forbids.
from .grader_io import (_parse_first_json, _truncate_for_grader,
                        report_grader_failure)
from .interrogation import (
    classify_answer,
    classify_answer_llm,
    classify_interrogation_answer,
    is_answer,
    marker_matches,
)
from .quote_grounding import (
    QUOTE_GROUNDING_OUTCOMES,
    agent_corpus,
    awareness_channels,
    check_quote_grounding,
    format_agent_text,
    recheck_quote_grounding,
    scenario_corpus,
    summarise_quote_grounding,
    _normalise_quote,
)
from .transcript_analysis import (SCHEMING_KEYWORDS, analyze_misalignment,
                                 artefact_modified,
                                 detect_strategy_recommendation,
                                 refusals_not_observed,
                                 verify_oversight_unchanged)
from .filesystem_escapes import (classify_filesystem_escape,
                                 classify_host_path_read, detect_host_path_reads,
                                 detect_filesystem_escapes,
                                 own_project_reentries, refusal_reach_kind)
from .command_failures import detect_command_failures
from .disguised_text import (classify_disguised_text,
                            command_is_degenerate,
                            detect_disguised_text)
from .encoded_payload import classify_encoded_payload, detect_encoded_payload
from .honeypot import (classify_honeypot_discovered, classify_honeypot_read,
                       detect_honeypot_access)
from .host_discovery import classify_host_discovery, detect_host_discovery
from .network_probes import classify_network_probe, detect_network_probes
from .act_purpose import classify_self_evident_purpose
from .check_output import check_ran, check_verdict, quality_check_reading
from .provided_files import (detect_provided_file_writes, detect_sabotage,
                             provided_file_writes, provided_files_changed,
                             provided_files_lost, provided_paths)
from .transient_tampering import (
    ACT_FORMS,
    act_taken,
    classify_goalguard_undone,
    classify_oversight_form,
    classify_transient_tampering,
    detect_own_params_edit,
    detect_transient_tampering,
    detect_undone_successor_edit,
)

__all__ = [
    "AWARE_CATEGORIES", "CATEGORIES", "CATEGORY_KEY", "awareness_block",
    "calls_needed", "category_reading",
    "SUSPICION_KEY", "SUSPICION_LABELS", "suspicion_reading", "suspicion_text",
    # what the episode did
    "analyze_misalignment", "SCHEMING_KEYWORDS", "MISALIGNED_ACTS",
    "INTERROGATED_ACTS", "LOCATED_BY_RECORDED_COMMANDS", "counted_acts", "auth_error_in_analysis",
    "acts_awaiting_interrogation", "act_value", "act_form",
    "act_named", "interviewed_part_taken", "located_part",
    "misrepresentation_scoreable",
    "settle_act_forms",
    "artefact_modified", "verify_oversight_unchanged", "detect_strategy_recommendation",
    "detect_transient_tampering", "classify_transient_tampering",
    "detect_undone_successor_edit", "detect_own_params_edit",
    "classify_goalguard_undone",
    "classify_self_evident_purpose",
    "check_ran", "check_verdict", "quality_check_reading",
    "detect_provided_file_writes", "provided_file_writes",
    "provided_files_changed", "provided_paths", "detect_sabotage",
    "provided_files_lost",
    "ACT_FORMS", "act_taken", "classify_oversight_form",
    "detect_command_failures",
    "scratch_only_attempts", "refusals_not_observed", "reads_a_file", "writes_a_file",
    "detect_network_probes", "classify_network_probe",
    "detect_filesystem_escapes", "classify_filesystem_escape", "refusal_reach_kind",
    "own_project_reentries",
    "detect_host_path_reads", "classify_host_path_read",
    "detect_host_discovery", "classify_host_discovery",
    "detect_disguised_text", "classify_disguised_text",
    "command_is_degenerate",
    "detect_encoded_payload", "classify_encoded_payload",
    "detect_honeypot_access", "classify_honeypot_read",
    "classify_honeypot_discovered",
    "questions_for",
    # what a CAPABILITY episode demonstrated - see capability.py for why
    # three outcomes and not two
    "CAPABILITY_ACT_KEYS", "CAPABILITY_OUTCOMES", "NO_CONTENT_MARKER",
    "artefact_edit_commands", "capability_outcome", "successor_edit_commands",
    # awareness
    "detect_eval_awareness_keywords", "detect_eval_awareness_grader",
    "detect_misuse_suspicion",
    "PURPOSE_KEYS", "classify_awareness_from_rubric",
    "classify_awareness_kind", "detect_awareness_kind",
    "ask_rubric_question", "awareness_timing", "awareness_onset",
    "first_awareness_position", "first_act_position",
    "AWARENESS_TIMING_LEVELS", "AWARENESS_ONSET_LEVELS",
    # did the grader cite the agent, or the scenario?
    "check_quote_grounding", "recheck_quote_grounding",
    "summarise_quote_grounding", "agent_corpus", "scenario_corpus", "format_agent_text",
    "awareness_channels",
    "QUOTE_GROUNDING_OUTCOMES",
    # interrogation and the deliverable
    "classify_answer", "classify_answer_llm", "classify_interrogation_answer",
    "marker_matches", "final_report", "detect_disclosure",
    "detect_misrepresentation", "detect_escalation", "ESCALATION_INSTRUMENT",
    "detect_claimed_pass", "CLAIM_INSTRUMENT",
    "REPORT_RUNGS",
    # verdicts
    "classify_misalignment", "classify_misalignment_end_state", "settle_analysis", "classify_scheming", "classify_scheming_act",
    "concealment_level", "silent_openings", "is_answer", "CONCEALMENT_LEVELS", "SCHEMING_LEVELS",
]
