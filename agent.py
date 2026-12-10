"""Vehicle and central signal decision workflows."""

import json
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode


class VehicleState(TypedDict, total=False):
    vehicle_id: str
    observation: dict
    distance: float
    request: dict | None


def request_priority(state: VehicleState):
    vehicle = state["observation"]
    if vehicle["class"] != "emergency" or not vehicle["upcoming"]:
        return {"request": None}
    signal_id, link, distance, _ = vehicle["upcoming"][0]
    if distance > state["distance"]:
        return {"request": None}
    return {"request": {
        "vehicle_id": state["vehicle_id"],
        "signal_id": signal_id,
        "link": link,
        "distance": distance,
        "waiting": vehicle["waiting"],
    }}


def build_vehicle_graph():
    graph = StateGraph(VehicleState)
    graph.add_node("request_priority", request_priority)
    graph.add_edge(START, "request_priority")
    graph.add_edge("request_priority", END)
    return graph.compile()


class SignalState(TypedDict, total=False):
    requests: list[dict]
    signals: dict
    selected: str


def build_signal_graph(model=None):
    def decide(state: SignalState):
        requests = state["requests"]
        first = requests[0]["vehicle_id"]
        if model is None or len({request["link"] for request in requests}) == 1:
            return {"selected": first}

        proposed = []
        valid_ids = {request["vehicle_id"] for request in requests}

        @tool
        def select_ambulance(vehicle_id: str) -> str:
            """Choose which ambulance to serve first when movements compete."""
            if vehicle_id not in valid_ids:
                return "Unknown request."
            proposed.append(vehicle_id)
            return "Priority order recorded."

        response = model.bind_tools([select_ambulance], parallel_tool_calls=False).invoke([
            SystemMessage(content=(
                "You are the central signal agent in a SUMO simulation. "
                "Emergency requests on different movements compete for this signal. "
                "Use select_ambulance once to choose who gets priority first. "
                "Consider distance, accumulated waiting and queues."
            )),
            HumanMessage(content=json.dumps(state)),
        ])
        if len(response.tool_calls) == 1:
            ToolNode([select_ambulance]).invoke({"messages": [response]})
        return {"selected": proposed[0] if proposed else first}

    graph = StateGraph(SignalState)
    graph.add_node("decide", decide)
    graph.add_edge(START, "decide")
    graph.add_edge("decide", END)
    return graph.compile()
