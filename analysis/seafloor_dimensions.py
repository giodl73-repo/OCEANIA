"""Read the numeric evidence in the pinned GEBCO Dimension field, retaining its scope and units."""

import re


NUMBER = r"\d+(?:\.\d+)?"
UNIT = r"km²|km³|M²|km|nm|nautical miles|miles|degrees|[mM]"
QUANTITY = re.compile(
    rf"(?<!\w)(?P<first>{NUMBER})\s*(?:(?P<from_unit>{UNIT})?\s*(?:to |-)(?P<last>{NUMBER})\s*)?"
    rf"(?P<unit>{UNIT})(?!\w)"
)
APPROX = re.compile(r"^(?:about |approx\. |approximately |~\s*)", re.I)


def number(text):
    return float(text) if "." in text else int(text)


def dimension_facts(source):
    """Assign roles only to reviewed sentence forms. An unlabelled pair retains source order."""
    if not source:
        return []
    text = " ".join(source.split()).rstrip(".").replace("×", "x").replace(" X ", " x ")
    text = re.sub(r"(?<=\d)[, ](?=\d{3}(?:\D|$))", "", text)
    text = text.replace("km2", "km²").replace("km3", "km³")
    # A single trailing unit can apply to both axes, as in 70 x 40 km.
    text = re.sub(rf"^({NUMBER}) x ({NUMBER}) (km|M)$", r"\1 \3 x \2 \3", text)
    text, approximate = APPROX.subn("", text)
    quantities = []

    def read(match):
        unit = match["unit"]
        if match["from_unit"] and match["from_unit"] != unit:
            raise ValueError(f"Mixed units in one dimension range: {source}")
        value = {"unit": unit, "value": number(match["first"])}
        if unit in {"M", "M²", "nm", "miles"}:
            value["unit_unclear"] = True
        if match["last"]:
            value["range_to"] = number(match["last"])
        if approximate:
            value["qualifier"] = "approximate"
        quantities.append(value)
        return "#"

    form = QUANTITY.sub(read, text).lower()

    def assign(*fields):
        for item, definition in zip(quantities, fields, strict=True):
            kind, _, scope = definition.partition("/")
            item["kind"] = kind
            if scope:
                item["scope"] = scope
        return quantities

    def axes(*scopes):
        return assign(*(f"axis_{i}/{scope}" for scope in scopes for i in (1, 2)))

    if form == "#":
        return assign("area" if quantities[0]["unit"].endswith("²") else "extent")
    if form in ("# x #", "asymmetrical cone; # x #", "# x #, rectangular shape",
                "# x #, with a round shape", "# x #, with a distorted oval shape",
                "# x #, with a dolphin shape and 2 peaks", "# x #, with a dome shape"):
        return axes("")
    if form in ("# long", "# in length", '# long, "z" shaped', "# long, showing a zig-zag alignment"):
        return assign("length")
    if form in ("# long and # wide", "# long x # wide", "the entire mountain is # long and # wide"):
        return assign("length", "width")
    if form in ("# wide and # long", "# width x # long", "# wide x # long"):
        return assign("width", "length")
    if form in ("# in diameter", "diameter of #"):
        return assign("diameter")
    if form in ("base diameter: #", "# in diameter at its base", "base of about # in diameter"):
        if "about" in form:
            quantities[0]["qualifier"] = "approximate"
        return assign("diameter/base")
    if form in ("# and # long", "# and # in length"):
        return assign("area", "length")
    if form in ("# x # (base)", "# x # (base), with a conical shape and a flat top"):
        return axes("base")
    if form in ("# x # (at the # isobath)", "# x # at the # isobath",
                "# x # (demarcated by the # isobath)", "# x # (within the # depth contour)",
                "# x # (within the depth contour of #)"):
        return assign("axis_1/depth contour", "axis_2/depth contour", "contour_depth")
    if form == "# x # (of the flat summit)":
        return axes("summit")
    if form == "# x #; # x #; # x #; and # x #":
        return axes("part 1", "part 2", "part 3", "part 4")
    if form == "# x # and # x #":
        return axes("part 1", "part 2")
    if form == "# x # (1st smt) and # x # (2nd smt)":
        return axes("seamount 1", "seamount 2")
    if form == "# x # (north) and # x # (south)":
        return axes("north", "south")
    if form == "# x # (base); # x # (top)":
        return axes("base", "top")

    # Uncommon forms keep each value with its stated part, direction or bound.
    fields = {
        "area of #": ("area",),
        "# (summit)": ("area/summit",),
        "# x #; #": ("axis_1", "axis_2", "area"),
        "# for a perimeter of #": ("area", "perimeter"),
        "# long and # wide; # for a perimeter of #": ("length", "width", "area", "perimeter"),
        "# long; # wide; and # deep on average": ("length", "width", "average_depth"),
        "diameter at the base of #, # and #, respectively": ("diameter/base 1", "diameter/base 2", "diameter/base 3"),
        "1st caldera: #; 2nd caldera: #; 3rd caldera: #": ("area/caldera 1", "area/caldera 2", "area/caldera 3"),
        "up to # width x # long": ("width", "length"),
        "# x #; steepness: #; dome-shaped": ("axis_1", "axis_2", "steepness"),
        "#; steepness: #; steep slope": ("extent", "steepness"),
        "the canyon meanders and extends for ~# in the wnw-ese direction": ("extent/WNW–ESE",),
        "# (north/south)": ("extent/N–S",),
        "extends # north-south": ("extent/N–S",),
        "# long in north-south direction and # wide": ("length/N–S", "width"),
        "# long with a floor width of #": ("length", "width/floor"),
        "# long and # wide, with an elongated shape and e-w orientation": ("length/E–W", "width"),
        "feature extending some # from the moroccan coast": ("extent/from Moroccan coast",),
        "the largest elevation is about # in the n-s direction and # in the e-w direction":
            ("extent/largest elevation N–S", "extent/largest elevation E–W"),
        "# from the south to the north, and about # from east to west": ("extent/N–S", "extent/E–W"),
        "at least # long and up to # wide, with levees # deep": ("length", "width", "depth/levees"),
        "# in wnw-ese direction": ("extent/WNW–ESE",),
        "# in the sw-ne direction, and # in the se-nw direction": ("extent/SW–NE", "extent/SE–NW"),
        "# long and # wide (at widest)": ("length", "width/widest"),
        "# long, from # wide and from # height": ("length", "width", "height"),
        "width up to #": ("width",),
        "maximum axis of #": ("maximum_axis",),
        "#; #; ~ # diameter at base": ("volume", "area", "diameter/base"),
        "# ew at widest and # ns": ("extent/widest E–W", "extent/N–S"),
        "the trough varies in width from #": ("width",),
        "the flat summit has diameter of nearly #": ("diameter/flat summit",),
        "# long and # large": ("length", "extent"),
        "diameter of about # in the e-w direction, and # in the n-s direction": ("diameter/E–W", "diameter/N–S"),
    }
    if form.endswith("extending through # of latitude and # of longitude"):
        return assign("latitude_span", "longitude_span")
    if form not in fields:
        raise ValueError(f"Unreviewed GEBCO dimension wording: {source!r} ({form})")
    if form.startswith("at least "):
        quantities[0]["qualifier"], quantities[1]["qualifier"] = "at least", "up to"
    elif "up to" in form:
        quantities[0]["qualifier"] = "up to"
    elif "~ #" in form:
        quantities[-1]["qualifier"] = "approximate"
    elif any(word in form for word in ("about", "nearly", "~#", "some #")):
        for quantity in quantities:
            quantity["qualifier"] = "approximate"
    return assign(*fields[form])


def reported_facts(item):
    """Keep the published depths and relief independent, even when the arithmetic differs."""
    low, high, relief = (item.get(field) for field in ("minDepth", "maxDepth", "totalRelief"))
    result = {"min_depth_m": low, "max_depth_m": high, "relief_m": relief, "dimensions": item.get("dimension")}
    if result["dimensions"]:
        result["sizes"] = dimension_facts(result["dimensions"])
    if low is not None and high is not None and low > high:
        result["depth_check"] = "reversed_depths"
    elif None not in (low, high, relief):
        result["depth_check"] = "equal" if high - low == relief else "different_relief"
    return result
