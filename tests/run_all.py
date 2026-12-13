import test_core
import test_ui_contract
import test_vision


def main():
    test_core.test_extract_json()
    test_core.test_fallback_analysis()
    test_core.test_case_report_roundtrip()
    test_core.test_normalization_clamps_score()
    test_vision.main()
    test_ui_contract.main()
    print("All PineProof tests passed")


if __name__ == "__main__":
    main()

