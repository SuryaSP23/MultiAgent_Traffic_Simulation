"""Temporarily reserve a simulated signal movement for an ambulance."""

from dataclasses import dataclass


@dataclass
class Preemption:
    request: dict
    program: str
    phase: int
    successor: int
    original_state: str
    original_end: float
    remaining: float
    priority_state: str
    already_green: bool
    outgoing_edges: set[str]
    yellow: float
    all_red: float
    stage: str = ""
    due: float = 0

    @classmethod
    def start(cls, connection, request, now):
        lights = connection.trafficlight
        signal = request["signal_id"]
        link = request["link"]
        program = lights.getProgram(signal)
        phases = next((logic.phases for logic in lights.getAllProgramLogics(signal)
                       if logic.programID == program), ())
        links = lights.getControlledLinks(signal)
        state = lights.getRedYellowGreenState(signal)
        if not phases or not 0 <= link < min(len(links), len(state)) or not links[link]:
            return None
        phase = lights.getPhase(signal)
        successor = phases[phase].next
        already_green = state[link] in "Gg" and "y" not in state.lower()
        outgoing = {connection.lane.getEdgeID(to_lane) for _, to_lane, _ in links[link]}
        end = lights.getNextSwitch(signal)
        priority = cls(
            request=request, program=program, phase=phase,
            successor=successor[0] if successor else (phase + 1) % len(phases),
            original_state=state, original_end=end,
            remaining=max(connection.simulation.getDeltaT(), end - now),
            priority_state=state if already_green else "r" * link + "G" + "r" * (len(state) - link - 1),
            already_green=already_green, outgoing_edges=outgoing,
            yellow=max((p.duration for p in phases if "y" in p.state.lower()), default=3),
            all_red=max((p.duration for p in phases if set(p.state.lower()) == {"r"}), default=1),
        )
        if already_green:
            priority.set_state(connection, "priority_green", state, now)
        else:
            priority.clear(connection, state, "entry", now)
        return priority

    @property
    def signal(self):
        return self.request["signal_id"]

    def set_state(self, connection, stage, state, due):
        connection.trafficlight.setRedYellowGreenState(self.signal, state)
        self.stage = stage
        self.due = due

    def clear(self, connection, state, direction, now):
        yellow_state = "".join("y" if aspect in "GgyY" else "r" for aspect in state)
        if "y" in yellow_state:
            self.set_state(connection, f"{direction}_yellow", yellow_state, now + self.yellow)
        else:
            self.all_red_stage(connection, direction, now)

    def all_red_stage(self, connection, direction, now):
        self.set_state(connection, f"{direction}_all_red", "r" * len(self.original_state),
                       now + self.all_red)

    def cleared(self, connection, active):
        vehicle = self.request["vehicle_id"]
        if vehicle not in active:
            return True
        domain = connection.vehicle
        edge = domain.getRoadID(vehicle)
        if not edge or edge.startswith(":"):
            return False
        if edge in self.outgoing_edges:
            return domain.getLanePosition(vehicle) >= domain.getLength(vehicle)
        return all(tls != self.signal for tls, *_ in domain.getNextTLS(vehicle))

    def restore(self, connection, phase, remaining=None):
        lights = connection.trafficlight
        lights.setProgram(self.signal, self.program)
        lights.setPhase(self.signal, phase)
        if remaining is not None:
            lights.setPhaseDuration(self.signal, remaining)
        self.stage = "restored"

    def advance(self, connection, now, active):
        if self.stage == "priority_green":
            if not self.cleared(connection, active):
                return
            if self.already_green and now < self.original_end:
                self.restore(connection, self.phase, self.original_end - now)
            else:
                self.clear(connection, self.priority_state, "exit", now)
        elif now >= self.due:
            match self.stage:
                case "entry_yellow":
                    self.all_red_stage(connection, "entry", now)
                case "entry_all_red":
                    self.set_state(connection, "priority_green", self.priority_state, now)
                case "exit_yellow":
                    self.all_red_stage(connection, "exit", now)
                case "exit_all_red":
                    if self.already_green or "y" in self.original_state.lower():
                        self.restore(connection, self.successor)
                    else:
                        self.restore(connection, self.phase, self.remaining)
