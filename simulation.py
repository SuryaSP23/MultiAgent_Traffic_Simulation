"""Run one SUMO simulation with a selected traffic controller."""

from collections import defaultdict

import traci
from openai import OpenAIError

from agent import build_signal_graph, build_vehicle_graph
from metrics import record
from preemption import Preemption
from traci_service import observe_signals


def run(options, output, model=None):
    command = [
        "sumo-gui" if options.gui else "sumo",
        "-c", str(options.config),
        "--seed", str(options.seed),
        "--no-step-log", "true",
        "--tripinfo-output", str(output / "trips.xml"),
        "--tripinfo-output.write-unfinished", "true",
    ]
    if options.gui:
        command.append("--start")
        if options.delay is not None:
            command.extend(["--delay", str(options.delay)])

    vehicle_graph = build_vehicle_graph()
    signal_graph = build_signal_graph(model)
    traci.start(command)
    connection = traci.getConnection("default")
    try:
        with (output / "events.jsonl").open("w", encoding="utf-8", buffering=1) as events:
            record(events, event="run", controller=options.controller,
                   config=str(options.config), seed=options.seed, end=options.end,
                   interval=options.interval, distance=options.distance,
                   model=getattr(model, "model_name", None),
                   sumo=connection.getVersion())
            next_decision = connection.simulation.getTime()
            priorities = {}
            signal_ids = set(connection.trafficlight.getIDList())
            completed = 0
            while (connection.simulation.getTime() < options.end
                   and connection.simulation.getMinExpectedNumber() > 0):
                connection.simulationStep()
                completed += connection.simulation.getArrivedNumber()
                now = connection.simulation.getTime()
                vehicles = set(connection.vehicle.getIDList())
                for signal, priority in list(priorities.items()):
                    previous = priority.stage
                    priority.advance(connection, now, vehicles)
                    if priority.stage != previous:
                        record(events, event="preemption", time=now, signal_id=signal,
                               vehicle_id=priority.request["vehicle_id"],
                               stage=priority.stage,
                               state=connection.trafficlight.getRedYellowGreenState(signal))
                    if priority.stage == "restored":
                        del priorities[signal]

                requests_by_signal = defaultdict(list)
                if options.controller != "fixed":
                    for vehicle_id in sorted(vehicles):
                        if connection.vehicle.getVehicleClass(vehicle_id) != "emergency":
                            continue
                        result = vehicle_graph.invoke({
                            "vehicle_id": vehicle_id, "observation": {
                                "class": "emergency",
                                "waiting": connection.vehicle.getAccumulatedWaitingTime(vehicle_id),
                                "upcoming": connection.vehicle.getNextTLS(vehicle_id),
                            },
                            "distance": options.distance,
                        })
                        request = result["request"]
                        if request and request["signal_id"] in signal_ids:
                            requests_by_signal[request["signal_id"]].append(request)

                for signal, requests in requests_by_signal.items():
                    if signal in priorities or now >= options.end:
                        continue
                    requests.sort(key=lambda request: (request["distance"], request["vehicle_id"]))
                    selected = requests[0]["vehicle_id"]
                    try:
                        result = signal_graph.invoke({
                            "requests": requests, "signals": observe_signals(connection),
                        })
                        selected = result["selected"]
                    except OpenAIError as error:
                        record(events, event="model_error", time=now,
                               error_type=type(error).__name__)
                    request = next(request for request in requests
                                   if request["vehicle_id"] == selected)
                    priority = Preemption.start(connection, request, now)
                    if priority is not None:
                        priorities[signal] = priority
                    record(events, event="preemption", time=now, **request,
                           stage=priority.stage if priority else "unsupported_program",
                           state=connection.trafficlight.getRedYellowGreenState(signal),
                           candidates=[candidate["vehicle_id"] for candidate in requests])

                if now >= next_decision:
                    next_decision = now + options.interval
                    record(events, event="observation", time=now,
                           signals=observe_signals(connection),
                           active_vehicles=len(vehicles), completed=completed)
            record(events, event="finished", time=connection.simulation.getTime(),
                   completed=completed, active_vehicles=connection.vehicle.getIDCount())
    finally:
        connection.close()
