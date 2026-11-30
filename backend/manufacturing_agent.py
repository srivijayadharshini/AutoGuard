from collections import Counter

def generate_manufacturing_insights(repairs):
    completed=[r for r in repairs if r.get('repair_status','').lower() in ('completed','closed')]
    component_counts=Counter()
    outcomes=Counter()
    repeat_vehicle_counts=Counter()
    for r in completed:
        component_counts.update([c.strip() for c in (r.get('replaced_components') or '').split(',') if c.strip()])
        outcomes[r.get('repair_outcome','Unknown')]+=1
        repeat_vehicle_counts[r.get('vehicle_id','')]+=1
    return {
      'agent':'Manufacturing Quality Insights Agent',
      'repair_records_analyzed':len(repairs),
      'completed_repairs':len(completed),
      'component_replacement_patterns':[{'component':k,'count':v} for k,v in component_counts.most_common()],
      'repair_outcomes':dict(outcomes),
      'repeat_repair_vehicles':[{'vehicle_id':k,'repair_count':v} for k,v in repeat_vehicle_counts.items() if v>1],
      'note':'Prototype insights from submitted repair records; patterns are observational and do not establish manufacturing root cause.'
    }
