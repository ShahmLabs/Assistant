"""Run with the speech worker venv from the project root."""
import unittest

import numpy as np

from voice.echo import subtract_echo


class EchoTest(unittest.TestCase):
    def test_reflected_playback_does_not_mask_a_quieter_command(self):
        rng = np.random.default_rng(28)
        reference = rng.normal(0, 0.1, 32000).astype('float32')
        command = np.zeros(9600, dtype='float32')
        command[2000:6800] = rng.normal(0, 0.014, 4800)
        room = reference[5000:14600] * 0.3 + reference[4859:14459] * 0.12
        cleaned = subtract_echo(room + command, reference)
        self.assertLess(np.linalg.norm(cleaned - command), 0.15 * np.linalg.norm(command))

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

    def test_quiet_playback_does_not_survive_after_louder_speech(self):
        rng = np.random.default_rng(15)
        reference = np.convolve(rng.normal(0, 0.1, 48000), np.ones(7) / 3, 'same').astype('float32')
        command = np.zeros(16000, dtype='float32')
        command[3000:10000] = rng.normal(0, 0.2, 7000)
        echo = reference[3200:19200] * 0.1
        cleaned = subtract_echo(command + echo, reference)
        self.assertLess(np.linalg.norm(cleaned[11000:]), 0.1 * np.linalg.norm(echo[11000:]))
        self.assertLess(np.linalg.norm(cleaned - command), 0.05 * np.linalg.norm(command))
        np.testing.assert_array_equal(subtract_echo(command, reference), command)
