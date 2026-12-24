"""For the tests: a folder of its own for one test, gone when the test is over. Its name has Chinese and a space, as on the PCs of taskers"""

from pathlib import Path
import tempfile


def fresh(test, prefix='工具 '):
    holder = tempfile.TemporaryDirectory(prefix=prefix)
    test.addCleanup(holder.cleanup)
    return Path(holder.name)
