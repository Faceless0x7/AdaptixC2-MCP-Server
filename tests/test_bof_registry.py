"""Tests for registry/bof_registry.py — default-deny allowlist semantics."""
import textwrap

import pytest

from registry.bof_registry import BofRegistry


def _load(tmp_path, content):
    cfg = tmp_path / "bofs.yaml"
    cfg.write_text(textwrap.dedent(content), encoding="utf-8")
    return BofRegistry.load(cfg)


def test_missing_file_denies_everything(tmp_path):
    reg = BofRegistry.load(tmp_path / "does_not_exist.yaml")
    assert reg.group_names() == []
    assert not reg.tool_allowed("AD-BOF")
    assert not reg.command_allowed("AD-BOF", "dcsync all")


def test_empty_and_commented_config_denies_everything(tmp_path):
    reg = _load(tmp_path, """
        # AD-BOF:
        #   - dcsync single
    """)
    assert reg.group_names() == []
    assert not reg.tool_allowed("AD-BOF")


def test_group_with_empty_list_denies_group(tmp_path):
    reg = _load(tmp_path, "AD-BOF:\n")
    assert not reg.tool_allowed("AD-BOF")


def test_allowed_prefix_matches_with_arguments(tmp_path):
    reg = _load(tmp_path, """
        AD-BOF:
          - dcsync single
          - readlaps
    """)
    assert reg.tool_allowed("AD-BOF")
    assert reg.command_allowed("AD-BOF", "dcsync single jane.doe -dc dc01")
    assert reg.command_allowed("AD-BOF", "readlaps -target WIN10")
    # sibling subcommand is NOT allowed by a prefix of another subcommand
    assert not reg.command_allowed("AD-BOF", "dcsync all")
    assert not reg.command_allowed("AD-BOF", "badtakeover ou user sid dn dom")


def test_all_grants_whole_group(tmp_path):
    reg = _load(tmp_path, "SAL-BOF: all\n")
    assert reg.tool_allowed("SAL-BOF")
    assert reg.command_allowed("SAL-BOF", "whoami")
    assert reg.command_allowed("SAL-BOF", "privcheck all")
    assert not reg.command_allowed("AD-BOF", "whoami")  # other groups unaffected


def test_disabled_group_cannot_be_reached_via_other_group(tmp_path):
    reg = _load(tmp_path, "SAL-BOF:\n  - whoami\n")
    assert not reg.command_allowed("Injection-BOF", "whoami")


def test_invalid_yaml_fails_fast(tmp_path):
    cfg = tmp_path / "bofs.yaml"
    cfg.write_text("AD-BOF: [unclosed", encoding="utf-8")
    with pytest.raises(SystemExit):
        BofRegistry.load(cfg)


def test_wrong_value_type_fails_fast(tmp_path):
    # non-dict document
    cfg = tmp_path / "b1.yaml"
    cfg.write_text("- just\n- a\n- list\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        BofRegistry.load(cfg)
    # group value that is neither list, 'all' nor None
    cfg2 = tmp_path / "b2.yaml"
    cfg2.write_text("AD-BOF: 42\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        BofRegistry.load(cfg2)
