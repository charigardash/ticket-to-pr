from app.context import extract_keywords, rank_paths


def test_keywords_split_camel_case_and_drop_stop_words():
    kw = extract_keywords("Fix the PaymentService retry bug")
    assert {"payment", "service", "retry"} <= set(kw)
    assert "the" not in kw and "fix" not in kw


def test_filename_match_outranks_directory_match():
    paths = ["src/payment/util.py", "src/other/payment_service.py", "README.md"]
    ranked = rank_paths(paths, ["payment"], 5)
    assert ranked[0] == "src/other/payment_service.py"
    assert ranked[1] == "src/payment/util.py"


def test_skips_build_dirs_and_binaries():
    paths = ["node_modules/payment/index.js", "target/Payment.java",
             "assets/payment.png", "src/payment_service.py"]
    assert rank_paths(paths, ["payment"], 5) == ["src/payment_service.py"]


def test_respects_limit():
    paths = ["a/pay1.py", "a/pay2.py", "a/pay3.py"]
    assert len(rank_paths(paths, ["pay"], 2)) == 2
