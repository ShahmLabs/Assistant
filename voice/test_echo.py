"""Run with the speech worker venv from the project root."""
import unittest

import numpy as np

from voice.echo import subtract_echo


class EchoTest(unittest.TestCase):
    def test_delayed_filtered_playback_with_overlapping_command(self):
        rng = np.random.default_rng(7)
        reference = rng.normal(0, 0.1, 48000).astype('float32')
        command = np.zeros(16000, dtype='float32')
        command[4500:8500] = rng.normal(0, 0.08, 4000)
        echo = np.convolve(reference[7351:23351], [0.3, 0.7, -0.1], 'same').astype('float32')
        for gain in (0.25, 1, 2):
            cleaned = subtract_echo(command + gain * echo, reference)
            self.assertLess(np.linalg.norm(cleaned - command), np.linalg.norm(command) * 0.1)
        self.assertFalse(subtract_echo(echo, reference).any())
        np.testing.assert_array_equal(subtract_echo(command, reference), command)
