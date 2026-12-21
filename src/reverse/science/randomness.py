"""Independent local generators for reproducible experiments."""

from numpy.random import PCG64, Generator, SeedSequence


def generator(seed: int, stream: int) -> Generator:
    """Return a fresh PCG64 generator for a nonnegative seed and uint32 stream ID."""
    if type(seed) is not int or type(stream) is not int:
        raise TypeError("seed and stream must be integers")
    if seed < 0 or not 0 <= stream < 2**32:
        raise ValueError("invalid seed or stream")
    return Generator(PCG64(SeedSequence(seed, spawn_key=(stream,))))
