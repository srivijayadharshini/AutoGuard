from datetime import datetime, timezone
import uuid

def create_repair_record(vehicle, diagnosis, service_schedule, technician_observation,
                        replaced_components, repair_action, repair_status, outcome):
    return {
        'repair_id': f"REP-{uuid.uuid4().hex[:10].upper()}",
        'vehicle_id': vehicle['id'], 'vehicle_model': vehicle.get('model',''),
        'service_center': (service_schedule or {}).get('service_center_name','Unassigned Service Center'),
        'service_type': (service_schedule or {}).get('service_type','General Inspection'),
        'risk_level': diagnosis.get('risk_level','Unknown'),
        'technician_observation': technician_observation,
        'replaced_components': replaced_components,
        'repair_action': repair_action, 'repair_status': repair_status,
        'repair_outcome': outcome, 'feedback_timestamp': datetime.now(timezone.utc).isoformat()
    }
