"""Run independent, explicitly selected test cases on separate Python interpreters."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import os
import sys
import unittest


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


class _Completion(unittest.TestResult):
    """Require the actual success callback, even for custom TestCase.run methods."""

    def __init__(self):
        super().__init__()
        self.passed = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test.id())


def run_case(name):
    """Use normal unittest fixtures, cleanups, subtests and the original assertions."""
    selected = unittest.defaultTestLoader.loadTestsFromName(name)
    if [case.id() for case in cases(selected)] != [name]:
        raise RuntimeError(f"Child selection differs for {name}")
    result = _Completion()
    selected.run(result)
    if result.errors:
        raise RuntimeError("\n".join(trace for _, trace in result.errors))
    if result.failures:
        raise AssertionError("\n".join(trace for _, trace in result.failures))
    if (result.testsRun != 1 or result.passed != [name] or not result.wasSuccessful() or result.skipped
            or result.expectedFailures or result.unexpectedSuccesses):
        raise RuntimeError(f"Expected one completed, passing test for {name}")
    return name


class IndependentCases(unittest.TestSuite):
    """Preserve the caller's discovery, selection and test IDs. No retries."""

    def run(self, result, debug=False):
        if result.shouldStop:
            return result
        if debug or result.failfast:
            return super().run(result, debug)
        tests = list(cases(self))
        if len(tests) != self.countTestCases() or len({test.id() for test in tests}) != len(tests):
            raise RuntimeError("Independent test discovery was incomplete or ambiguous")
        if not tests:  # A discovery filter can legitimately exclude every case here.
            return result
        with ProcessPoolExecutor(max_workers=min(4, len(tests)), mp_context=get_context("spawn")) as pool:
            jobs = [(test, pool.submit(run_case, test.id())) for test in tests]
            for test, job in jobs:
                result.startTest(test)
                try:
                    if job.result() != test.id():
                        raise RuntimeError(f"Worker did not confirm {test.id()}")
                except AssertionError:
                    result.addFailure(test, sys.exc_info())
                except Exception:
                    result.addError(test, sys.exc_info())
                else:
                    result.addSuccess(test)
                finally:
                    result.stopTest(test)
        return result


def load_tests(loader, suite, pattern):
    """unittest discovery hook. Named tests and regular installations stay serial."""
    if not pattern or os.environ.get("AXIOM_TEST_INDEPENDENT_CASES") != "1":
        return suite
    return IndependentCases(suite)
