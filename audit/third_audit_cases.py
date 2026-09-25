"""Entrada histórica: los casos corregidos están en tests/test_third_audit.py."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from conftest import isolated_publication_registry
from test_third_audit import (
    test_concurrent_publications_create_only_one_form,
    test_modified_approved_recipe_is_rejected,
    test_review_diff_before_value_matches_verified_base,
    test_saving_new_decisions_invalidates_approved_packet,
    test_approval_is_bound_to_packet_seen_by_reviewer,
    test_corrupt_session_does_not_prevent_app_start,
    test_restart_does_not_select_unfinished_run,
    test_control_unchanged_recipe_processes,
    test_control_changed_base_blocks_proposal,
    test_control_valid_session_recovers,
)
