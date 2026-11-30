
def diagnose_vehicle(vehicle, ml_result, warnings):
    """
    Evidence-based prototype diagnostic assessment.
    This is not a confirmed mechanical diagnosis.
    """

    evidence = []
    recommendations = []
    risk_level = "Low"
    diagnostic_summary = "No significant indicators detected."

    temp = vehicle["temp"]
    vibration = vehicle["vibration"]
    rpm = vehicle["rpm"]
    voltage = vehicle["voltage"]

    # Temperature assessment
    if temp >= 80:
        evidence.append(
            f"Elevated temperature detected: {temp}°C"
        )
        recommendations.append(
            "Inspect cooling system, coolant level and temperature sensor."
        )

    # Vibration assessment
    if vibration >= 7:
        evidence.append(
            f"Abnormal vibration indicator: {vibration} mm/s"
        )
        recommendations.append(
            "Inspect rotating components, mounts and vibration sources."
        )

    # Voltage assessment
    if voltage <= 11.5:
        evidence.append(
            f"Low voltage indicator: {voltage} V"
        )
        recommendations.append(
            "Inspect battery condition, charging system and electrical connections."
        )

    # RPM assessment
    if rpm >= 3500:
        evidence.append(
            f"Elevated RPM reading: {rpm}"
        )
        recommendations.append(
            "Review operating conditions and engine load."
        )

    # ML assessment
    ml_status = ml_result.get("ml_status", "Normal")

    if ml_status == "Anomaly":
        evidence.append(
            "Isolation Forest identified an unusual sensor pattern."
        )

    # Risk assessment
    if len(evidence) >= 3:
        risk_level = "High"
    elif len(evidence) == 2:
        risk_level = "Medium"
    elif len(evidence) == 1:
        risk_level = "Low"

    # ML anomaly can increase risk assessment
    if ml_status == "Anomaly":
        if risk_level == "Low":
            risk_level = "Medium"
        elif risk_level == "Medium" and len(evidence) >= 3:
            risk_level = "High"

    # Summary
    if evidence:
        diagnostic_summary = (
            "Potential abnormal operating conditions detected. "
            "Inspection is recommended."
        )

    # Add generic recommendation if no indicators
    if not recommendations:
        recommendations.append(
            "Continue monitoring simulated telemetry."
        )

    return {
        "vehicle_id": vehicle["id"],
        "model": vehicle["model"],
        "location": vehicle["location"],
        "health": vehicle["health"],
        "status": vehicle["status"],
        "risk_level": risk_level,
        "diagnostic_summary": diagnostic_summary,
        "evidence": evidence,
        "recommendations": recommendations,
        "ml_status": ml_status,
        "anomaly_score": ml_result.get("anomaly_score"),
        "rule_warning_count": len(warnings),
        "assessment_type": "Prototype evidence-based assessment",
    }
