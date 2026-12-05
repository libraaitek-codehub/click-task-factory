import click
from click.testing import CliRunner

def _run(t, args):
    @click.command()
    @click.option("--n", type=t)
    def cli(n):
        click.echo(repr(n))
    return CliRunner().invoke(cli, args)

def _make(**kw):
    return click.IntRange(**kw).step

CASES = {f"v{v}": (lambda v=v: _run(click.IntRange(0, 100, step=5), ["--n", str(v)])) for v in (0, 1, 5, 7, 99, 100, 105)}
CASES.update({f"min3_v{v}": (lambda v=v: _run(click.IntRange(3, 30, step=4), ["--n", str(v)])) for v in (3, 7, 8, 11)})
CASES.update({f"nomin_v{v}": (lambda v=v: _run(click.IntRange(max=50, step=10), ["--n", str(v)])) for v in (-20, -15, 40)})
CASES.update({f"size_{a}_{b}_{s}": (lambda a=a, b=b, s=s: _make(min=a, max=b, step=s)) for a, b, s in ((0, 10, 10), (0, 10, 11), (5, 10, 6), (5, 10, 5), (2, 20, 18), (2, 20, 19))})
CASES.update({f"bad_{i}": (lambda s=s: _make(step=s)) for i, s in enumerate((0, -1, 2.5, "5", True))})
CASES["v5_again"] = lambda: _run(click.IntRange(0, 100, step=5), ["--n", "05"])

# metamorphic relations: "5" and "05" are the same number; 5 and 7 must be treated differently
RELATIONS = [("v5", "v5_again", "same"), ("v5", "v7", "different")]
