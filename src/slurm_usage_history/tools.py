import functools
import logging
import re
import time
from collections.abc import Callable
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")  # For generic function typing


def timeit(func: Callable[..., T]) -> Callable[..., T]:
    """Decorator to measure execution time of a function."""

    @functools.wraps(func)
    def wrapper_timeit(*args: Any, **kwargs: Any) -> T:
        start_time = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed_time = time.perf_counter() - start_time
        logger.debug(f"Function '{func.__name__}' executed in {elapsed_time:.4f} seconds")
        return result

    return wrapper_timeit


def unpack_nodelist_string(nodelist_str: str | None) -> list[str]:
    """
    Unpacks a GPU string into a list of individual components.
    Handles ranges (e.g., gpu[08-09,11,14]) and single items (e.g., gpu16).
    Also handles malformed strings like "gpu[30" or "14-15]" by cleaning them.

    Args:
        nodelist_str: String containing node list information

    Returns:
        List of individual node names
    """
    if not nodelist_str or nodelist_str == "None assigned":
        return []

    # Clean up obviously malformed strings first
    # If it starts with just digits and brackets, it's incomplete - skip it
    if re.match(r"^[\d\[\]\-,]+$", nodelist_str.strip()):
        return []

    # Initialize a list to collect unpacked values
    unpacked_list: list[str] = []

    # Match patterns for ranges and list items
    range_pattern = re.compile(r"(\d+)-(\d+)")
    list_pattern = re.compile(r"(\w+)\[(.*?)\]")
    # Pattern for incomplete bracket notation like "gpu[30" without closing bracket
    incomplete_pattern = re.compile(r"(\w+)\[(\d+)$")

    # Check for incomplete bracket notation (e.g., "gpu[30")
    incomplete_match = incomplete_pattern.search(nodelist_str)
    if incomplete_match:
        base, num_str = incomplete_match.groups()
        # Detect padding from the number
        padding = len(num_str) if num_str and num_str[0] == "0" and len(num_str) > 1 else 0
        num = int(num_str)
        if padding:
            unpacked_list.append(f"{base}{num:0{padding}d}")
        else:
            unpacked_list.append(f"{base}{num}")
        return unpacked_list

    # Check for list patterns (e.g., gpu[08-09,11,14])
    list_match = list_pattern.search(nodelist_str)
    if list_match:
        base, range_str = list_match.groups()
        ranges = range_str.split(",")
        for r in ranges:
            if "-" in r:
                start_str, end_str = r.split("-")
                # Detect padding from the first number in the range
                padding = len(start_str) if start_str and start_str[0] == "0" and len(start_str) > 1 else 0
                start, end = int(start_str), int(end_str)
                for num in range(start, end + 1):
                    if padding:
                        unpacked_list.append(f"{base}{num:0{padding}d}")
                    else:
                        unpacked_list.append(f"{base}{num}")
            else:
                # Single items - detect padding
                try:
                    padding = len(r) if r and r[0] == "0" and len(r) > 1 else 0
                    num = int(r)
                    if padding:
                        unpacked_list.append(f"{base}{num:0{padding}d}")
                    else:
                        unpacked_list.append(f"{base}{num}")
                except ValueError:
                    # If it's not a number, append as is
                    unpacked_list.append(f"{base}{r}")
    else:
        # If no list pattern, check if there are single items or other cases
        parts = nodelist_str.split(",")
        for part in parts:
            # Check for ranges in single items (e.g., gpu[01-03])
            range_match = range_pattern.search(part)
            if range_match and "[" in part:
                base, _ = part.split("[")
                start_str, end_str = range_match.groups()
                # Detect padding from the first number
                padding = len(start_str) if start_str and start_str[0] == "0" and len(start_str) > 1 else 0
                start, end = int(start_str), int(end_str)
                for num in range(start, end + 1):
                    if padding:
                        unpacked_list.append(f"{base}{num:0{padding}d}")
                    else:
                        unpacked_list.append(f"{base}{num}")
            else:
                # Handle regular items (just strip brackets if any)
                clean_part = part.strip().rstrip("]").lstrip("[")
                if clean_part:
                    unpacked_list.append(clean_part)

    # Ensure no invalid items like trailing ']'
    return [item.strip("]") for item in unpacked_list]
