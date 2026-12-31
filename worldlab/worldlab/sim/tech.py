"""Discoveries. `need` = the pressure that makes people look for it; `work` = difficulty.

Nothing here has a date. A discovery happens when enough curious, connected
people live with the relevant pressure -- or never.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Tech:
    key: str
    label: str
    need: str                 # crowding | disease | timber | conflict | play
    work: float
    prereq: tuple = ()
    fx: dict = field(default_factory=dict)


TECHS = [
    Tech("carpentry", "Carpentry", "timber", 1.0, (), {"build": .30}),
    Tech("ceramics", "Ceramics", "play", 1.5, (), {"sanitation": .05}),
    Tech("rafts", "Rafts", "play", 1.2, (), {"trade": .15}),
    Tech("ritual", "Shared ritual", "conflict", 1.6, (), {"peace": .20}),
    Tech("herbs", "Herbal medicine", "disease", 2.2, (), {"medicine": .12}),
    Tech("wells", "Covered wells", "disease", 3.0, ("ceramics",), {"sanitation": .15}),
    Tech("masonry", "Stone masonry", "timber", 3.5, ("carpentry",), {"density": .5, "wood_save": .30}),
    Tech("sail", "Sailing boats", "play", 4.0, ("rafts", "carpentry"), {"trade": .30}),
    Tech("tally", "Tally marks", "crowding", 3.0, ("ritual",), {"learning": .15}),
    Tech("council", "Councils", "conflict", 4.5, ("ritual",), {"peace": .25}),
    Tech("replant", "Forest replanting", "timber", 5.0, ("tally",), {"regrow": 1.2}),
    Tech("writing", "Writing", "crowding", 7.0, ("tally",), {"learning": .40, "retain": .5}),
    Tech("copper", "Copper working", "play", 7.0, ("ceramics",), {"build": .30, "war": .35}),
    Tech("law", "Written law", "conflict", 9.0, ("writing", "council"), {"peace": .30}),
    Tech("sewers", "Sewers", "disease", 11.0, ("masonry", "wells"), {"sanitation": .35, "density": .4}),
    Tech("quarantine", "Quarantine", "disease", 11.0, ("writing", "herbs"), {"quarantine": .55}),
    Tech("iron", "Iron", "timber", 12.0, ("copper",), {"build": .5, "war": .5}),
    Tech("storeys", "Multi-storey houses", "crowding", 12.0, ("masonry", "iron"), {"density": 1.0}),
    Tech("mill", "Water mills", "play", 14.0, ("iron", "writing"), {"build": .6, "wood_save": .2}),
    Tech("press", "Printing press", "play", 20.0, ("mill", "writing"), {"learning": .8, "retain": .5}),
    Tech("inoculation", "Inoculation", "disease", 26.0, ("quarantine", "press"), {"medicine": .5}),
    Tech("steam", "Steam power", "timber", 38.0, ("press", "iron"), {"build": 1.2, "trade": .5}),
]
BY_KEY = {t.key: t for t in TECHS}
