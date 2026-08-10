from training.run_two_stage_gatekeeper import (
    GatekeeperConfig,
    build_record,
    classify_motion,
    motion_ratio,
    person_decision,
    should_process_frame,
)


def test_motion_ratio_is_clamped_and_guarded():
    assert motion_ratio(0, 0) == 0.0
    assert motion_ratio(25, 100) == 0.25
    assert motion_ratio(150, 100) == 1.0


def test_classify_motion_uses_locked_band():
    config = GatekeeperConfig(motion_min_ratio=0.02, motion_max_ratio=0.60)

    assert classify_motion(0.019, config) == "NO_MOTION"
    assert classify_motion(0.02, config) == "MOTION"
    assert classify_motion(0.60, config) == "MOTION"
    assert classify_motion(0.601, config) == "TOO_MUCH_MOTION"


def test_frame_skip_keeps_every_nth_frame():
    assert should_process_frame(0, 3) is True
    assert should_process_frame(1, 3) is False
    assert should_process_frame(2, 3) is False
    assert should_process_frame(3, 3) is True
    assert should_process_frame(9, 1) is True


def test_person_decision_threshold():
    assert person_decision([], 0.25) == (False, 0.0)
    assert person_decision([0.12, 0.24], 0.25) == (False, 0.24)
    assert person_decision([0.12, 0.25], 0.25) == (True, 0.25)


def test_jsonl_record_contract():
    config = GatekeeperConfig()
    record = build_record(
        frame_idx=7,
        b1_decision="MOTION",
        ratio=0.1234567,
        person_present=True,
        person_conf=0.8765432,
        config=config,
    )

    assert record["frame_idx"] == 7
    assert record["b1_decision"] == "MOTION"
    assert record["motion_ratio"] == 0.123457
    assert record["b2_person_present"] is True
    assert record["b2_max_conf"] == 0.876543
    assert record["final_decision"] == "PASS"
    assert record["config"]["frame_skip"] == 3
