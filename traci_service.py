"""TraCI observations and bounded signal control."""


def observe_signals(connection):
    signals = {}
    for signal_id in connection.trafficlight.getIDList():
        lanes = dict.fromkeys(connection.trafficlight.getControlledLanes(signal_id))
        signals[signal_id] = {
            "phase": connection.trafficlight.getPhase(signal_id),
            "state": connection.trafficlight.getRedYellowGreenState(signal_id),
            "next_switch": connection.trafficlight.getNextSwitch(signal_id),
            "queues": {
                lane: connection.lane.getLastStepHaltingNumber(lane) for lane in lanes
            },
        }
    return signals
