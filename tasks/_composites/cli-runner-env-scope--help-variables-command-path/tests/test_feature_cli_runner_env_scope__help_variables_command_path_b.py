import click
import click.formatting
import pytest
from click.testing import CliRunner


def _parent_ctx(name="tool", group=None):
    if group is None:
        group = click.Group(name)
    return click.Context(group, info_name=name)


# ---------------- R1: enablement ----------------

def test_r11_new_context_help_vars_disabled():
    ctx = click.Context(click.Command("tool"))
    assert ctx._help_vars is None


def test_r11_set_help_var_enables_and_stores():
    ctx = click.Context(click.Command("tool"))
    ctx.set_help_var("org", "Acme")
    assert ctx._help_vars == {"org": "Acme"}


def test_r11_child_of_disabled_parent_stays_disabled():
    parent = click.Context(click.Group("tool"))
    child = click.Context(click.Command("sub"), parent=parent)
    assert child._help_vars is None


def test_r11_explicit_help_vars_argument_enables():
    ctx = click.Context(click.Command("tool"), help_vars={"org": "X"})
    assert ctx._help_vars == {"org": "X"}


def test_r11_setting_on_child_does_not_enable_parent():
    parent = _parent_ctx()
    child = click.Context(click.Command("sub"), parent=parent, info_name="sub")
    child.set_help_var("org", "Acme")
    assert parent._help_vars is None


# ---------------- R2: disabled output unchanged ----------------

def test_r12_disabled_help_keeps_literal_command_path_braces():
    cmd = click.Command("tool", help="Run {command_path} now.")
    ctx = click.Context(cmd)
    assert ctx._help_vars is None
    assert "Run {command_path} now." in ctx.get_help()


def test_r12_disabled_epilog_keeps_literal_org_braces():
    cmd = click.Command("tool", epilog="See {org} page.")
    ctx = click.Context(cmd)
    assert ctx._help_vars is None
    assert "See {org} page." in ctx.get_help()


# ---------------- R3: substitution semantics ----------------

def test_r13_epilog_substitutes_command_path_and_org_keeps_unknown():
    parent = _parent_ctx()
    sub = click.Command("sub", epilog="Run {command_path} for {org}; {missing} stays.")
    ctx = click.Context(sub, parent=parent, info_name="sub")
    ctx.set_help_var("org", "Acme")
    assert "Run tool sub for Acme; {missing} stays." in ctx.get_help()


def test_r13_help_text_substitutes_command_path():
    parent = _parent_ctx()
    sub = click.Command("sub", help="Use {command_path}.")
    ctx = click.Context(sub, parent=parent, info_name="sub")
    ctx.set_help_var("org", "Acme")
    assert "Use tool sub." in ctx.get_help()


def test_r13_tokens_are_case_sensitive():
    ctx = click.Context(click.Command("tool", help="Run {Command_Path} and {ORG} {org}."))
    ctx.set_help_var("org", "Acme")
    out = ctx.get_help()
    assert "Run {Command_Path} and {ORG} Acme." in out


def test_r13_substitute_function_single_pass_no_rescan():
    result = click.formatting.substitute_help_vars(
        "{a}-{b}", "tool", {"a": "{b}", "b": "Z"}
    )
    assert result == "{b}-Z"


def test_r13_substitute_function_value_command_path_not_rescanned():
    result = click.formatting.substitute_help_vars(
        "{org}", "tool sub", {"org": "{command_path}"}
    )
    assert result == "{command_path}"


def test_r13_substitute_function_none_returns_text_unchanged():
    text = "{command_path} {x}"
    assert click.formatting.substitute_help_vars(text, "tool", None) == text


# ---------------- R4: name validation ----------------

def test_r14_uppercase_name_rejected_with_exact_message():
    ctx = click.Context(click.Command("tool"))
    with pytest.raises(ValueError) as excinfo:
        ctx.set_help_var("Org", "x")
    assert str(excinfo.value) == "invalid help variable name 'Org'"


def test_r14_command_path_name_is_reserved():
    ctx = click.Context(click.Command("tool"))
    with pytest.raises(ValueError) as excinfo:
        ctx.set_help_var("command_path", "x")
    assert str(excinfo.value) == "invalid help variable name 'command_path'"


def test_r14_rejected_name_stores_nothing():
    ctx = click.Context(click.Command("tool"))
    with pytest.raises(ValueError):
        ctx.set_help_var("my-var", "x")
    assert not ctx._help_vars


def test_r14_empty_name_rejected():
    ctx = click.Context(click.Command("tool"))
    with pytest.raises(ValueError) as excinfo:
        ctx.set_help_var("", "x")
    assert str(excinfo.value) == "invalid help variable name ''"


def test_r14_leading_underscore_name_accepted():
    ctx = click.Context(click.Command("tool"))
    ctx.set_help_var("_x1", "v")
    assert ctx._help_vars == {"_x1": "v"}


# ---------------- R5: 16-variable limit ----------------

def test_r15_sixteen_names_allowed():
    ctx = click.Context(click.Command("tool"))
    for i in range(16):
        ctx.set_help_var(f"name_{i:02d}", "v")
    assert len(ctx._help_vars) == 16


def test_r15_seventeenth_name_rejected_and_mapping_unchanged():
    ctx = click.Context(click.Command("tool"))
    for i in range(16):
        ctx.set_help_var(f"name_{i:02d}", "v")
    with pytest.raises(RuntimeError) as excinfo:
        ctx.set_help_var("extra", "v")
    assert str(excinfo.value) == "too many help variables (limit is 16)"
    assert len(ctx._help_vars) == 16
    assert "extra" not in ctx._help_vars


def test_r15_overwrite_at_limit_is_allowed():
    ctx = click.Context(click.Command("tool"))
    for i in range(16):
        ctx.set_help_var(f"name_{i:02d}", "v")
    ctx.set_help_var("name_00", "new")
    assert ctx._help_vars["name_00"] == "new"


# ---------------- R6: inheritance ----------------

def test_r16_child_receives_snapshot_of_parent():
    parent = _parent_ctx()
    parent.set_help_var("org", "Acme")
    child = click.Context(click.Command("sub"), parent=parent, info_name="sub")
    assert child._help_vars == {"org": "Acme"}


def test_r16_parent_changes_after_creation_not_visible_in_child():
    parent = _parent_ctx()
    parent.set_help_var("org", "Acme")
    child = click.Context(click.Command("sub"), parent=parent, info_name="sub")
    parent.set_help_var("env", "prod")
    assert "env" not in child._help_vars


def test_r16_child_changes_not_visible_in_parent():
    parent = _parent_ctx()
    parent.set_help_var("org", "Acme")
    child = click.Context(click.Command("sub"), parent=parent, info_name="sub")
    child.set_help_var("org", "Beta")
    assert parent._help_vars == {"org": "Acme"}


def test_r16_child_override_renders_child_value_parent_keeps_own():
    parent = _parent_ctx()
    parent.set_help_var("org", "Acme")
    sub = click.Command("sub", help="Owned by {org}.")
    child = click.Context(sub, parent=parent, info_name="sub")
    child.set_help_var("org", "Beta")
    assert "Owned by Beta." in child.get_help()
    assert "Owned by Acme." in click.Context(
        click.Command("sub", help="Owned by {org}."), parent=parent, info_name="sub"
    ).get_help()


def test_r16_overriding_inherited_name_at_limit_does_not_raise():
    parent = _parent_ctx()
    for i in range(16):
        parent.set_help_var(f"name_{i:02d}", "v")
    child = click.Context(click.Command("sub"), parent=parent, info_name="sub")
    child.set_help_var("name_00", "new")
    assert child._help_vars["name_00"] == "new"


def test_r16_new_name_in_child_counts_toward_child_limit():
    parent = _parent_ctx()
    for i in range(16):
        parent.set_help_var(f"name_{i:02d}", "v")
    child = click.Context(click.Command("sub"), parent=parent, info_name="sub")
    with pytest.raises(RuntimeError) as excinfo:
        child.set_help_var("extra", "v")
    assert str(excinfo.value) == "too many help variables (limit is 16)"


# ---------------- R7: reset and invocation isolation ----------------

def test_r17_reset_disables_help_vars():
    ctx = click.Context(click.Command("tool"))
    ctx.set_help_var("org", "Acme")
    ctx.reset_help_vars()
    assert ctx._help_vars is None


def test_r17_after_reset_placeholder_rendered_literally():
    ctx = click.Context(click.Command("tool", help="Hello {org}."))
    ctx.set_help_var("org", "Acme")
    ctx.reset_help_vars()
    assert "Hello {org}." in ctx.get_help()


def test_r17_reset_does_not_affect_parent():
    parent = _parent_ctx()
    parent.set_help_var("org", "Acme")
    child = click.Context(click.Command("sub"), parent=parent, info_name="sub")
    child.reset_help_vars()
    assert parent._help_vars == {"org": "Acme"}


def test_r17_set_after_reset_reenables_with_only_new_value():
    ctx = click.Context(click.Command("tool"))
    ctx.set_help_var("org", "Acme")
    ctx.reset_help_vars()
    ctx.set_help_var("a", "1")
    assert ctx._help_vars == {"a": "1"}


def test_r17_second_invocation_does_not_inherit_help_vars():
    @click.command(help="Hi {org}.")
    def cli():
        click.get_current_context().set_help_var("org", "Acme")
        click.echo("ran")

    runner = CliRunner()
    first = runner.invoke(cli, [])
    assert first.exit_code == 0
    second = runner.invoke(cli, ["--help"])
    assert "Hi {org}." in second.output
    assert "Hi Acme." not in second.output


# ---------------- R8: wrapping and epilog placement ----------------

def test_r18_substituted_help_wraps_like_literal_text():
    parent = _parent_ctx()
    text_tpl = (
        "Usage notes for {command_path} and some more words that will need "
        "to wrap across several lines at this narrow width setting."
    )
    text_lit = text_tpl.replace("{command_path}", "tool sub")

    ctx_a = click.Context(
        click.Command("sub", help=text_tpl), parent=parent, info_name="sub",
        max_content_width=40,
    )
    ctx_a.set_help_var("org", "Acme")

    ctx_b = click.Context(
        click.Command("sub", help=text_lit), parent=parent, info_name="sub",
        max_content_width=40,
    )
    assert ctx_a.get_help() == ctx_b.get_help()




# ---------------- R9: scope of substitution ----------------

def test_r19_short_help_in_commands_listing_not_substituted():
    sub = click.Command("sub", help="Works for {org}.")
    group = click.Group("tool", commands={"sub": sub})
    parent = _parent_ctx(group=group)
    parent.set_help_var("org", "Acme")
    out = parent.get_help()
    assert "Works for {org}." in out
    assert "Works for Acme." not in out


def test_r19_subcommand_help_page_is_substituted():
    sub = click.Command("sub", help="Works for {org}.")
    group = click.Group("tool", commands={"sub": sub})
    parent = _parent_ctx(group=group)
    parent.set_help_var("org", "Acme")
    child = click.Context(sub, parent=parent, info_name="sub")
    assert "Works for Acme." in child.get_help()


def test_r19_option_help_not_substituted():
    sub = click.Command("sub")
    sub.params.append(click.Option(["--pick"], help="Pick {org}."))
    parent = _parent_ctx()
    child = click.Context(sub, parent=parent, info_name="sub")
    child.set_help_var("org", "Acme")
    out = child.get_help()
    assert "Pick {org}." in out
    assert "Pick Acme." not in out
