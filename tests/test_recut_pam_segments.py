# SPDX-License-Identifier: AGPL-3.0-only
"""scripts.recut_pam_segments_from_archive: a clip is replaced only when the audio is the same."""
import numpy as np
import soundfile as sf

from app.pam import audio_cut
from scripts.recut_pam_segments_from_archive import same_audio

RATE = 8000


def test_same_audio_compares_from_the_detection_on(tmp_path):
    x = np.random.default_rng(1).integers(-9000, 9000, 40 * RATE).astype('int16')
    src, old, new, other = (str(tmp_path / n) for n in ('src.wav', 'old.flac', 'new.flac', 'other.flac'))
    sf.write(src, x, RATE)
    for start in (0, 1.5, 20, 34):                         # start, near the start, middle, near the end
        begin, seconds, window = audio_cut.clip_window(start)
        audio_cut.cut_flac(src, start, 9, old)             # how clips were cut until 2026-12-26
        audio_cut.cut_flac(src, begin, seconds, new)
        audio_cut.cut_flac(src, begin + 0.5, seconds, other)
        assert same_audio(old, new, window) == 'exact'
        assert same_audio(old, other, window) == ''
        audio_cut.cut_flac(src, start, 3, old)             # a bare 3 s clip, as cut by hand
        assert same_audio(old, new, window) == 'exact'
        y, _ = sf.read(old, dtype='int16')
        sf.write(old, y + 1, RATE)                         # a browser's rounding
        assert same_audio(old, new, window) == 'close'
