"""How TestHive's Python code starts another of its libraries."""
import sys, os

HERE = os.path.dirname(os.path.abspath(__file__))


def lib_cmd(name, *args):
    """The command that runs scripts/lib/<name> with the given arguments."""
    return [sys.executable, os.path.join(HERE, name), *args]
