"""Command-line entry point for traffic controller experiments."""

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

from simulation import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="SUMO .sumocfg path")
    parser.add_argument("--controller", choices=["fixed", "rule", "openai"], default="fixed")
    parser.add_argument("--output", type=Path, required=True, help="New directory for run results")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end", type=int, default=1200, help="End time in simulated seconds")
    parser.add_argument("--interval", type=int, default=5, help="Observation log interval in seconds")
    parser.add_argument("--distance", type=int, default=100, help="Priority request distance in metres")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--delay", type=int, help="SUMO-GUI delay in milliseconds per step")
    options = parser.parse_args()
    if options.delay is not None and (not options.gui or options.delay < 0):
        parser.error("--delay requires --gui and a non-negative number of milliseconds.")
    options.config = options.config.resolve()
    if not options.config.is_file():
        parser.error(f"Config file not found: {options.config}")
    if min(options.end, options.interval, options.distance) < 1:
        parser.error("End time, interval and request distance must be positive.")
    if options.seed < 0:
        parser.error("Seed must be non-negative.")

    model = None
    if options.controller == "openai":
        load_dotenv(Path(__file__).with_name(".env"))
        model_name = os.getenv("OPENAI_MODEL")
        if not os.getenv("OPENAI_API_KEY") or not model_name:
            parser.error("Set OPENAI_API_KEY and OPENAI_MODEL in the repo's .env.")
        model = ChatOpenAI(model=model_name, timeout=15, max_retries=0)

    output = options.output.resolve()
    try:
        output.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f"Choose a new output directory: {output}")
    run(options, output, model)
    print(f"Results written to {output}")


if __name__ == "__main__":
    main()
