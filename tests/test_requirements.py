"""The packages are the ones that were tested: requirements.txt with everything it brings in stands in requirements-constraints.txt, exactly."""
import re
import sys
import unittest
from fnmatch import fnmatchcase
from importlib import metadata
from pathlib import Path

import clean_env  # noqa: F401  (first of the project's own)

from pip._vendor.packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def rows(name: str) -> list[str]:
    return [x for x in (ROOT / name).read_text(encoding="utf-8").splitlines() if x and not x.startswith("#")]


class Requirements(unittest.TestCase):
    def test_every_package_is_the_tested_one(self):
        first, *wanted = rows("requirements.txt")
        self.assertEqual(first, "-c requirements-constraints.txt")
        fixed = {}
        for x in map(Requirement, rows("requirements-constraints.txt")):
            self.assertRegex(str(x.specifier), r"^==[0-9][0-9a-z.]*$", x.name)                  # one version, no range
            if x.marker is None or x.marker.evaluate():
                self.assertNotIn(key(x.name), fixed)
                fixed[key(x.name)] = str(x.specifier)[2:]
        todo, seen, brought = [Requirement(x) for x in wanted], set(), {}
        while todo:                                                                             # what they need, and what that needs
            x = todo.pop()
            if (key(x.name), frozenset(x.extras)) in seen:
                continue
            seen.add((key(x.name), frozenset(x.extras)))
            here = metadata.distribution(x.name)
            brought[key(x.name)] = here.version
            for y in map(Requirement, here.requires or []):
                if y.marker is None or any(y.marker.evaluate({"extra": e}) for e in x.extras or {""}) or y.marker.evaluate({"extra": ""}):
                    todo.append(y)
        self.assertEqual(brought, fixed)

    def test_a_new_version_alone_starts_the_smoke_test(self):
        """smoke.yml listens to requirements*.txt: under a name outside it a change of versions would reach main untried."""
        on = (ROOT / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8").split("permissions:")[0]
        heard = re.findall(r'^ +- "(.+)"$', on, re.M)
        self.assertTrue(any(fnmatchcase("requirements-constraints.txt", x) for x in heard), heard)


if __name__ == "__main__":
    unittest.main()
