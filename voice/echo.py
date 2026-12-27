"""Remove a delayed copy of recent synthesized speech from a stop candidate."""
import numpy as np


def subtract_echo(samples, reference):
    if len(reference) < 1600 or len(samples) < 1600 or not samples.any():
        return samples
    # Locate the speaker signal despite buffering between the PC and phone.
    size = 1 << (len(reference) + len(samples) - 2).bit_length()
    cross = np.fft.rfft(reference, size) * np.fft.rfft(samples, size).conj()
    delay = int(np.argmax(np.abs(np.fft.irfft(cross / np.sqrt(abs(cross) + 1e-8), size))))
    if delay >= len(reference):
        delay -= size
    lo, hi = max(0, -delay), min(len(samples), len(reference) - delay)
    if hi - lo < 1600:
        return samples
    # Fit a short acoustic filter around the peak. Ignore weak coincidences.
    aligned = reference[delay + lo:delay + hi]
    taps = np.lib.stride_tricks.sliding_window_view(np.pad(aligned, 16), 33).copy()
    target = samples[lo:hi]

    def fit(x, y):
        gram = x.T @ x
        gram.flat[::len(gram) + 1] += 0.001 * gram[0, 0] + 1e-8
        return target - taps @ np.linalg.solve(gram, x.T @ y)

    residual = fit(taps, target)
    # A room reflection may be outside the direct path's 1 ms filter.
    # Fit both paths together only when the residual still matches playback.
    if len(target) >= 3200:
        corr = np.correlate(np.pad(aligned, 320), residual, 'valid')
        peak = int(np.argmax(np.abs(corr)))
        if abs(peak-320)>16 and abs(corr[peak]) > 0.12 * np.linalg.norm(aligned) * np.linalg.norm(residual):
            start = delay + lo + peak - 324
            end = start + len(target) + 8
            shifted = np.pad(reference[max(0,start):end], (max(0,-start), max(0,end-len(reference))))
            taps = np.column_stack((taps, np.lib.stride_tricks.sliding_window_view(shifted, 9)))
            residual = fit(taps, target)
    # A loud command biases the fit. Refine it using 10 ms frames dominated by playback.
    starts = np.arange(0, len(target), 160)
    energy = np.add.reduceat(target ** 2, starts)
    matched = np.add.reduceat(residual ** 2, starts) < 0.5 * energy
    if matched.sum() >= 8 and not matched.all():
        keep = np.repeat(matched, 160)[:len(target)]
        residual = fit(taps[keep], target[keep])
    removed = (target @ target) - (residual @ residual)
    quiet = np.add.reduceat(residual ** 2, starts) < 0.05 * energy
    if removed <= max(0.02, 100 / len(target)) * (samples @ samples) and quiet.sum() < 8:
        return samples
    # Recognition can amplify even a faint residual into the original word.
    residual[np.repeat(quiet, 160)[:len(target)]] = 0
    cleaned = samples.copy()
    cleaned[lo:hi] = residual
    return cleaned
