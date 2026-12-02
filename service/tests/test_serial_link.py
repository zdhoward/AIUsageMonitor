"""Exercise the serial retry loop without a device or real sleeps."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from aimon import serial_link


class SerialRetryTests(unittest.TestCase):
    def test_reopens_when_retry_is_due(self):
        for failure, retry_delay in (("open", 5), ("write", 3)):
            with self.subTest(failure=failure):
                elapsed = 0.0
                attempts = []
                port = Mock()
                port.in_waiting = 0
                port.write.side_effect = [OSError("unplugged")] if failure == "write" else None
                reopened = Mock()
                reopened.in_waiting = 0
                link = serial_link.SerialLink("COM-test", 115200, 5, lambda: {})
                link.sys = SimpleNamespace(sample=lambda: None)

                def open_port():
                    attempts.append(elapsed)
                    if len(attempts) > 1:
                        link._ser = reopened
                        return True
                    if failure == "open":
                        return False
                    link._ser = port
                    return True

                def wait(delay):
                    nonlocal elapsed
                    elapsed += delay

                link._open = open_port
                link._stop = SimpleNamespace(is_set=lambda: elapsed >= 15, wait=wait)
                with patch.object(serial_link, "serial", object()), \
                     patch.object(serial_link.time, "time", side_effect=lambda: 1000 + elapsed):
                    link.run()
                self.assertEqual(attempts, [0, retry_delay])
                reopened.write.assert_called_with(b"{}\n")
