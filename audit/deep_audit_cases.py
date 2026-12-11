"""Entrada compatible de la auditoría; los casos viven ahora en tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from test_deep_audit import (
    test_error_rule_reports_missing_configuration,
    test_literal_na_survives_input,
    test_excel_native_time_survives_normalization,
    test_reserved_filename_in_media_is_not_exempt,
    test_publish_uses_only_verified_bytes,
    test_second_packet_preserves_first_review_output,
    test_reused_delivery_contains_only_current_batch,
    test_web_mapping_supports_equal_structure_different_sheet_names,
    test_review_failure_leaves_no_partial_outputs,
    test_control_valid_error_rule_detects_underage,
    test_control_normal_extra_file_is_rejected,
)
