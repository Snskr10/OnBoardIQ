import unittest


@unittest.skip("Phase 2 conditional subflows are not implemented yet.")
class TestWorkflowPhase2(unittest.TestCase):
    def test_placeholder(self) -> None:
        self.assertTrue(True)


if __name__ == "__main__":
    unittest.main()
