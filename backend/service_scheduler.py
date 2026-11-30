from datetime import datetime, timedelta


# ==================================================
# SERVICE CENTER CONFIGURATION
# ==================================================

SERVICE_CENTERS = [
    {
        "id": "SC-101",
        "name": "AutoGuard Service Center - Central",
        "location": "Central Zone",
        "capacity_per_slot": 3,
    },
    {
        "id": "SC-102",
        "name": "AutoGuard Service Center - North",
        "location": "North Zone",
        "capacity_per_slot": 2,
    },
    {
        "id": "SC-103",
        "name": "AutoGuard Service Center - South",
        "location": "South Zone",
        "capacity_per_slot": 2,
    },
]


# ==================================================
# GENERATE APPOINTMENT SLOTS
# ==================================================

def generate_service_slots():

    today = datetime.now().replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    slots = []

    # Generate slots for the next five days
    for day in range(1, 6):

        date = today + timedelta(days=day)

        for hour in [9, 11, 14, 16]:

            slot_time = date.replace(
                hour=hour,
                minute=0,
            )

            slots.append(
                slot_time.strftime("%Y-%m-%d %H:%M")
            )

    return slots


AVAILABLE_SLOTS = generate_service_slots()


# ==================================================
# SERVICE TYPE SELECTION
# ==================================================

def determine_service_type(diagnosis):

    evidence = diagnosis.get("evidence", [])

    evidence_text = " ".join(
        evidence
    ).lower()

    if "temperature" in evidence_text:
        return "Cooling System Inspection"

    if "vibration" in evidence_text:
        return "Vibration & Mechanical Inspection"

    if "voltage" in evidence_text:
        return "Electrical System Inspection"

    if "rpm" in evidence_text:
        return "Engine Performance Inspection"

    if diagnosis.get("ml_status") == "Anomaly":
        return "General Diagnostic Inspection"

    return "Routine Vehicle Inspection"


# ==================================================
# PRIORITY
# ==================================================

def determine_priority(diagnosis):

    risk = diagnosis.get(
        "risk_level",
        "Low"
    )

    if risk == "High":
        return "Urgent"

    if risk == "Medium":
        return "Medium"

    if diagnosis.get("ml_status") == "Anomaly":
        return "Monitoring"

    return "Low"


# ==================================================
# LOCATION PREFERENCE
# ==================================================

def determine_preferred_center(vehicle):

    location = str(
        vehicle.get("location", "")
    ).lower()

    if "north" in location:
        return "SC-102"

    if "south" in location:
        return "SC-103"

    if "central" in location:
        return "SC-101"

    # Default preference if location is unknown
    return None


# ==================================================
# CAPACITY-AWARE SCHEDULING
# ==================================================

def process_fleet_scheduling(
    vehicles,
    orchestrator_results,
    diagnosis_results,
):

    diagnosis_map = {
        item["vehicle_id"]: item
        for item in diagnosis_results
    }

    routing_map = {
        item["vehicle_id"]: item
        for item in orchestrator_results
    }

    # Build scheduling candidates
    candidates = []

    for vehicle in vehicles:

        diagnosis = diagnosis_map.get(
            vehicle["id"]
        )

        routing = routing_map.get(
            vehicle["id"]
        )

        if diagnosis is None or routing is None:
            continue

        if routing["priority"] not in [
            "Urgent",
            "Medium",
        ]:
            continue

        candidates.append({
            "vehicle": vehicle,
            "diagnosis": diagnosis,
            "routing": routing,
            "priority": routing["priority"],
        })

    # Process urgent vehicles before medium priority
    priority_order = {
        "Urgent": 0,
        "Medium": 1,
    }

    candidates.sort(
        key=lambda item: (
            priority_order.get(
                item["priority"],
                2,
            ),
            item["vehicle"]["id"],
        )
    )

    # Initialize slot capacity tracking
    allocation_count = {}

    for center in SERVICE_CENTERS:

        for slot in AVAILABLE_SLOTS:

            allocation_count[
                (center["id"], slot)
            ] = 0

    schedules = []

    # ==================================================
    # ASSIGN CENTER AND SLOT
    # ==================================================

    for candidate in candidates:

        vehicle = candidate["vehicle"]

        diagnosis = candidate["diagnosis"]

        priority = candidate["priority"]

        preferred_center_id = (
            determine_preferred_center(vehicle)
        )

        best_option = None

        # Search for available center and slot
        for slot in AVAILABLE_SLOTS:

            for center in SERVICE_CENTERS:

                allocation_key = (
                    center["id"],
                    slot,
                )

                used_capacity = (
                    allocation_count[
                        allocation_key
                    ]
                )

                available_capacity = (
                    center["capacity_per_slot"]
                    - used_capacity
                )

                if available_capacity <= 0:
                    continue

                # Prefer vehicle's location-based center
                location_penalty = (
                    0
                    if center["id"]
                    == preferred_center_id
                    else 1
                )

                # Select earliest slot first,
                # then preferred center,
                # then lower utilization
                utilization = (
                    used_capacity
                    / center["capacity_per_slot"]
                )

                score = (
                    slot,
                    location_penalty,
                    utilization,
                )

                if (
                    best_option is None
                    or score < best_option["score"]
                ):

                    best_option = {
                        "center": center,
                        "slot": slot,
                        "score": score,
                    }

        # ==================================================
        # NO AVAILABLE SLOT
        # ==================================================

        if best_option is None:

            schedules.append({
                "vehicle_id": vehicle["id"],
                "vehicle_model": vehicle["model"],
                "priority": priority,
                "booking_status": "Pending Availability",
                "service_type": determine_service_type(
                    diagnosis
                ),
                "service_center": None,
                "service_center_id": None,
                "service_location": None,
                "proposed_slot": None,
                "reason": (
                    "No available capacity was found "
                    "in the generated appointment slots. "
                    "Further scheduling is required."
                ),
                "agent": "Service Scheduling Agent",
            })

            continue

        # ==================================================
        # CONFIRM PROPOSAL ALLOCATION
        # ==================================================

        selected_center = best_option["center"]

        selected_slot = best_option["slot"]

        allocation_key = (
            selected_center["id"],
            selected_slot,
        )

        allocation_count[
            allocation_key
        ] += 1

        schedules.append({
            "vehicle_id": vehicle["id"],
            "vehicle_model": vehicle["model"],
            "priority": priority,
            "booking_status": "Proposed",
            "service_type": determine_service_type(
                diagnosis
            ),
            "service_center_id": selected_center["id"],
            "service_center": selected_center["name"],
            "service_location": selected_center["location"],
            "proposed_slot": selected_slot,
            "capacity_per_slot": (
                selected_center["capacity_per_slot"]
            ),
            "allocated_capacity": (
                allocation_count[allocation_key]
            ),
            "reason": (
                f"{priority} priority vehicle assigned "
                f"to {selected_center['name']} at "
                f"{selected_slot}. Slot allocation "
                "considers available capacity and "
                "location preference."
            ),
            "agent": "Service Scheduling Agent",
        })

    return schedules


# ==================================================
# SERVICE CENTER INFORMATION
# ==================================================

def get_service_centers():

    return SERVICE_CENTERS


# ==================================================
# SLOT CAPACITY INFORMATION
# ==================================================

def get_slot_availability():

    availability = []

    for center in SERVICE_CENTERS:

        for slot in AVAILABLE_SLOTS:

            availability.append({
                "service_center_id": center["id"],
                "service_center": center["name"],
                "location": center["location"],
                "slot": slot,
                "capacity": center["capacity_per_slot"],
                "allocated": 0,
                "remaining": center["capacity_per_slot"],
            })

    return availability