import types
import re  # noqa: F401  (kept for parity with spec wording; not used directly)

import click
from click.core import Context
from click.formatting import substitute_help_vars  # noqa: F401
from click.testing import CliRunner


def _guard(fn):
    """Run a case and record any exception instead of propagating it."""

    def run():
        try:
            return fn()
        except Exception as exc:  # record only, never assert
            return ("EXC", type(exc).__name__, str(exc))

    return run


def _cmd(help=None, epilog=None):
    @click.command(help=help, epilog=epilog)
    def cmd():
        pass

    return cmd


def _new(help=None, epilog=None, path="tool", help_vars=None, parent=None,
         width=None, cmd=None):
    return Context(
        cmd if cmd is not None else _cmd(help, epilog),
        info_name=path,
        parent=parent,
        help_vars=help_vars,
        terminal_width=width,
    )


def _single(help, epilog=None, setup=None, help_vars=None, path="tool", width=None):
    ctx = _new(help, epilog, path=path, help_vars=help_vars, width=width)
    if setup is not None:
        setup(ctx)
    return ctx.get_help()


def _after(fn):
    c = _new()
    fn(c)
    return dict(c._help_vars) if c._help_vars is not None else None


def _tree(sub_help, sub_epilog=None, root_help=None):
    @click.group(help=root_help)
    def root():
        pass

    @root.command(help=sub_help, epilog=sub_epilog)
    def sub():
        pass

    return root, sub


def _child(sub_help, sub_epilog=None, org=None, env=None, width=None, root_help=None):
    root, sub = _tree(sub_help, sub_epilog, root_help)
    parent = Context(root, info_name="tool", terminal_width=width)
    if org is not None:
        parent.set_help_var("org", org)
    if env is not None:
        parent.set_help_var("env", env)
    child = Context(sub, info_name="sub", parent=parent, terminal_width=width)
    return child.get_help()


def _parent_ctx(**kw):
    p = Context(_cmd(), info_name="tool")
    for k, v in kw.items():
        p.set_help_var(k, v)
    return p


def _fill(c, n):
    for i in range(n):
        c.set_help_var(f"v{i:02d}", "x")


def _set_name(name, value="x"):
    c = _new()
    c.set_help_var(name, value)
    return dict(c._help_vars) if c._help_vars is not None else None


def _snapshot_later():
    parent = _parent_ctx(org="Acme")
    child = Context(_cmd(), info_name="sub", parent=parent)
    parent.set_help_var("env", "prod")
    return dict(child._help_vars)


def _snapshot_child_write():
    parent = _parent_ctx(org="Acme")
    child = Context(_cmd(), info_name="sub", parent=parent)
    child.set_help_var("env", "x")
    return dict(parent._help_vars)


def _override_render():
    root, sub = _tree("Child {org}.", root_help="Root {org}.")
    parent = Context(root, info_name="tool")
    parent.set_help_var("org", "Acme")
    child = Context(sub, info_name="sub", parent=parent)
    child.set_help_var("org", "Beta")
    return (child.get_help(), parent.get_help())


def _child_limit_new():
    parent = _parent_ctx(**{f"v{i:02d}": "x" for i in range(16)})
    child = Context(_cmd(), info_name="sub", parent=parent)
    try:
        child.set_help_var("extra", "y")
    except RuntimeError as e:
        return ("RuntimeError", str(e), len(child._help_vars))
    return "stored"


def _child_override_existing():
    parent = _parent_ctx(**{f"v{i:02d}": "x" for i in range(16)})
    child = Context(_cmd(), info_name="sub", parent=parent)
    child.set_help_var("v00", "new")
    return child._help_vars["v00"]


def _limit17():
    c = _new()
    _fill(c, 16)
    try:
        c.set_help_var("v16", "x")
    except RuntimeError as e:
        return ("RuntimeError", str(e), len(c._help_vars))
    return ("stored", len(c._help_vars))


def _limit_overwrite():
    c = _new()
    _fill(c, 16)
    c.set_help_var("v00", "new")
    return (c._help_vars["v00"], len(c._help_vars))


def _limit_failed_mapping():
    c = _new()
    _fill(c, 16)
    try:
        c.set_help_var("extra", "v")
    except RuntimeError:
        pass
    return dict(c._help_vars)


def _reset_render():
    c = _new(help="Run {command_path} now.")
    c.set_help_var("org", "Acme")
    c.reset_help_vars()
    return c.get_help()


def _reset_then_set():
    c = _new()
    c.set_help_var("org", "Acme")
    c.reset_help_vars()
    c.set_help_var("env", "prod")
    return dict(c._help_vars)


def _reset_not_parent():
    parent = _parent_ctx(org="Acme")
    child = Context(_cmd(), info_name="sub", parent=parent)
    child.reset_help_vars()
    return dict(parent._help_vars)


def _reset_child_keeps():
    parent = _parent_ctx(org="Acme")
    child = Context(_cmd(), info_name="sub", parent=parent)
    parent.reset_help_vars()
    return dict(child._help_vars)


def _grp():
    @click.group(help="Root for {org}.")
    @click.option("--org", default=None)
    @click.pass_context
    def cli(ctx, org):
        if org is not None:
            ctx.set_help_var("org", org)

    @cli.command(help="Works for {org}. Run {command_path}.",
                 epilog="Epilog {org} at {command_path}")
    def sub():
        click.echo("ran")

    return cli


def _grp_run(args):
    return CliRunner().invoke(_grp(), args).output


def _two_invocations():
    cli = _grp()
    runner = CliRunner()
    first = runner.invoke(cli, ["--org", "Acme", "sub", "--help"]).output
    second = runner.invoke(cli, ["sub", "--help"]).output
    return (first, second)


def _short_help():
    cmd = _cmd("Works for {org}. More text.")
    c = Context(cmd, info_name="tool")
    c.set_help_var("org", "Acme")
    return cmd.get_short_help_str()


def _info_dict():
    cmd = _cmd("Works for {org}.")
    c = Context(cmd, info_name="tool")
    c.set_help_var("org", "Acme")
    return cmd.to_info_dict(c)["help"]


def _option_help():
    @click.command()
    @click.option("--x", help="Uses {org}.")
    def cmd(x):
        pass

    c = Context(cmd, info_name="tool")
    c.set_help_var("org", "Acme")
    return c.get_help()


def _format_help_text_direct():
    cmd = _cmd("A {command_path} {org} b.")
    c = Context(cmd, info_name="tool")
    c.set_help_var("org", "Acme")
    f = click.HelpFormatter()
    cmd.format_help_text(c, f)
    return f.getvalue()


_RAW = {
    # Rule 2: disabled rendering is literal
    "disabled_help_literal": lambda: _single("Run {command_path} now."),
    "disabled_epilog_literal": lambda: _single("Hi.", epilog="See {command_path} --help and {org}"),
    "disabled_org_literal": lambda: _single("Pick {org}."),

    # Rule 1: enablement
    "new_ctx_help_vars_none": lambda: _new()._help_vars,
    "set_help_var_enables": lambda: _after(lambda c: c.set_help_var("org", "Acme")),
    "reset_after_set": lambda: _after(lambda c: (c.set_help_var("org", "Acme"), c.reset_help_vars())),

    # Explicit help_vars argument
    "explicit_help_vars_empty": lambda: _new(help_vars={})._help_vars,
    "explicit_help_vars_map": lambda: _new(help_vars={"org": "Acme"})._help_vars,
    "explicit_overrides_parent": lambda: _new(help_vars={"env": "x"}, parent=_parent_ctx(org="Acme"))._help_vars,
    "explicit_empty_renders_command_path": lambda: _single("Run {command_path}.", help_vars={}),
    "explicit_map_renders_org": lambda: _single("Pick {org}.", help_vars={"org": "Acme"}),
    "set_org_renders_acme": lambda: _single("Pick {org}.", setup=lambda c: c.set_help_var("org", "Acme")),

    # Rule 3: token substitution
    "command_path_root": lambda: _single("Use {command_path}.", path="tool"),
    "command_path_child": lambda: _child("Run {command_path} now.", org="Acme"),
    "epilog_token_example": lambda: _child(
        "Help.", sub_epilog="Run {command_path} for {org}; {missing} stays.", org="Acme"),
    "case_sensitive_token": lambda: _child("Run {Command_Path} {ORG}.", org="Acme"),
    "name_not_nested": lambda: _child("x", sub_epilog="{org}", org="{command_path}"),
    "value_with_braces": lambda: _child("x", sub_epilog="{org}", org="{x}"),
    "unknown_token_kept": lambda: _child("Keep {unknown} and {}.", org="Acme"),
    "double_brace": lambda: _child("{{org}}", org="Acme"),
    "unterminated_brace": lambda: _child("Open {command_path", org="Acme"),
    "empty_value": lambda: _child("for {org}.", org=""),
    "unicode_value": lambda: _child("for {org}.", org="A\u00e7\u00e3o"),

    # Rule 8: wrapping / epilog placement
    "help_wrap_long": lambda: _child(
        "Usage notes for {command_path} " + "lorem ipsum dolor sit amet consectetur " * 4 + "{org}.",
        org="Acme"),
    "help_wrap_narrow": lambda: _child(
        "Usage notes for {command_path} " + "lorem ipsum dolor sit amet consectetur " * 4 + "{org}.",
        org="Acme", width=30),
    "epilog_column_zero": lambda: _child(
        "Main help.",
        sub_epilog="Notes for {command_path}: " + "alpha beta gamma delta " * 5 + "{org}",
        org="Acme", width=40),

    # Rule 6: inheritance snapshot
    "child_snapshot_parent_later": _snapshot_later,
    "child_snapshot_child_not_in_parent": _snapshot_child_write,
    "child_override_renders": _override_render,
    "child_override_counts_new_name": _child_limit_new,
    "child_override_existing_at_limit": _child_override_existing,

    # Rule 5: limit
    "limit_16_ok": lambda: (lambda c: (_fill(c, 16), len(c._help_vars))[1])(_new()),
    "limit_17_error": _limit17,
    "limit_overwrite_at_limit": _limit_overwrite,
    "limit_failed_leaves_mapping": _limit_failed_mapping,

    # Rule 7: reset
    "reset_render_literal": _reset_render,
    "reset_then_set_empty_mapping": _reset_then_set,
    "reset_not_parent": _reset_not_parent,
    "reset_child_keeps": _reset_child_keeps,

    # Rule 4: name validation
    "invalid_name_upper": lambda: _set_name("Org"),
    "invalid_name_command_path": lambda: _set_name("command_path"),
    "invalid_name_empty": lambda: _set_name(""),
    "invalid_name_dash": lambda: _set_name("my-var"),
    "invalid_name_trailing_newline": lambda: _set_name("org\n"),
    "valid_name_underscore": lambda: _set_name("_x1"),
    "invalid_name_leading_digit": lambda: _set_name("1org"),

    # Rule 7 / cross-invocation and group listing
    "group_listing_literal": lambda: _grp_run(["--help"]),
    "group_sub_help_substituted": lambda: _grp_run(["--org", "Acme", "sub", "--help"]),
    "group_sub_help_disabled": lambda: _grp_run(["sub", "--help"]),
    "group_two_invocations_no_leak": _two_invocations,

    # Rule 9: unaffected surfaces
    "short_help_unaffected": _short_help,
    "info_dict_unaffected": _info_dict,
    "option_help_unaffected": _option_help,
    "format_help_text_direct": _format_help_text_direct,

    # Direct substitute_help_vars
    "sub_none_unchanged": lambda: substitute_help_vars("Run {org} {}", "tool sub", None),
    "sub_empty_map": lambda: substitute_help_vars("Run {org} {}", "tool sub", {}),
    "sub_basic": lambda: substitute_help_vars(
        "Run {command_path} for {org}; {missing}.", "tool sub", {"org": "Acme"}),
    "sub_mappingproxy": lambda: substitute_help_vars(
        "Run {command_path} for {org}; {missing}.", "tool sub",
        types.MappingProxyType({"org": "Acme"})),
    "sub_single_pass": lambda: substitute_help_vars("{org}", "tool", {"org": "{command_path}"}),
    "sub_name_absent_from_map": lambda: substitute_help_vars("{env}", "tool", {"org": "x"}),
}

CASES = {name: _guard(fn) for name, fn in _RAW.items()}

RELATIONS = [
    ("disabled_help_literal", "reset_render_literal", "same"),
    ("explicit_map_renders_org", "set_org_renders_acme", "same"),
    ("sub_basic", "sub_mappingproxy", "same"),
    ("sub_none_unchanged", "sub_empty_map", "same"),
    ("sub_basic", "sub_empty_map", "different"),
    ("disabled_help_literal", "command_path_child", "different"),
    ("limit_16_ok", "limit_17_error", "different"),
    ("valid_name_underscore", "invalid_name_dash", "different"),
    ("group_sub_help_disabled", "group_sub_help_substituted", "different"),
    ("explicit_empty_renders_command_path", "disabled_help_literal", "different"),
    ("invalid_name_upper", "invalid_name_dash", "different"),
]
