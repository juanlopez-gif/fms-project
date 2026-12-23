import pytest

from fms.cli import main

LEGACY = ("status", "orchestrate", "acceptance")


def _help(capsys, argv):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 0
    return capsys.readouterr().out


@pytest.mark.parametrize("command", LEGACY)
def test_legacy_subcommand_help_is_frozen(capsys, command):
    out = _help(capsys, [command, "--help"])
    assert "LEGACY-FROZEN" in out
    assert "AGENTS.md" in out


def test_top_level_help_lists_legacy_commands(capsys):
    lines = _help(capsys, ["--help"]).splitlines()
    for command in LEGACY:
        assert any(l.strip().startswith(command + " ") and "LEGACY-FROZEN" in l for l in lines), command


@pytest.mark.parametrize("command", ["solve", "validate-instance"])
def test_other_commands_not_legacy(capsys, command):
    out = _help(capsys, [command, "--help"])
    assert "LEGACY-FROZEN" not in out
    if command != "solve":
        assert "LEGACY" not in out
    else:
        # En solve, LEGACY solo aparece en la entrada de --profile.
        assert "LEGACY" in out
        lines = out.splitlines()
        start = next(i for i, l in enumerate(lines) if l.lstrip().startswith("--profile"))
        end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("--")), len(lines))
        outside = lines[:start] + lines[end:]
        assert not any("LEGACY" in l for l in outside)
