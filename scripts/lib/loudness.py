"""How loud a recording is from one moment to the next, the way an ear weighs it, and where it has gaps."""

import array
import math
import wave

RATE = 48_000
STEP = 480  # Samples in 10 ms.
SILENT = -120.0

# The two filters of ITU-R BS.1770 at 48,000 Hz. The first lifts what is high by 4 dB, as a head does, and the second
# takes away what is so low that it hardly counts. Without them a rumble would fill every gap on paper and none for an ear.
SHELF = (1.53512485958697, -2.69169618940638, 1.19839281085285, -1.69065929318241, 0.73248077421585)
LOW_CUT = (1.0, -2.0, 1.0, -1.99004745483398, 0.99007225036621)


def read(path):
    """The samples of both sides, one after the other, as numbers from -1 to 1."""
    with wave.open(path) as file:
        if (file.getnchannels(), file.getsampwidth(), file.getframerate()) != (2, 2, RATE):
            raise ValueError(f"{path}: a stereo WAV file with 16 bits and {RATE} Hz is needed")
        samples = array.array("h", file.readframes(file.getnframes()))
    return [[s / 32768 for s in samples[side::2]] for side in (0, 1)]


def filtered(samples, by):
    b0, b1, b2, a1, a2 = by
    x1 = x2 = y1 = y2 = 0.0
    out = []
    keep = out.append
    for x in samples:
        y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, x, y1, y
        keep(y)
    return out


def powers(sides, weighted=True):
    """The mean square of each 10 ms, both sides added up."""
    total = [0.0] * (len(sides[0]) // STEP)
    for side in sides:
        if weighted:
            side = filtered(filtered(side, SHELF), LOW_CUT)
        for i in range(len(total)):
            part = side[i * STEP:(i + 1) * STEP]
            total[i] += math.sumprod(part, part) / STEP
    return total


def db(power):
    return 10 * math.log10(power) if power > 1e-12 else SILENT


def gaps(power, first, last, short=5, long=50, deep=12.0):
    """Where `short` steps are more than `deep` dB quieter than the `long` steps around them, from step `first` to `last`.
    Gives the step where each such stretch begins, how many steps it takes and how deep it is at most."""
    ahead = [0.0]
    for p in power:
        ahead.append(ahead[-1] + p)

    def mean(start, end):
        start, end = max(0, start), min(len(power), end)
        return (ahead[end] - ahead[start]) / max(1, end - start)

    found = []
    for i in range(first, last - short + 1):
        middle = i + short // 2
        deeper = db(mean(middle - long // 2, middle + long // 2)) - db(mean(i, i + short))
        if deeper <= deep:
            continue
        if found and i <= found[-1][0] + found[-1][1]:
            begin, _, most = found[-1]
            found[-1] = (begin, i + short - begin, max(most, deeper))
        else:
            found.append((i, short, deeper))
    return found
