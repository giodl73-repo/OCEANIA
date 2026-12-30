"""Measure floor depth and width across the mapped Rift traces."""

from build_valleys_v1 import OFFSETS, measure
from seafloor_line_outlines import main


if __name__ == "__main__":
    main("Rift", measure=measure, offsets=OFFSETS, spacing_km=10,
         profile_limit="No section resolved an interior rift floor with at least 50 m of relief on both flanks.")
