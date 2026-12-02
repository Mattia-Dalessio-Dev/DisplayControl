"""Pure translations between Mutter and portable display values."""

TRANSFORMS = {
    0: (0, "none"),
    1: (270, "none"),
    2: (180, "none"),
    3: (90, "none"),
    4: (0, "horizontal"),
    5: (270, "horizontal"),
    6: (180, "horizontal"),
    7: (90, "horizontal"),
}

LAYOUT_MODES = {
    1: "logical",
    2: "physical",
}

COLOR_MODES = {
    0: "default",
    1: "bt2100",
    2: "sdr-native",
}

RGB_RANGES = {
    1: "auto",
    2: "full",
    3: "limited",
}


def decode_transform(value):
    rotation, reflection = TRANSFORMS[value]
    return {
        "rotation_degrees": rotation,
        "reflection": reflection,
    }


def encode_transform(rotation, reflection):
    if reflection == "vertical":
        rotation = (rotation + 180) % 360
        reflection = "horizontal"

    for native, portable in TRANSFORMS.items():
        if portable == (rotation, reflection):
            return native

    raise ValueError(
        f"Unsupported Mutter transformation: "
        f"{rotation} degrees, {reflection}"
    )


# Native writable properties whose observed names differ.
OBSERVED_PROPERTY_MAP = {
    "underscanning": "is-underscanning",
}
