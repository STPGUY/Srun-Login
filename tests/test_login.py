import unittest
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from utils.base import b64encode
from utils.hash import md5
from utils.xencode import xencode


class TestUtils(unittest.TestCase):
    def test_b64encode_basic(self):
        result = b64encode("test")
        self.assertIsNotNone(result)
        self.assertTrue(isinstance(result, str))

    def test_md5_hash(self):
        result = md5("password", "token")
        self.assertEqual(len(result), 32)
        self.assertTrue(isinstance(result, str))

    def test_xencode_basic(self):
        result = xencode("test message", "testkey")
        self.assertIsNotNone(result)
        self.assertTrue(isinstance(result, str))

    def test_b64encode_empty(self):
        result = b64encode("")
        self.assertEqual(result, "")

    def test_md5_same_input(self):
        result1 = md5("same", "key")
        result2 = md5("same", "key")
        self.assertEqual(result1, result2)


if __name__ == "__main__":
    unittest.main()
