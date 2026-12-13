"""CSV writers shared by experiment reporting tools."""

import csv


def dict_writer(output, fields):
    """Write a header and return a writer with stable Unix line endings."""
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    return writer
