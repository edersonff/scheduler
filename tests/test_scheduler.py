import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scheduler.cli import NAME_RE, main, schedule_spec


def test_schedule_shapes():
    assert schedule_spec("hourly") == "hourly"
    assert schedule_spec("daily 07:00") == "*-*-* 07:00:00"
    assert schedule_spec("daily 7:05") == "*-*-* 07:05:00"
    assert schedule_spec("weekly mon 08:30") == "mon *-*-* 08:30:00"
    assert schedule_spec("*:0/5") == "*:0/5"


def test_schedule_rejects():
    assert schedule_spec("daily 25:00") is None
    assert schedule_spec("daily 7") is None
    assert schedule_spec("weekly fry 07:00") is None
    assert schedule_spec("weekly mon") is None


def test_name_rules():
    assert NAME_RE.fullmatch("daily-brief")
    assert NAME_RE.fullmatch("abc123")
    assert not NAME_RE.fullmatch("UPPER")
    assert not NAME_RE.fullmatch("with space")
    assert not NAME_RE.fullmatch("-leading")


def test_add_without_command_fails(capsys):
    sys.argv = ["scheduler", "add", "x", "hourly"]
    rc = main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "no command" in out or "--" in out


def test_unknown_op_fails(capsys):
    sys.argv = ["scheduler", "explode"]
    rc = main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "unknown" in out
