"""Identifiers in sections 3 and 4 of the tag 44252 specification."""
from enum import Enum


class _Symbol(Enum):
    _symbol: str
    _value_: int

    def __new__(cls, identifier: int, symbol: str = ""):
        member = object.__new__(cls)
        member._value_ = identifier
        member._symbol = symbol
        return member

    @property
    def symbol(self) -> str:
        return self._symbol


class Unit(_Symbol):
    One = 1, "1"
    WattHour = 2, "Wh"
    Watt = 3, "W"
    Ampere = 4, "A"
    Volt = 5, "V"
    Percent = 6, "%"
    Celsius = 7, "°C"
    Second = 8, "s"
    Hertz = 9, "Hz"
    VoltAmpereReactive = 10, "var"
    VoltAmpere = 11, "VA"
    AmpereHour = 12, "Ah"
    VoltAmpereReactiveHour = 13, "varh"
    Ohm = 14, "Ω"
    Meter = 15, "m"
    Gram = 16, "g"
    Kelvin = 17, "K"
    Hour = 18, "h"
    Minute = 19, "min"
    Joule = 20, "J"
    Pascal = 21, "Pa"
    BitPerSecond = 22, "bit/s"
    Siemens = 23, "S"
    Mole = 24, "mol"
    Candela = 25, "cd"
    Newton = 26, "N"
    Coulomb = 27, "C"
    Farad = 28, "F"
    Weber = 29, "Wb"
    Tesla = 30, "T"
    Henry = 31, "H"
    Lumen = 32, "lm"
    Lux = 33, "lx"
    Becquerel = 34, "Bq"
    Gray = 35, "Gy"
    Sievert = 36, "Sv"
    Katal = 37, "kat"
    Radian = 38, "rad"
    Steradian = 39, "sr"
    Day = 60, "d"
    Degree = 61, "°"
    Litre = 62, "l"
    Tonne = 63, "t"
    Permille = 64, "‰"
    PartsPerMillion = 65, "ppm"
    Bit = 120, "bit"
    Byte = 121, "B"
    BytePerSecond = 122, "B/s"
    SquareMeter = 140, "m²"
    CubicMeter = 141, "m³"


class Prefix(_Symbol):
    Quecto = -30, "q"
    Ronto = -27, "r"
    Yocto = -24, "y"
    Zepto = -21, "z"
    Atto = -18, "a"
    Femto = -15, "f"
    Pico = -12, "p"
    Nano = -9, "n"
    Micro = -6, "µ"
    Milli = -3, "m"
    Centi = -2, "c"
    Deci = -1, "d"
    None_ = 0, ""
    Deca = 1, "da"
    Hecto = 2, "h"
    Kilo = 3, "k"
    Mega = 6, "M"
    Giga = 9, "G"
    Tera = 12, "T"
    Peta = 15, "P"
    Exa = 18, "E"
    Zetta = 21, "Z"
    Yotta = 24, "Y"
    Ronna = 27, "R"
    Quetta = 30, "Q"


class Distribution(Enum):
    Normal = 1
    Rectangular = 2
    Triangular = 3
    UShaped = 4
    StudentT = 5


SYMBOLS = {unit.value: unit.symbol for unit in Unit}
IDS = {v: k for k, v in SYMBOLS.items()}
IDS.update(Metre=15, Ohm=14, Cel=7, deg=61, L=62, Liter=62, one=1, bps=22, m2=140, m3=141)
IDS["/"] = 1
PREFIX = {prefix.value: prefix.symbol for prefix in Prefix}
DIST = ["", "normal", "rectangular", "triangular", "u-shaped", "student-t"]
