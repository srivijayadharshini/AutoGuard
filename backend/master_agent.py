
def orchestrate_vehicle(vehicle, diagnosis):
    """
    Master Orchestrator:
    Evaluates diagnostic output and routes the vehicle
    into the appropriate prototype workflow.
    """

    risk = diagnosis["risk_level"]
    ml_status = diagnosis["ml_status"]
    evidence = diagnosis["evidence"]

    # Workflow routing
    if risk == "High":
        action = "Priority Service Review"
        next_agent = "Service Scheduling Agent"
        priority = "Urgent"
        reason = (
            "Multiple indicators suggest elevated risk. "
            "A priority service review is recommended."
        )

    elif risk == "Medium":
        action = "Maintenance Review"
        next_agent = "Customer Engagement Agent"
        priority = "Medium"
        reason = (
            "Indicators require review and potential "
            "maintenance planning."
        )

    elif ml_status == "Anomaly":
        action = "Enhanced Monitoring"
        next_agent = "Data Analysis Agent"
        priority = "Monitoring"
        reason = (
            "An unusual sensor pattern was identified "
            "without sufficient evidence for a higher risk level."
        )

    else:
        action = "Routine Monitoring"
        next_agent = "Data Analysis Agent"
        priority = "Low"
        reason = (
            "No significant indicators were identified. "
            "Continue routine monitoring."
        )

    # Agent workflow trace
    workflow = [
        "Telemetry data received",
        "Data Analysis Agent reviewed sensor readings",
        "Diagnosis Agent assessed available evidence",
        "Master Orchestrator evaluated risk",
        f"Workflow routed to {next_agent}",
    ]

    return {
        "vehicle_id": vehicle["id"],
        "vehicle_model": vehicle["model"],
        "risk_level": risk,
        "priority": priority,
        "ml_status": ml_status,
        "action": action,
        "next_agent": next_agent,
        "reason": reason,
        "evidence": evidence,
        "workflow": workflow,
        "orchestrator_status": "Completed",
    }


def orchestrate_fleet(vehicles, diagnosis_results):

    diagnosis_map = {
        item["vehicle_id"]: item
        for item in diagnosis_results
    }

    fleet_results = []

    for vehicle in vehicles:

        diagnosis = diagnosis_map.get(vehicle["id"])

        if diagnosis is None:
            continue

        result = orchestrate_vehicle(
            vehicle,
            diagnosis
        )

        fleet_results.append(result)

    # Prioritize fleet based on risk
    priority_order = {
        "Urgent": 0,
        "Medium": 1,
        "Monitoring": 2,
        "Low": 3,
    }

    fleet_results.sort(
        key=lambda item: priority_order.get(
            item["priority"], 4
        )
    )

    return fleet_results
