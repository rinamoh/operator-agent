import shutil

from market.ready import FILES, ROOT, lines_with_figures, open_points


def test_an_unfinished_repository_is_not_ready():
    points = open_points()
    assert set(points) >= {"Files", "Architecture", "Context", "Memory", "Validation", "Control", "Cost", "Claims", "Decisions", "Safety"}


def test_a_figure_needs_its_file(tmp_path):
    for name in FILES:
        (tmp_path / name).write_text("# Known gaps\n", encoding="utf-8")
    for name in ("evals/cases.yaml", "registry/rules.yaml", "tests/test_rules.py"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        shutil.copy(ROOT / name, tmp_path / name)
    claims = tmp_path / "CLAIMS.md"
    claims.write_text("We passed 19 of 20 cases.\n", encoding="utf-8")
    assert any("figure without its file" in point for point in open_points(tmp_path)["Claims"])
    claims.write_text("We passed 19 of 20 cases (`evals/cases.yaml`).\n", encoding="utf-8")
    assert not any("figure without its file" in point for point in open_points(tmp_path)["Claims"])


def test_a_failed_check_must_be_disclosed(tmp_path):
    test_a_figure_needs_its_file(tmp_path)
    (tmp_path / "RESULTS.md").write_text("| Memory | Nothing went out twice | **No** | 1 repeated |\n", encoding="utf-8")
    assert any("Nothing went out twice" in point for point in open_points(tmp_path)["Claims"])


def test_dates_and_names_are_no_figures():
    assert lines_with_figures("# 5 gaps\nOn 25 December 2026 rule R7 changed.\n1. A reason.\n") == []
    assert len(lines_with_figures("It took 4 tries.")) == 1
