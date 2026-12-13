"""Version checks shared by experiment record readers."""


def is_version_one(value):
    """Accept integer version 1 while rejecting booleans and other types."""
    return type(value) is int and value == 1
