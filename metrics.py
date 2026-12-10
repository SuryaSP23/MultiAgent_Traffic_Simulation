"""Write a structured record for each simulation observation."""

import json


def record(stream, **event):
    stream.write(json.dumps(event, allow_nan=False) + "\n")
