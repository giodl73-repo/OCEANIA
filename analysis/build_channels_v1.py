"""Apply the sea-channel floor and grade survey to the exact Channel term."""

from build_sea_channels_v1 import OFFSETS, PROFILE_LIMIT, add_grades, measure
from seafloor_line_outlines import main


if __name__ == "__main__":
    main("Channel", measure=measure, offsets=OFFSETS, spacing_km=10, profile_limit=PROFILE_LIMIT, annotate_part=add_grades)
