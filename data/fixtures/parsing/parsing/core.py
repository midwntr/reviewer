from __future__ import annotations


def parse_duration(text: str) -> int:
    if not text:
        raise ValueError("empty duration")
    total = 0
    number = ""
    for char in text:
        if char.isdigit():
            number += char
        elif char in "hm":
            if not number:
                raise ValueError(f"missing number before {char}")
            value = int(number)
            total += value * 60 if char == "h" else value
            number = ""
        else:
            raise ValueError(f"unexpected character {char}")
    if number:
        raise ValueError("trailing number")
    return total


def parse_kv(text: str, sep: str = "=") -> dict[str, str]:
    result: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if sep not in line:
            raise ValueError(f"missing separator in {line!r}")
        key, value = line.split(sep, 1)
        result[key.strip()] = value.strip()
    return result


def merge_config(*configs: dict) -> dict:
    merged: dict = {}
    for config in configs:
        for key, value in config.items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key] = merge_config(merged[key], value)
            else:
                merged[key] = value
    return merged


def flatten(config: dict, prefix: str = "") -> dict[str, object]:
    flat: dict[str, object] = {}
    for key, value in config.items():
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict) and value:
            flat.update(flatten(value, name))
        else:
            flat[name] = value
    return flat


def parse_port(text: str) -> int:
    port = int(text)
    if port < 1 or port > 65535:
        raise ValueError("port out of range")
    return port


def clamp(value: int, low: int, high: int) -> int:
    if low > high:
        raise ValueError("low must not exceed high")
    if value < low:
        return low
    if value > high:
        return high
    return value


def parse_bool(text: str) -> bool:
    lowered = text.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"not a boolean: {text!r}")


def format_duration(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60}m"


def normalize_key(key: str) -> str:
    return key.strip().lower().replace(" ", "_")


def describe(config: dict) -> str:
    return "&".join(f"{key}={value}" for key, value in sorted(config.items()))
