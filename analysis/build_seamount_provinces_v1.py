"""Map regional relief and separate highs in named seamount provinces."""

from build_basins_v1 import main
from build_hill_groups_v1 import describe_hill_group


def describe_province(feature, plan, native):
    spacing = plan["spacing_km"]
    return describe_hill_group(feature, plan, native, radius_km=max(10, 3 * spacing),
                               core_km=max(3, 1.2 * spacing), min_relief_m=500,
                               min_spacing_km=max(10, 2 * spacing), relief_ceilings_m=(250, 500, 1000))


if __name__ == "__main__":
    main("Seamount Province", slug="seamount-province", summarize=describe_province)
