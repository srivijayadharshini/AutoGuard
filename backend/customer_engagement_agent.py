def generate_customer_message(
    vehicle,
    diagnosis,
    schedule=None
):
    """
    Generates a simulated customer maintenance notification.
    This prototype does not send real messages.
    """

    risk = diagnosis.get("risk_level", "Low")
    ml_status = diagnosis.get("ml_status", "Normal")
    evidence = diagnosis.get("evidence", [])

    if risk == "High":
        subject = "Urgent Vehicle Inspection Recommended"

        message = (
            f"Your vehicle {vehicle['id']} has shown "
            "multiple abnormal operating indicators. "
            "A priority inspection is recommended."
        )

        urgency = "Urgent"

    elif risk == "Medium":
        subject = "Vehicle Maintenance Review Recommended"

        message = (
            f"Your vehicle {vehicle['id']} has shown "
            "some unusual operating indicators. "
            "We recommend arranging a maintenance review."
        )

        urgency = "Medium"

    elif ml_status == "Anomaly":
        subject = "Vehicle Monitoring Alert"

        message = (
            f"An unusual sensor pattern was detected "
            f"for vehicle {vehicle['id']}. "
            "Further inspection may be useful."
        )

        urgency = "Monitoring"

    else:
        subject = "Routine Vehicle Monitoring"

        message = (
            f"Vehicle {vehicle['id']} is currently "
            "under routine simulated monitoring. "
            "No immediate maintenance action is suggested "
            "by the prototype."
        )

        urgency = "Low"

    # Add service proposal details if available
    if schedule:

        if schedule.get("service_center"):
            message += (
                f" Proposed service center: "
                f"{schedule['service_center']}."
            )

        if schedule.get("proposed_slot"):
            message += (
                f" Proposed service time: "
                f"{schedule['proposed_slot']}."
            )

    # Evidence summary
    evidence_summary = (
        evidence if evidence else
        ["No significant diagnostic indicators recorded."]
    )

    return {
        "vehicle_id": vehicle["id"],
        "vehicle_model": vehicle["model"],
        "urgency": urgency,
        "subject": subject,
        "message": message,
        "evidence": evidence_summary,
        "service_proposal": schedule,
        "delivery_status": "Draft Generated",
        "channel": "Simulated Customer Notification",
        "agent": "Customer Engagement Agent",
    }


def generate_fleet_messages(
    vehicles,
    diagnosis_results,
    schedules
):

    diagnosis_map = {
        item["vehicle_id"]: item
        for item in diagnosis_results
    }

    schedule_map = {
        item["vehicle_id"]: item
        for item in schedules
    }

    messages = []

    for vehicle in vehicles:

        diagnosis = diagnosis_map.get(vehicle["id"])

        if diagnosis is None:
            continue

        schedule = schedule_map.get(vehicle["id"])

        result = generate_customer_message(
            vehicle,
            diagnosis,
            schedule
        )

        # Only create actionable messages
        if result["urgency"] in [
            "Urgent",
            "Medium",
            "Monitoring"
        ]:

            messages.append(result)

    priority_order = {
        "Urgent": 0,
        "Medium": 1,
        "Monitoring": 2,
    }

    messages.sort(
        key=lambda item: priority_order.get(
            item["urgency"], 3
        )
    )

    return messages
