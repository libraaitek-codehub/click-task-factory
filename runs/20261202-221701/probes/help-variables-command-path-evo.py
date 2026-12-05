import click
from click.testing import CliRunner


def _catch(fn):
    try:
        return ("ok", fn())
    except Exception as exc:  # record, do not assert
        return ("error", type(exc).__name__, str(exc))


def _ctx(cmd, name="tool", **kw):
    return click.Context(cmd, info_name=name, **kw)


def _cmd(help=None, epilog=None, name="x", params=None):
    return click.Command(name, help=help, epilog=epilog, params=params or [])


def _sub_cmd(help, name="sub"):
    return click.Command(name, help=help)


def _fmt(text, path, variables):
    from click.formatting import substitute_help_vars
    return substitute_help_vars(text, path, variables)


def _names(n):
    return {f"v{i}": f"val{i}" for i in range(n)}


def _seq(pairs, **kw):
    c = _ctx(_cmd("x"), **kw)
    for k, v in pairs:
        c.set_help_var(k, v)
    return c._help_vars


def _reset_then_set():
    c = _ctx(_cmd("x"))
    c.set_help_var("org", "A")
    c.reset_help_vars()
    c.set_help_var("org", "Acme")
    return c._help_vars


def _org_tool():
    @click.group(name="tool", help="Run {org}.", invoke_without_command=True)
    @click.pass_context
    def tool(ctx):
        ctx.set_help_var("org", "Acme")

    @tool.command(name="sub", help="Works for {org}.")
    def sub():
        click.echo("ran sub")

    return tool


def _flag_tool():
    @click.group(name="tool", help="Run {org}.", invoke_without_command=True)
    @click.option("--org")
    @click.pass_context
    def tool(ctx, org):
        if org is not None:
            ctx.set_help_var("org", org)

    return tool


def _fresh_run():
    t = _flag_tool()
    r1 = CliRunner().invoke(t, ["--org", "Acme"])
    r2 = CliRunner().invoke(t, ["--help"])
    return (r1.output, r2.output)


def _child_snapshot_override():
    parent = _ctx(_cmd("p"))
    parent.set_help_var("org", "Acme")
    child = _ctx(_cmd("c"), name="sub", parent=parent)
    child.set_help_var("org", "Beta")
    return (dict(child._help_vars), dict(parent._help_vars))


def _child_later_parent():
    parent = _ctx(_cmd("p"))
    parent.set_help_var("org", "Acme")
    child = _ctx(_cmd("c"), name="sub", parent=parent)
    parent.set_help_var("env", "prod")
    return dict(child._help_vars)


def _child_inherit16_add_new():
    parent = _ctx(_cmd("p"), help_vars=_names(16))
    child = _ctx(_cmd("c"), name="sub", parent=parent)
    child.set_help_var("extra", "v")
    return dict(child._help_vars)


def _child_inherit16_overwrite():
    parent = _ctx(_cmd("p"), help_vars=_names(16))
    child = _ctx(_cmd("c"), name="sub", parent=parent)
    child.set_help_var("v3", "new")
    return dict(child._help_vars)


def _child_own_limit_fresh():
    parent = _ctx(_cmd("p"), help_vars=_names(16))
    child = _ctx(_cmd("c"), name="sub", parent=parent, help_vars={})
    child.set_help_var("extra", "v")
    return dict(child._help_vars)


def _child_parent_extra_after():
    parent = _ctx(_cmd("p"), help_vars=_names(15))
    child = _ctx(_cmd("c"), name="sub", parent=parent)
    parent.set_help_var("v15", "x")
    child.set_help_var("extra", "v")
    return (dict(parent._help_vars), dict(child._help_vars))


def _reset_parent_untouched():
    parent = _ctx(_cmd("p"))
    parent.set_help_var("org", "Acme")
    child = _ctx(_cmd("c"), name="sub", parent=parent)
    child.reset_help_vars()
    return (dict(parent._help_vars), child._help_vars)


def _parent_reset_child_keeps():
    parent = _ctx(_cmd("p"))
    parent.set_help_var("org", "Acme")
    child = _ctx(_cmd("c"), name="sub", parent=parent)
    parent.reset_help_vars()
    return dict(child._help_vars)


def _render_enabled_org():
    cmd = _cmd("Run {command_path} for {org}.")
    ctx = _ctx(cmd)
    ctx.set_help_var("org", "Acme")
    return cmd.get_help(ctx)


def _render_reset_literal():
    cmd = _cmd("Run {command_path} now.")
    ctx = _ctx(cmd)
    ctx.set_help_var("org", "Acme")
    ctx.reset_help_vars()
    return cmd.get_help(ctx)


def _render_epilog(enabled):
    cmd = _cmd(None, epilog="Run {command_path} for {org}; {missing} stays.")
    ctx = _ctx(cmd)
    if enabled:
        ctx.set_help_var("org", "Acme")
    return cmd.get_help(ctx)


def _render_wrap_substituted():
    words = "word " * 30
    cmd = _cmd("Usage notes for {command_path} " + words)
    ctx = _ctx(cmd, name="tool sub", help_vars={})
    return cmd.get_help(ctx)


def _render_wrap_literal():
    words = "word " * 30
    cmd = _cmd("Usage notes for tool sub " + words)
    ctx = _ctx(cmd, name="tool sub")
    return cmd.get_help(ctx)


def _render_group_listing():
    group = click.Group("tool", help="Root.")
    group.add_command(_sub_cmd("Works for {org}."))
    ctx = _ctx(group)
    ctx.set_help_var("org", "Acme")
    return group.get_help(ctx)


def _render_to_info_dict():
    sub = _sub_cmd("Works for {org}.")
    ctx = _ctx(sub)
    ctx.set_help_var("org", "Acme")
    return sub.to_info_dict(ctx)["help"]


def _render_option_help():
    cmd = click.Command(
        "x",
        params=[click.Option(["--x"], help="Set {org}.")],
    )
    ctx = _ctx(cmd)
    ctx.set_help_var("org", "Acme")
    return cmd.get_help(ctx)


def _render_child_path_metavar():
    parent_cmd = click.Group("tool", params=[click.Argument(["src"])])
    sub = click.Command("run", help="See {command_path}.")
    parent = click.Context(parent_cmd, info_name="tool")
    child = click.Context(sub, info_name="run", parent=parent, help_vars={})
    return sub.get_help(child)


def _render_child_inherits_org():
    parent = _ctx(_cmd("p"))
    parent.set_help_var("org", "Acme")
    sub = _sub_cmd("Works for {org}.")
    child = _ctx(sub, name="sub", parent=parent)
    return sub.get_help(child)


def _cli_plain_literal():
    @click.command(name="cli", help="Run {command_path} now.")
    def cli():
        pass

    return CliRunner().invoke(cli, ["--help"])


CASES = {
    # Context defaults and set_help_var
    "ctx_default_disabled": lambda: getattr(_ctx(_cmd("x")), "_help_vars", "MISSING"),
    "set_enables": lambda: _catch(lambda: _seq([("org", "Acme")])),
    "set_overwrite": lambda: _catch(lambda: _seq([("org", "A"), ("org", "B")])),
    "set_invalid_upper": lambda: _catch(lambda: _seq([("Org", "x")])),
    "set_invalid_command_path": lambda: _catch(lambda: _seq([("command_path", "x")])),
    "set_invalid_leading_digit": lambda: _catch(lambda: _seq([("1org", "x")])),
    "set_invalid_dash": lambda: _catch(lambda: _seq([("my-org", "x")])),
    "set_invalid_empty": lambda: _catch(lambda: _seq([("", "x")])),
    "set_valid_underscore": lambda: _catch(lambda: _seq([("_x", "1")])),
    "set_command_path_prefix": lambda: _catch(lambda: _seq([("command_path_x", "x")])),
    "limit_16_ok": lambda: _catch(lambda: _seq(list(_names(16).items()))),
    "limit_17_error": lambda: _catch(lambda: _seq(list(_names(17).items()))),
    "limit_overwrite_at_16": lambda: _catch(
        lambda: _seq(list(_names(16).items()) + [("v0", "new")])
    ),
    # Context.__init__ help_vars argument
    "init_empty_enabled": lambda: _catch(lambda: _ctx(_cmd("x"), help_vars={})._help_vars),
    "init_invalid_name": lambda: _catch(lambda: _ctx(_cmd("x"), help_vars={"Bad": "x"})),
    "init_too_many": lambda: _catch(
        lambda: _ctx(_cmd("x"), help_vars={f"v{i}": "x" for i in range(17)})
    ),
    "init_16_ok": lambda: _catch(lambda: _ctx(_cmd("x"), help_vars=_names(16))._help_vars),
    "init_detached": lambda: _catch(lambda: _init_detached()),
    "init_validation_before_count": lambda: _catch(
        lambda: _ctx(_cmd("x"), help_vars={**_names(16), "Bad": "x"})
    ),
    # Inheritance
    "child_snapshot_override": lambda: _catch(_child_snapshot_override),
    "child_later_parent_not_visible": lambda: _catch(_child_later_parent),
    "child_disabled_parent": lambda: _ctx(
        _cmd("c"), name="sub", parent=_ctx(_cmd("p"))
    )._help_vars,
    "child_empty_parent": lambda: _catch(
        lambda: _ctx(_cmd("c"), name="sub", parent=_ctx(_cmd("p"), help_vars={}))._help_vars
    ),
    "child_inherit16_add_new": lambda: _catch(_child_inherit16_add_new),
    "child_inherit16_overwrite": lambda: _catch(_child_inherit16_overwrite),
    "child_own_limit_fresh": lambda: _catch(_child_own_limit_fresh),
    "child_parent_extra_after": lambda: _catch(_child_parent_extra_after),
    # Reset
    "reset_disables": lambda: _catch(lambda: _reset_only()),
    "reset_then_set": lambda: _catch(_reset_then_set),
    "reset_parent_untouched": lambda: _catch(_reset_parent_untouched),
    "parent_reset_child_keeps": lambda: _catch(_parent_reset_child_keeps),
    # substitute_help_vars
    "sub_none": lambda: _fmt("plain text", "tool", None),
    "sub_no_tokens_empty": lambda: _fmt("plain text", "tool", {}),
    "sub_command_path": lambda: _fmt("Run {command_path}.", "tool sub", {}),
    "sub_user_var": lambda: _fmt("for {org}", "tool", {"org": "Acme"}),
    "sub_unknown": lambda: _fmt("{missing} {org}", "tool", {"org": "Acme"}),
    "sub_single_pass": lambda: _fmt("{a}", "tool", {"a": "{b}", "b": "X"}),
    "sub_path_not_rescanned": lambda: _fmt("{command_path}", "{org}", {"org": "Acme"}),
    "sub_case_sensitive": lambda: _fmt("{ORG} {Command_Path}", "tool", {"org": "Acme"}),
    "sub_format_spec": lambda: _fmt("{org:>8}", "tool", {"org": "Acme"}),
    "sub_double_braces": lambda: _fmt("{{org}}", "tool", {"org": "Acme"}),
    "sub_empty_value": lambda: _fmt("[{org}]", "tool", {"org": ""}),
    # Rendering with get_help
    "render_disabled_literal": lambda: _cmd("Run {command_path} now.").get_help(
        _ctx(_cmd("Run {command_path} now."))
    ),
    "render_disabled_org_literal": lambda: _render_disabled_org(),
    "render_enabled_empty": lambda: _render_enabled_empty(),
    "render_enabled_org": lambda: _render_enabled_org(),
    "render_epilog_enabled": lambda: _render_epilog(True),
    "render_epilog_disabled": lambda: _render_epilog(False),
    "render_wrap_substituted": lambda: _render_wrap_substituted(),
    "render_wrap_literal": lambda: _render_wrap_literal(),
    "render_group_listing": lambda: _render_group_listing(),
    "render_to_info_dict": lambda: _catch(_render_to_info_dict),
    "render_option_help": lambda: _render_option_help(),
    "render_child_path_metavar": lambda: _catch(_render_child_path_metavar),
    "render_root_path": lambda: _cmd("See {command_path}.").get_help(
        _ctx(_cmd("See {command_path}."), help_vars={})
    ),
    "render_child_inherits_org": lambda: _catch(_render_child_inherits_org),
    "render_reset_literal": lambda: _render_reset_literal(),
    # CLI-level behaviour
    "cli_eager_root": lambda: CliRunner().invoke(_org_tool(), ["--help"]).output,
    "cli_sub_inherits": lambda: CliRunner().invoke(_org_tool(), ["sub", "--help"]).output,
    "cli_fresh_run": lambda: _fresh_run(),
    "cli_plain_literal": lambda: _cli_plain_literal().output,
}


def _init_detached():
    d = {"org": "Acme"}
    c = _ctx(_cmd("x"), help_vars=d)
    d["org"] = "Late"
    d["new"] = "x"
    return dict(c._help_vars)


def _reset_only():
    c = _ctx(_cmd("x"))
    c.set_help_var("org", "Acme")
    c.reset_help_vars()
    return c._help_vars


def _render_disabled_org():
    cmd = _cmd("Set {org}.")
    return cmd.get_help(_ctx(cmd))


def _render_enabled_empty():
    cmd = _cmd("Run {command_path} now.")
    return cmd.get_help(_ctx(cmd, help_vars={}))


RELATIONS = [
    ("sub_none", "sub_no_tokens_empty", "same"),
    ("render_wrap_substituted", "render_wrap_literal", "same"),
    ("render_reset_literal", "render_disabled_literal", "same"),
    ("reset_disables", "ctx_default_disabled", "same"),
    ("reset_then_set", "set_enables", "same"),
    ("render_enabled_empty", "render_disabled_literal", "different"),
    ("render_child_inherits_org", "render_disabled_org_literal", "different"),
    ("limit_overwrite_at_16", "limit_17_error", "different"),
    ("init_empty_enabled", "ctx_default_disabled", "different"),
    ("sub_command_path", "sub_user_var", "different"),
    ("cli_eager_root", "cli_sub_inherits", "different"),
    ("render_epilog_enabled", "render_epilog_disabled", "different"),
]
