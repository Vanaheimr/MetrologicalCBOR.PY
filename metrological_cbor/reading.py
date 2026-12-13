"""Tag 44252 model and metrological-text grammar, implemented from sections 3 and 4."""
import math
import re

from .cbor import MANTISSA_BOUND, MAX_DIGITS, MAX_EXPONENT, Tag
from .errors import ErrorCode, Rejected, require
from .registry import STANDARD_REGISTRY, UnitRegistry
from .units import DIST, PREFIX

FIELDS = ["", "magnitude", "k", "p", "dist", "ν"]
NUM = r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
SUP = str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")


def small(text):
    digits = text.lstrip("+-").lstrip("0") or "0"
    require(len(digits) <= 9, "exponent limit", ErrorCode.EXPONENT)
    return int(digits) * (-1 if text.startswith("-") else 1)


def number(text, limit=MAX_EXPONENT):
    require(re.fullmatch(NUM, text), "invalid number", ErrorCode.NUMBER)
    base, _, power = text.lower().partition("e")
    whole, _, fraction = base.lstrip("+-").partition(".")
    digits = (whole + fraction).lstrip("0") or "0"
    exp = small(power or "0") - len(fraction)
    require(abs(exp) <= limit, "decimal exponent limit", ErrorCode.EXPONENT)
    require(digits == "0" or len(digits) + max(0, exp) <= MAX_DIGITS, "mantissa limit", ErrorCode.MANTISSA)
    n = int(digits) * (-1 if text.startswith("-") else 1)
    if exp < 0:
        return Tag(4, [exp, n])
    return n * 10**exp if n else 0


def parts(value, document=False):
    if type(value) is int:
        return value, 0
    require(isinstance(value, Tag) and value.number == 4 and
            isinstance(value.value, list) and len(value.value) == 2, "expected decimal", ErrorCode.NUMBER)
    exp, n = value.value
    require(type(exp) is int and type(n) is int, "invalid decimal components", ErrorCode.NUMBER)
    require((-65536 <= exp <= 65536) if document else (-MAX_EXPONENT <= exp < 0), "invalid exponent", ErrorCode.EXPONENT)
    return n, exp


def digits(value, document=False):
    n, exp = parts(value, document)
    if exp >= 0:
        return str(n) + ("0" * exp if n else "")
    raw = str(abs(n)).zfill(1 - exp)
    return ("-" if n < 0 else "") + raw[:exp] + "." + raw[exp:]


def named(unit, registry: UnitRegistry):
    if isinstance(unit, str):
        return registry.by_symbol(unit).value
    return registry.by_id(unit).value


def canonical_unit(unit, registry: UnitRegistry):
    if not isinstance(unit, list):
        return named(unit, registry)
    require(unit, "empty product", ErrorCode.UNIT)
    factors = []
    for factor in unit:
        require(isinstance(factor, list) and len(factor) == 2, "invalid factor", ErrorCode.UNIT)
        symbol, power = factor
        if isinstance(power, list):
            require(len(power) == 2 and all(type(i) is int for i in power), "invalid rational", ErrorCode.UNIT)
            n, d = power
            require(n and d > 1 and math.gcd(n, d) == 1, "noncanonical rational", ErrorCode.UNIT)
        else:
            require(type(power) is int and power, "invalid power", ErrorCode.UNIT)
        factors.append([named(symbol, registry), power])
    require(len(factors) != 1 or factors[0][1] != 1, "redundant unit product", ErrorCode.UNIT)
    return factors


def canonical(item: Tag, *, registry: UnitRegistry = STANDARD_REGISTRY) -> Tag:
    require(isinstance(item, Tag) and item.number == 44252, "expected tag 44252", ErrorCode.READING)
    a = item.value
    require(isinstance(a, list) and 2 <= len(a) <= 4, "wrong reading arity", ErrorCode.READING)
    prefix = a[2] if len(a) >= 3 else 0
    require(type(prefix) is int and prefix in PREFIX and (len(a) != 3 or prefix), "invalid prefix", ErrorCode.PREFIX)
    checked_parts(a[0])
    if len(a) == 4:
        validate_uncertainty(a[3])
    return Tag(44252, [a[0], canonical_unit(a[1], registry), *a[2:]])


def checked_parts(value):
    n, exp = parts(value)
    require(abs(n) < MANTISSA_BOUND, "mantissa limit", ErrorCode.MANTISSA)
    return n, exp


def validate_uncertainty(item):
    fields = item if isinstance(item, dict) else {1: item}
    require(1 in fields and (not isinstance(item, dict) or len(fields) > 1),
            "invalid uncertainty", ErrorCode.UNCERTAINTY)
    for key, value in fields.items():
        require(type(key) is int and 1 <= key <= 5, "unknown statement", ErrorCode.UNCERTAINTY)
        if key == 4:
            require(type(value) is int and 1 <= value <= 5, "invalid distribution", ErrorCode.UNCERTAINTY)
            continue
        n, exp = checked_parts(value)
        require(n >= 0 if key == 1 else n > 0, "invalid uncertainty range", ErrorCode.UNCERTAINTY)
        if key == 3:
            require(n <= 10**(-exp), "invalid probability", ErrorCode.UNCERTAINTY)



def split_symbol(symbol, registry: UnitRegistry):
    identifier = registry.find_id(symbol)
    if identifier is not None:
        return identifier, 0
    for exp, token in sorted(PREFIX.items(), key=lambda pair: -len(pair[1])):
        if token and symbol.startswith(token):
            unit = registry.find_id(symbol[len(token):])
            if unit and unit not in (140, 141):
                return unit, exp
    raise Rejected("unknown symbol", ErrorCode.UNIT)


def unit_text(unit, prefix, registry: UnitRegistry):
    factors = unit if isinstance(unit, list) else [[unit, 1]]
    tokens = []
    for symbol, exponent in factors:
        token = registry.by_id(symbol).symbol
        if isinstance(exponent, list):
            token += f"^{exponent[0]}/{exponent[1]}"
        elif exponent != 1:
            token += f"^{exponent}"
        tokens.append(token)
    scale = ""
    if prefix:
        symbol, power = factors[0]
        candidate = PREFIX[prefix] + registry.by_id(symbol).symbol
        if power == 1 and symbol not in (140, 141) and split_symbol(candidate, registry) == (symbol, prefix):
            tokens[0] = candidate
        else:
            scale = f"×10^{prefix}"
    return scale + " " + "·".join(tokens)


def _is_one(value):
    n, exp = parts(value)
    return n == 10**(-exp)


def render(item: Tag, *, registry: UnitRegistry = STANDARD_REGISTRY) -> str:
    a = canonical(item, registry=registry).value
    text = digits(a[0])
    tail = ""
    if len(a) == 4:
        fields = a[3] if isinstance(a[3], dict) else {1: a[3]}
        text = f"({text} ±{digits(fields[1])})"
        for key in sorted(fields.keys() - {1}):
            v = fields[key]
            if key == 2 and _is_one(v):
                continue
            tail += f", {FIELDS[key]}=" + (DIST[v] if key == 4 else digits(v))
    return text + unit_text(a[1], a[2] if len(a) > 2 else 0, registry) + tail


def parse(text: str, *, registry: UnitRegistry = STANDARD_REGISTRY) -> Tag:
    require(isinstance(text, str), "expected reading text", ErrorCode.TEXT)
    text = text.strip().replace("μ", "µ").replace("Ω", "Ω")
    text = re.sub(r"(?<=10)([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "^" + m[1].translate(SUP), text)
    main, *statements = re.split(r"\s*,\s*", text)
    match = re.fullmatch(
        rf"(?:({NUM})|\(\s*({NUM})\s*(?:±|\+/?-)\s*({NUM})\s*\))"
        r"(?:[×*x]10\^(-?[0-9]+))?\s+(.+)", main)
    if match is None:
        raise Rejected("invalid reading syntax", ErrorCode.TEXT)
    value = number(match[1] or match[2])
    prefix = small(match[4] or "0")
    factors: list[list] = []
    for token in re.split(r"\s*[·*]\s*", match[5]):
        if registry.find_id(token) is None:
            token = re.sub(r"([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)$", lambda m: "^" + m[1].translate(SUP), token)
        symbol, caret, power = token.partition("^")
        unit, folded = split_symbol(symbol, registry)
        exponent: int | list[int] = 1
        if caret:
            require(re.fullmatch(r"-?[0-9]+(?:/[0-9]+)?", power), "invalid unit power", ErrorCode.UNIT)
            exponent = [small(x) for x in power.split("/")] if "/" in power else small(power)
        if folded:
            require(not factors and not match[4] and exponent == 1, "misplaced prefix", ErrorCode.PREFIX)
            prefix = folded
        factors.append([unit, exponent])
    unit = factors[0][0] if len(factors) == 1 and factors[0][1] == 1 else factors
    a = [value, unit]
    if prefix or match[3]:
        a.append(prefix)
    require(not statements or match[3], "missing uncertainty", ErrorCode.UNCERTAINTY)
    if match[3]:
        fields = {1: number(match[3])}
        for entry in statements:
            key, _, arg = entry.partition("=")
            key = "ν" if key == "nu" else key
            require(key in FIELDS[2:] and FIELDS.index(key) not in fields, "invalid statement", ErrorCode.UNCERTAINTY)
            if key == "dist":
                arg = "student-t" if arg == "t" else arg
                require(arg in DIST[1:], "unknown distribution", ErrorCode.UNCERTAINTY)
                fields[4] = DIST.index(arg)
            else:
                fields[FIELDS.index(key)] = number(arg)
        if 2 in fields and _is_one(fields[2]):
            del fields[2]
        a.append(fields if len(fields) > 1 else fields[1])
    return canonical(Tag(44252, a), registry=registry)
