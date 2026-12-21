"""Takeaway cues for perpendiculars, distance, and the compass."""

from __future__ import annotations

def _direction_takeaway_cue(picture, write, lang: str):
    """A small perpendicular, distance, rose, or map cue. Unknown kinds error."""
    kind = picture[0]
    if kind == "cross":
        from perp_draw import cross_cue

        return cross_cue(int(picture[1]), bool(picture[2]))
    if kind == "construct":
        from perp_draw import _cue_still, construct_picture

        return _cue_still(construct_picture(bool(picture[1]), write, 0.22))
    if kind == "constructs":
        from perp_draw import construct_pair

        return construct_pair(write, 0.22)
    if kind == "distance":
        from perp_draw import distance_cue

        return distance_cue(int(picture[1]), int(picture[2]), bool(picture[3]), write, 0.2)
    if kind == "rose":
        from compass_draw import rose_cue

        names = {
            "zh": ["北", "东", "南", "西"],
            "zh_hk": ["北", "東", "南", "西"],
        }.get(lang, ["North", "East", "South", "West"])
        return rose_cue(int(picture[1]), write, 0.2, names)
    if kind == "map":
        from compass_draw import map_cue

        reverse = bool(picture[3]) if len(picture) > 3 else False
        start = len(picture) > 4 and picture[4] == "start"
        return map_cue(int(picture[1]), int(picture[2]), write, 0.2, reverse, start)
    if kind == "face":
        from compass_draw import face_cue

        names = {
            "zh": ["北", "东", "南", "西"],
            "zh_hk": ["北", "東", "南", "西"],
        }.get(lang, ["North", "East", "South", "West"])
        return face_cue(int(picture[1]), int(picture[2]), write, 0.2, names)
    if kind == "route":
        from compass_draw import route_cue

        return route_cue(str(picture[1]), write, 0.2)
    raise ValueError(f"takeaway cue fell back to the default: {picture!r}")


