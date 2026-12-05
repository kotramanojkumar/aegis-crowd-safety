"""Configurable initial emergency response playbook templates (operational examples)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import PlaybookStep, PlaybookVersion, ResponsePlaybook

TEMPLATE_DISCLAIMER = (
    "Configurable operational example only — not a universally approved emergency procedure. "
    "Review and adapt to local venue SOPs, fire codes, and authority directives."
)

INITIAL_PLAYBOOK_TEMPLATES: list[dict] = [
    {
        "code": "PB-HIGH-DENSITY",
        "name": "High Crowd Density Relief",
        "incident_category": "overcrowding",
        "severity": "all",
        "escalation_minutes": 5,
        "reminder_minutes": 2,
        "description": f"Structured density-relief procedure for high occupancy zones. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Verify zone occupancy & ATZRI trend", "instruction": "Confirm camera feed health and cross-check ATZRI density vs sensor freshness.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 2},
            {"title": "Deploy perimeter marshals to inflow gates", "instruction": "Dispatch security marshals to pause or meter inbound crowd flow without blocking exits.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 4},
            {"title": "Approve overflow holding lane opening", "instruction": "Supervisor authorization required before opening secondary overflow concourse.", "responsible_role": "supervisor", "requires_approval": True, "estimated_minutes": 3},
            {"title": "Broadcast directional signage & PA advisory", "instruction": "Issue calm directional guidance toward lower-density concourses.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 3},
        ],
    },
    {
        "code": "PB-EXIT-CONGESTION",
        "name": "Exit Congestion Clearance",
        "incident_category": "exit_congestion",
        "severity": "all",
        "escalation_minutes": 4,
        "reminder_minutes": 2,
        "description": f"Egress clearance procedure for congested exits and turnstiles. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Inspect exit choke point & throughput", "instruction": "Verify exit flow rate, queue depth, and any physical obstruction.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 2},
            {"title": "Clear exit apron & open auxiliary gates", "instruction": "Position security staff to keep exterior landing zones clear and open standby exit lanes.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 3},
            {"title": "Approve emergency egress protocol", "instruction": "Supervisor sign-off to switch adjacent entry gates to exit-only flow.", "responsible_role": "supervisor", "requires_approval": True, "estimated_minutes": 2},
        ],
    },
    {
        "code": "PB-COUNTERFLOW",
        "name": "Counterflow Mitigation",
        "incident_category": "counterflow",
        "severity": "all",
        "escalation_minutes": 5,
        "reminder_minutes": 2,
        "description": f"Corridor separation and one-way flow restoration for opposing crowd streams. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Confirm counterflow vector in zone analytics", "instruction": "Check directional flow indicator and identify opposing stream origin.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 2},
            {"title": "Establish physical lane separation", "instruction": "Deploy marshals with high-visibility batons to split opposing streams.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 4},
            {"title": "Approve temporary one-way corridor restriction", "instruction": "Supervisor approval to reroute incoming foot traffic via alternate corridor.", "responsible_role": "supervisor", "requires_approval": True, "estimated_minutes": 3},
        ],
    },
    {
        "code": "PB-BOTTLENECK",
        "name": "Bottleneck Detection Response",
        "incident_category": "bottleneck",
        "severity": "all",
        "escalation_minutes": 5,
        "reminder_minutes": 3,
        "description": f"Rapid intervention for stationary accumulation and narrow-passage bottlenecks. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Assess bottleneck cause", "instruction": "Check whether congestion is caused by ticketing, narrow geometry, or stalled group.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 2},
            {"title": "Clear stationary loitering near choke point", "instruction": "Ask security team to keep walkways moving and relocate stationary groups.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 4},
            {"title": "Verify queue dissipation", "instruction": "Confirm average speed recovers above threshold for 2 consecutive intervals.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 5},
        ],
    },
    {
        "code": "PB-RESTRICTED-ZONE",
        "name": "Restricted-Zone Entry Protocol",
        "incident_category": "intrusion",
        "severity": "all",
        "escalation_minutes": 3,
        "reminder_minutes": 1,
        "description": f"Non-biometric perimeter verification for unauthorized restricted-zone entry. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Verify perimeter breach location", "instruction": "Confirm zone ID and count of individuals in restricted polygon (no biometric ID).", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 1},
            {"title": "Dispatch nearest security patrol", "instruction": "Send security responder to verify credentials and secure access point.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 3},
            {"title": "Supervisor escalation decision", "instruction": "Supervisor reviews patrol report and decides whether to notify venue authority.", "responsible_role": "supervisor", "requires_approval": True, "estimated_minutes": 3},
        ],
    },
    {
        "code": "PB-DANGEROUS-MOVEMENT",
        "name": "Dangerous Crowd Movement",
        "incident_category": "abnormal_motion",
        "severity": "all",
        "escalation_minutes": 3,
        "reminder_minutes": 1,
        "description": f"Immediate containment for sudden surges, panic dispersion, or abnormal motion spikes. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Correlate motion spike across adjacent zones", "instruction": "Check adjacent camera feeds and ATZRI movement index.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 1},
            {"title": "Halt inbound flow & deploy rapid response", "instruction": "Dispatch security and medical standby to perimeter.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 3},
            {"title": "Approve venue-wide PA & evacuation readiness", "instruction": "Supervisor authorization required before issuing public movement announcements.", "responsible_role": "supervisor", "requires_approval": True, "estimated_minutes": 2},
        ],
    },
    {
        "code": "PB-ENVIRONMENTAL-RISK",
        "name": "Environmental Hazard & Heat Stress",
        "incident_category": "environmental_risk",
        "severity": "all",
        "escalation_minutes": 10,
        "reminder_minutes": 5,
        "description": f"Mitigation for elevated heat index, poor AQI, or severe weather advisories. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Verify environmental sensor freshness & AQI/heat readings", "instruction": "Review temperature, humidity, heat index, and weather source timestamp.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 2},
            {"title": "Activate cooling/hydration & shaded queues", "instruction": "Coordinate facility staff and medical team to open hydration stations.", "responsible_role": "medical", "requires_approval": False, "estimated_minutes": 5},
            {"title": "Approve outdoor-to-indoor crowd relocation", "instruction": "Supervisor approval for capacity-capped indoor shelter routing.", "responsible_role": "supervisor", "requires_approval": True, "estimated_minutes": 5},
        ],
    },
    {
        "code": "PB-CAMERA-FAILURE",
        "name": "Camera & Telemetry Degraded Fallback",
        "incident_category": "camera_failure",
        "severity": "all",
        "escalation_minutes": 5,
        "reminder_minutes": 2,
        "description": f"Blind-spot coverage when a primary monitoring camera goes offline or degrades. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Inspect stream health & reconnect status", "instruction": "Check System Health and camera worker diagnostics for stream drop reason.", "responsible_role": "technical", "requires_approval": False, "estimated_minutes": 2},
            {"title": "Deploy manual marshal observation post", "instruction": "Assign security marshal to visually monitor the unmonitored zone.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 4},
            {"title": "Confirm fallback camera or hardware recovery", "instruction": "Verify telemetry resumes and restore normal ATZRI confidence.", "responsible_role": "technical", "requires_approval": False, "estimated_minutes": 5},
        ],
    },
    {
        "code": "PB-MEDICAL-ASSISTANCE",
        "name": "Medical Assistance & Corridor Access",
        "incident_category": "medical_assistance",
        "severity": "all",
        "escalation_minutes": 3,
        "reminder_minutes": 1,
        "description": f"Medical responder dispatch and crowd corridor clearing without storing personal health data. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Pinpoint zone & nearest clear access route", "instruction": "Identify least congested corridor to the affected zone.", "responsible_role": "operator", "requires_approval": False, "estimated_minutes": 1},
            {"title": "Dispatch medical team with one-time responder link", "instruction": "Send responder dispatch with zone instructions.", "responsible_role": "medical", "requires_approval": False, "estimated_minutes": 2},
            {"title": "Clear emergency access lane", "instruction": "Security marshals hold crowd back along access path until medical arrival.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 3},
            {"title": "Confirm medical handover & close lane restriction", "instruction": "Verify patient care handover without recording personal medical details.", "responsible_role": "medical", "requires_approval": False, "estimated_minutes": 5},
        ],
    },
    {
        "code": "PB-CRITICAL-MULTI-ZONE",
        "name": "Critical Multi-Zone Incident Coordination",
        "incident_category": "critical_multi_zone",
        "severity": "critical",
        "escalation_minutes": 3,
        "reminder_minutes": 1,
        "description": f"Command-level coordination for simultaneous critical incidents across multiple zones. {TEMPLATE_DISCLAIMER}",
        "steps": [
            {"title": "Convene command center escalation", "instruction": "Notify supervisor and confirm all active zone ATZRI scores.", "responsible_role": "supervisor", "requires_approval": False, "estimated_minutes": 2},
            {"title": "Coordinate cross-zone security & medical staging", "instruction": "Assign dedicated leads per affected zone and verify responder ETAs.", "responsible_role": "security", "requires_approval": False, "estimated_minutes": 4},
            {"title": "Approve coordinated phased egress / external liaison", "instruction": "Supervisor approval required for phased venue evacuation or external emergency liaison.", "responsible_role": "supervisor", "requires_approval": True, "estimated_minutes": 3},
        ],
    },
]


def ensure_default_playbooks(db: Session) -> int:
    """Idempotently seed the 10 configurable operational example playbooks."""
    created = 0
    for tpl in INITIAL_PLAYBOOK_TEMPLATES:
        existing = db.query(ResponsePlaybook).filter(ResponsePlaybook.code == tpl["code"]).first()
        if existing:
            continue
        pb = ResponsePlaybook(
            code=tpl["code"],
            name=tpl["name"],
            description=tpl["description"],
            incident_category=tpl["incident_category"],
            severity=tpl["severity"],
            venue_id=None,
            is_default_template=True,
            is_active=True,
            active_version=1,
            escalation_minutes=tpl["escalation_minutes"],
            reminder_minutes=tpl["reminder_minutes"],
            created_by="system",
        )
        db.add(pb)
        db.flush()

        ver = PlaybookVersion(
            playbook_id=pb.id,
            version_number=1,
            notes="Initial configurable operational example",
            escalation_conditions={
                "unacknowledged_after_sec": tpl["escalation_minutes"] * 60,
                "reminder_interval_sec": tpl["reminder_minutes"] * 60,
                "blocked_step_escalates": True,
            },
            created_by="system",
        )
        db.add(ver)
        db.flush()

        for idx, st in enumerate(tpl["steps"], start=1):
            db.add(
                PlaybookStep(
                    version_id=ver.id,
                    step_order=idx,
                    title=st["title"],
                    instruction=st["instruction"],
                    responsible_role=st["responsible_role"],
                    requires_approval=st["requires_approval"],
                    estimated_minutes=st["estimated_minutes"],
                    is_advisory=True,
                )
            )
        created += 1

    if created:
        db.commit()
    return created
