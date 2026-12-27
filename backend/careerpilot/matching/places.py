"""Countries, regions and Colombo's suburbs, as far as they are needed to compare places."""

import re

_ALIASES = {
    "us": "united states",
    "u s": "united states",
    "usa": "united states",
    "u s a": "united states",
    "united states of america": "united states",
    "uk": "united kingdom",
    "u k": "united kingdom",
    "great britain": "united kingdom",
    "england": "united kingdom",
    "united kingdom of great britain and northern ireland": "united kingdom",
    "uae": "united arab emirates",
    "viet nam": "vietnam",
    "korea republic of": "south korea",
    "korea": "south korea",
    "czechia": "czech republic",
    "srilanka": "sri lanka",
}
_ASIA = frozenset(
    "sri lanka,india,pakistan,bangladesh,nepal,bhutan,maldives,singapore,"
    "malaysia,indonesia,thailand,philippines,vietnam,cambodia,japan,south korea,"
    "china,hong kong,taiwan".split(",")
)
_EUROPE = frozenset(
    "united kingdom,ireland,germany,france,netherlands,belgium,luxembourg,"
    "switzerland,austria,italy,spain,portugal,sweden,norway,denmark,finland,"
    "iceland,poland,czech republic,slovakia,hungary,romania,bulgaria,greece,"
    "croatia,slovenia,serbia,estonia,latvia,lithuania,ukraine,malta,cyprus".split(",")
)
_MIDDLE_EAST_AFRICA = frozenset(
    "united arab emirates,qatar,saudi arabia,kuwait,bahrain,oman,israel,jordan,"
    "egypt,kenya,nigeria,south africa,ghana,morocco".split(",")
)
_NORTH_AMERICA = frozenset({"united states", "canada", "mexico"})
_OCEANIA = frozenset({"australia", "new zealand", "fiji"})
_KNOWN = _ASIA | _EUROPE | _MIDDLE_EAST_AFRICA | _NORTH_AMERICA | _OCEANIA
_REGIONS = {
    "asia": _ASIA,
    "south asia": frozenset({"sri lanka", "india", "pakistan", "bangladesh", "nepal", "maldives"}),
    "apac": _ASIA | _OCEANIA,
    "asia pacific": _ASIA | _OCEANIA,
    "europe": _EUROPE,
    "emea": _EUROPE | _MIDDLE_EAST_AFRICA,
    "north america": _NORTH_AMERICA,
    "oceania": _OCEANIA,
}
WORLDWIDE = frozenset({"worldwide", "anywhere", "anywhere in the world", "global"})
# Places in Colombo District, close enough to count as a Colombo job.
_NEAR_COLOMBO = frozenset(
    "colombo,port city,sri jayawardenepura kotte,kotte,nugegoda,rajagiriya,"
    "battaramulla,dehiwala,mount lavinia,maharagama,malabe,moratuwa,kollupitiya,"
    "bambalapitiya,wellawatte".split(",")
)


def country(text: str) -> str:
    words = " ".join(re.findall(r"[^\W_]+", text.casefold()))
    return _ALIASES.get(words, words)


def is_country(text: str) -> bool:
    return country(text) in _KNOWN


def region_allows(text: str, countries: set[str]) -> bool | None:
    """Whether a region such as "US Only" includes one of the countries. None means unclear."""
    region = country(text).removesuffix(" only")
    region = _ALIASES.get(region, region)
    if region in WORLDWIDE:
        return True
    if region in _KNOWN:
        return region in countries
    members = _REGIONS.get(region)
    if members is None:
        return None
    if members & countries:
        return True
    return False if countries <= _KNOWN else None


def same_area(wanted: str, city: str) -> bool:
    first, second = country(wanted), country(city)
    return first == second or {first, second} <= _NEAR_COLOMBO
