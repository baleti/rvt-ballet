"""rvtq: query CLI. `rvtq --sql "select ..." FILE...` works now; the DSL form (`rvtq '/rvt/text/...' FILE...`) arrives with the pickerdsl row source."""
import sys


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--sql' in argv:
        argv.remove('--sql')
        from .sqlq import main as sql_main
        return sql_main(argv)
    print('rvtq: DSL queries are not available yet in this build (needs the pickerdsl row source); use --sql "select ..." FILE...', file=sys.stderr)
    return 2
