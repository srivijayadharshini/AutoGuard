import { useEffect, useState } from "react";
import "./App.css";
import { API } from "./api.js";
import VehicleRegistration from "./VehicleRegistration.jsx";
import ServiceRequests from "./ServiceRequests.jsx";

const menu = [
  "Vehicle Registration",
  "Live Monitoring",
  "Vehicle Fleet",
  "AI Diagnosis",
  "Agent Command",
  "Service Scheduling",
  "Customer Engagement",
  "Service Requests",
  "Email Notifications",
  "Repair & Feedback",
  "Manufacturing Intelligence",
  "CAPA Verification",
  "Trust & Security",
];


function App() {
  const [activeMenu, setActiveMenu] = useState("Vehicle Registration");
  const [vehicles, setVehicles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [diagnostics, setDiagnostics] = useState([]);
  const [mlResults, setMlResults] = useState([]);
  const [agentDiagnosis, setAgentDiagnosis] = useState([]);
  const [orchestratorResults, setOrchestratorResults] = useState([]);
  const [serviceSchedules, setServiceSchedules] = useState([]);
  const [serviceCenters, setServiceCenters] = useState([]);
  const [customerMessages, setCustomerMessages] = useState([]);
  const [emailRecords, setEmailRecords] = useState([]);
  const [emailForm, setEmailForm] = useState({vehicle_id:"", owner_email:"", service_center_email:""});
  const [emailDispatchNotice, setEmailDispatchNotice] = useState("");
  const [repairRecords, setRepairRecords] = useState([]);
  const [manufacturingInsights, setManufacturingInsights] = useState(null);
  const [capaRecords, setCapaRecords] = useState([]);
  const [auditEvents, setAuditEvents] = useState([]);
  const [repairForm, setRepairForm] = useState({vehicle_id:"", technician_observation:"", replaced_components:"", repair_action:"", repair_status:"Completed", repair_outcome:"Resolved", service_center:"", service_type:""});
  const [capaForm, setCapaForm] = useState({component:"", issue_pattern:"", root_cause:"", corrective_action:"", preventive_action:""});
  const [formNotice, setFormNotice] = useState("");
  
  // Centralized polling for all dashboard APIs
  useEffect(() => {
    let isMounted = true;
    let isFetching = false;

    const fetchDashboardData = async () => {
      if (isFetching) return;
      isFetching = true;

      try {
        const [
          vehicleResponse,
          diagnosticResponse,
          mlResponse,
          agentResponse,
          orchestratorResponse,
          schedulesResponse,
          engagementResponse,
          centersResponse, emailResponse,
        ] = await Promise.all([
          fetch(`${API}/vehicles`),
          fetch(`${API}/diagnostics`),
          fetch(`${API}/ml-anomalies`),
          fetch(`${API}/agent-diagnosis`),
          fetch(`${API}/orchestrator`),
          fetch(`${API}/service-schedules`),
          fetch(`${API}/customer-engagement`),
          fetch(`${API}/service-centers`),
          fetch(`${API}/email-notifications`),
        ]);

        const responses = [
          vehicleResponse,
          diagnosticResponse,
          mlResponse,
          agentResponse,
          orchestratorResponse,
          schedulesResponse,
          engagementResponse,
          centersResponse, emailResponse,
        ];

        if (responses.some((response) => !response.ok)) {
          throw new Error(
            "One or more dashboard APIs failed to respond."
          );
        }

        const [
          vehicleData,
          diagnosticData,
          mlData,
          agentData,
          orchestratorData,
          schedulesData,
          engagementData,
          centersData, emailData,
        ] = await Promise.all(
          responses.map((response) => response.json())
      );
  

        if (isMounted) {
          setVehicles(vehicleData);
          setDiagnostics(diagnosticData);
          setMlResults(mlData.results || []);
          setAgentDiagnosis(agentData.results || []);
          setOrchestratorResults(
            orchestratorData.results || []
          );
          setServiceSchedules(
            schedulesData.schedules || []
          );
          setCustomerMessages(
            engagementData.messages || []
          );
          setServiceCenters(
            centersData.service_centers || []
          );
          setEmailRecords(emailData.records || []);

          setError("");
          setLoading(false);
        }
      } catch (err) {
        if (isMounted) {
          setError(err.message);
          setLoading(false);
        }
      } finally {
        isFetching = false;
      }
    };

    fetchDashboardData();

    const interval = setInterval(
      fetchDashboardData,
      2000
    );

    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, []);

  // Load persistence-backed modules independently from the main dashboard polling.
  useEffect(() => {
    let mounted = true;
    const loadExtras = async () => {
      try {
        const [r, m, c, a] = await Promise.all([
          fetch(`${API}/repairs`), fetch(`${API}/manufacturing-insights`),
          fetch(`${API}/capa`), fetch(`${API}/audit-events`)
        ]);
        if (![r,m,c,a].every(x=>x.ok)) return;
        const [rd,md,cd,ad]=await Promise.all([r.json(),m.json(),c.json(),a.json()]);
        if(mounted){setRepairRecords(rd.records||[]);setManufacturingInsights(md);setCapaRecords(cd.records||[]);setAuditEvents(ad.events||[]);}
      } catch { /* API may be temporarily unavailable while backend starts */ }
    };
    loadExtras(); const timer=setInterval(loadExtras,5000);
    return ()=>{mounted=false;clearInterval(timer);};
  }, []);

  const submitRepair = async (event) => {
    event.preventDefault(); setFormNotice("Saving repair record...");
    try {
      const response=await fetch(`${API}/repairs`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(repairForm)});
      const data=await response.json(); if(!response.ok) throw new Error(data.detail||"Save failed");
      setFormNotice(data.message||"Saved"); setRepairForm({...repairForm,technician_observation:"",replaced_components:"",repair_action:""});
    } catch(err){setFormNotice(err.message);}
  };
  const dispatchEmails = async (event) => {
    event.preventDefault();
    setEmailDispatchNotice("Submitting email notification request...");
    try {
      const response = await fetch(`${API}/email-notifications/dispatch`, {
        method: "POST", headers: {"Content-Type":"application/json"},
        body: JSON.stringify(emailForm),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Dispatch failed");
      setEmailDispatchNotice(`${data.vehicle_id}: ${data.results.map(r => `${r.recipient_type} — ${r.status}`).join(" | ")}. ${data.note}`);
      const history = await fetch(`${API}/email-notifications`);
      if (history.ok) setEmailRecords((await history.json()).records || []);
    } catch (err) { setEmailDispatchNotice(err.message); }
  };

  const submitCapa = async (event) => {
    event.preventDefault(); setFormNotice("Creating CAPA...");
    try {
      const response=await fetch(`${API}/capa`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(capaForm)});
      const data=await response.json(); if(!response.ok) throw new Error(data.detail||"Save failed");
      setFormNotice(data.message||"Saved"); setCapaForm({component:"",issue_pattern:"",root_cause:"",corrective_action:"",preventive_action:""});
    } catch(err){setFormNotice(err.message);}
  };
  const updateCapaStatus = async (id,status) => {
    const note=window.prompt("Verification note:", "Review completed; verification status recorded in prototype.");
    if(note===null)return;
    try{const response=await fetch(`${API}/capa/${id}/verify`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({status,verification_note:note})});const data=await response.json();if(!response.ok)throw new Error(data.detail||"Update failed");setFormNotice(data.message);}
    catch(err){setFormNotice(err.message);}
  };

  // Fleet metrics
  const healthy = vehicles.filter(
    (v) => v.status === "Healthy"
  ).length;

  const warning = vehicles.filter(
    (v) => v.status === "Warning"
  ).length;

  const critical = vehicles.filter(
    (v) => v.status === "Critical"
  ).length;

  // Diagnosis metrics
  const highRisk = agentDiagnosis.filter(
    (v) => v.risk_level === "High"
  ).length;

  const mediumRisk = agentDiagnosis.filter(
    (v) => v.risk_level === "Medium"
  ).length;

  const lowRisk = agentDiagnosis.filter(
    (v) => v.risk_level === "Low"
  ).length;

  // Orchestrator metrics
  const urgentCount = orchestratorResults.filter(
    (v) => v.priority === "Urgent"
  ).length;

  const maintenanceCount = orchestratorResults.filter(
    (v) => v.priority === "Medium"
  ).length;

  const monitoringCount = orchestratorResults.filter(
    (v) => v.priority === "Monitoring"
  ).length;

  const routineCount = orchestratorResults.filter(
    (v) => v.priority === "Low"
  ).length;

  // Scheduling metrics
  const scheduleUrgent = serviceSchedules.filter(
    (s) => s.priority === "Urgent"
  ).length;

  const scheduleMedium = serviceSchedules.filter(
    (s) => s.priority === "Medium"
  ).length;

  // Service center utilization
const centerUtilization = serviceCenters.map((center) => {
  const centerSchedules = serviceSchedules.filter(
    (s) =>
      s.service_center_id === center.id &&
      s.booking_status === "Proposed" &&
      s.proposed_slot
  );

  const slotGroups = {};

  centerSchedules.forEach((schedule) => {
    const slot = schedule.proposed_slot;

    slotGroups[slot] = (slotGroups[slot] || 0) + 1;
  });

  const allocated = centerSchedules.length;

  const occupiedSlots = Object.keys(slotGroups).length;

  const capacity = center.capacity_per_slot || 0;

  const totalCapacity = occupiedSlots * capacity;

  const utilization =
    totalCapacity > 0
      ? Math.min(
          100,
          Math.round((allocated / totalCapacity) * 100)
        )
      : 0;

  return {
    ...center,
    allocated,
    occupiedSlots,
    totalCapacity,
    utilization,
  };
});

  return (
    <div className="app">
      {/* SIDEBAR */}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">A</div>
          <div>
            <h2>AutoGuard</h2>
            <span>INTELLIGENCE PLATFORM</span>
          </div>
        </div>

        <div className="nav-heading">WORKSPACE</div>

        <nav>
          {menu.map((item) => (
            <button
              key={item}
              className={`nav-item ${
                activeMenu === item ? "active" : ""
              }`}
              onClick={() => setActiveMenu(item)}
            >
              <span className="nav-icon">
                {{
                  "Vehicle Registration": "⊕",
                  "Live Monitoring": "◈",
                  "Vehicle Fleet": "◉",
                  "AI Diagnosis": "▣",
                  "Agent Command": "⌁",
                  "Service Scheduling": "✳",
                  "Customer Engagement": "▤",
                  "Service Requests": "⚑",
                  "Email Notifications": "✉",
                  "Repair & Feedback": "↗",
                  "Manufacturing Intelligence": "↻",
                  "CAPA Verification": "⌘",
                  "Trust & Security": "◐",
                }[item]}
              </span>
              {item}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="system-status">
            <span className="status-dot"></span>
            System operational
          </div>

          <div className="version">
            AutoGuard Prototype v0.5
          </div>
        </div>
      </aside>

      {/* MAIN CONTENT */}
      <main className="main">
        <header className="topbar">
          <div>
            <div className="breadcrumb">
              Workspace / {activeMenu}
            </div>
            <h1>{activeMenu}</h1>
          </div>

          <div className="top-right">
            <span className="live-badge">
              <span className="status-dot"></span>
              DEMO ENVIRONMENT
            </span>

            <div className="avatar">AG</div>
          </div>
        </header>

        {/* ================= LIVE MONITORING ================= */}
        {activeMenu === "Live Monitoring" ? (
          loading ? (
            <section className="placeholder-panel">
              <h2>Connecting to AutoGuard API...</h2>
              <p>Loading fleet data.</p>
            </section>
          ) : error ? (
            <ErrorPanel error={error} />
          ) : (
            <>
              <section className="welcome">
                <div>
                  <h2>Fleet Intelligence Dashboard</h2>
                  <p>
                    Monitor vehicle health, identify emerging risks
                    and coordinate predictive maintenance.
                  </p>
                </div>

                <div className="welcome-tag">
                  ◈ AI-POWERED MONITORING
                </div>
              </section>

              {/* Fleet Metrics */}
              <section className="metrics">
                <Metric
                  title="Total Vehicles"
                  value={vehicles.length}
                  icon="▣"
                  note="Fleet monitored"
                  color="blue"
                />

                <Metric
                  title="Healthy Vehicles"
                  value={healthy}
                  icon="✓"
                  note="Normal operating range"
                  color="green"
                />

                <Metric
                  title="Warnings"
                  value={warning}
                  icon="△"
                  note="Attention required"
                  color="orange"
                />

                <Metric
                  title="Critical Alerts"
                  value={critical}
                  icon="!"
                  note="Priority inspection"
                  color="red"
                />
              </section>

              {/* Fleet Table and Alerts */}
              <section className="content-grid">
                <div className="panel fleet-panel">
                  <div className="panel-header">
                    <div>
                      <h3>Vehicle Fleet</h3>
                      <p>
                        Overview of registered fleet vehicles
                      </p>
                    </div>

                    <button
                      className="outline-button"
                      onClick={() =>
                        setActiveMenu("Vehicle Fleet")
                      }
                    >
                      View Fleet →
                    </button>
                  </div>

                  <VehicleTable vehicles={vehicles} />
                </div>

                {/* PRIORITY ALERTS */}
                <div className="panel alert-panel">
                  <div className="panel-header">
                    <div>
                      <h3>Priority Alerts</h3>
                      <p>Vehicles requiring attention</p>
                    </div>
                  </div>

                  {vehicles
                    .filter((v) => v.status !== "Healthy")
                    .sort((a, b) => a.health - b.health)
                    .map((v) => (
                      <div
                        className="alert-item"
                        key={v.id}
                      >
                        <div
                          className={`alert-symbol ${v.status.toLowerCase()}`}
                        >
                          {v.status === "Critical" ? "!" : "△"}
                        </div>

                        <div className="alert-info">
                          <strong>
                            {v.id} · {v.model}
                          </strong>

                          <span>
                            {v.location} · Health {v.health}%
                          </span>

                          <span className="alert-description">
                            {v.status === "Critical"
                              ? "Critical health indicator"
                              : "Elevated sensor readings"}
                          </span>
                        </div>

                        <span
                          className={`badge ${v.status.toLowerCase()}`}
                        >
                          {v.status}
                        </span>
                      </div>
                    ))}

                  <div className="alert-footer">
                    Prototype alerts based on simulated data.
                  </div>
                </div>
              </section>

              {/* RULE-BASED EARLY WARNING */}
              <section className="panel diagnostic-panel">
                <div className="panel-header">
                  <div>
                    <h2>AI Early Warning Detection</h2>
                    <p>Sensor-based anomaly indicators</p>
                  </div>

                  <span className="live-badge">LIVE</span>
                </div>

                {diagnostics.length === 0 ? (
                  <div className="empty-diagnostics">
                    <p>No warning conditions detected.</p>
                  </div>
                ) : (
                  diagnostics.map((vehicle) => (
                    <div
                      className="diagnostic-card"
                      key={vehicle.vehicle_id}
                    >
                      <div className="diagnostic-top">
                        <div>
                          <h3>{vehicle.model}</h3>
                          <span>
                            {vehicle.vehicle_id} · {vehicle.location}
                          </span>
                        </div>

                        <span className="warning-count">
                          {vehicle.warning_count} Warning(s)
                        </span>
                      </div>

                      <div className="warning-list">
                        {vehicle.warnings.map(
                          (warning, index) => (
                            <div
                              className="warning-item"
                              key={index}
                            >
                              <div className="warning-item-top">
                                <strong>{warning.type}</strong>

                                <span
                                  className={`severity ${warning.severity.toLowerCase()}`}
                                >
                                  {warning.severity}
                                </span>
                              </div>

                              <p>{warning.evidence}</p>
                            </div>
                          )
                        )}
                      </div>
                    </div>
                  ))
                )}

                <div className="alert-footer">
                  Early warnings are based on simulated telemetry
                  and prototype thresholds. They are not confirmed faults.
                </div>
              </section>

              {/* ML ANOMALY DETECTION */}
              <section className="panel diagnostic-panel">
                <div className="panel-header">
                  <div>
                    <h2>ML Anomaly Detection</h2>
                    <p>
                      Isolation Forest sensor pattern analysis
                    </p>
                  </div>

                  <span className="live-badge">
                    ML LIVE
                  </span>
                </div>

                {mlResults.length === 0 ? (
                  <div className="empty-diagnostics">
                    <p>No ML results available.</p>
                  </div>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>VEHICLE</th>
                          <th>TEMPERATURE</th>
                          <th>VIBRATION</th>
                          <th>RPM</th>
                          <th>VOLTAGE</th>
                          <th>ML CLASSIFICATION</th>
                          <th>ANOMALY SCORE</th>
                        </tr>
                      </thead>

                      <tbody>
                        {mlResults.map((vehicle) => (
                          <tr key={vehicle.vehicle_id}>
                            <td>
                              <div className="vehicle-name">
                                {vehicle.model}
                              </div>

                              <div className="vehicle-id">
                                {vehicle.vehicle_id}
                              </div>
                            </td>

                            <td>{vehicle.temp}°C</td>
                            <td>{vehicle.vibration} mm/s</td>
                            <td>{vehicle.rpm}</td>
                            <td>{vehicle.voltage} V</td>

                            <td>
                              <span
                                className={`badge ${
                                  vehicle.ml_status === "Anomaly"
                                    ? "critical"
                                    : "healthy"
                                }`}
                              >
                                {vehicle.ml_status}
                              </span>
                            </td>

                            <td>{vehicle.anomaly_score}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                <div className="alert-footer">
                  Isolation Forest classifications are experimental
                  and based on synthetic baseline telemetry.
                  An anomaly is not a confirmed mechanical fault.
                </div>
              </section>

              {/* DEVELOPMENT BANNER */}
              <section className="bottom-banner">
                <div className="banner-icon">✳</div>

                <div>
                  <h3>
                    Agentic Intelligence — Active Development
                  </h3>

                  <p>
                    AutoGuard is progressively integrating autonomous
                    diagnosis, workflow coordination and service
                    planning capabilities.
                  </p>
                </div>

                <span className="banner-status">
                  PROTOTYPE
                </span>
              </section>
            </>
          )
        ) : activeMenu === "AI Diagnosis" ? (
          /* ================= AI DIAGNOSIS ================= */
          loading ? (
            <LoadingPanel title="Loading Diagnosis Agent..." />
          ) : error ? (
            <ErrorPanel error={error} />
          ) : (
            <section className="diagnosis-page">
              <section className="welcome">
                <div>
                  <h2>AI Diagnostic Intelligence</h2>
                  <p>
                    Evidence-based vehicle assessment using
                    simulated telemetry, rules and ML anomaly detection.
                  </p>
                </div>

                <div className="welcome-tag">
                  ◈ DIAGNOSIS AGENT
                </div>
              </section>

              <section className="metrics">
                <Metric
                  title="Vehicles Analyzed"
                  value={agentDiagnosis.length}
                  icon="▣"
                  note="Diagnostic assessments"
                  color="blue"
                />

                <Metric
                  title="High Risk"
                  value={highRisk}
                  icon="!"
                  note="Priority assessment"
                  color="red"
                />

                <Metric
                  title="Medium Risk"
                  value={mediumRisk}
                  icon="△"
                  note="Review indicators"
                  color="orange"
                />

                <Metric
                  title="Low Risk"
                  value={lowRisk}
                  icon="✓"
                  note="Limited indicators"
                  color="green"
                />
              </section>

              {agentDiagnosis.length === 0 ? (
                <section className="panel">
                  <p>No diagnostic assessments available.</p>
                </section>
              ) : (
                <section className="diagnosis-grid">
                  {agentDiagnosis.map((vehicle) => (
                    <div
                      className="panel diagnosis-card"
                      key={vehicle.vehicle_id}
                    >
                      <div className="panel-header">
                        <div>
                          <h3>{vehicle.model}</h3>
                          <p>
                            {vehicle.vehicle_id} · {vehicle.location}
                          </p>
                        </div>

                        <span
                          className={`badge ${vehicle.risk_level.toLowerCase()}`}
                        >
                          {vehicle.risk_level} Risk
                        </span>
                      </div>

                      <div className="diagnosis-health">
                        <div>
                          <span>Vehicle Health</span>
                          <strong>{vehicle.health}%</strong>
                        </div>

                        <div className="health-bar">
                          <div
                            className={`health-fill ${
                              vehicle.health < 40
                                ? "low"
                                : vehicle.health < 75
                                ? "mid"
                                : ""
                            }`}
                            style={{
                              width: `${vehicle.health}%`,
                            }}
                          />
                        </div>
                      </div>

                      <div className="diagnosis-ml">
                        <span>ML Classification</span>

                        <span
                          className={`badge ${
                            vehicle.ml_status === "Anomaly"
                              ? "critical"
                              : "healthy"
                          }`}
                        >
                          {vehicle.ml_status}
                        </span>
                      </div>

                      <div className="diagnosis-ml">
                        <span>Anomaly Score</span>
                        <strong>
                          {vehicle.anomaly_score ?? "N/A"}
                        </strong>
                      </div>

                      <div className="diagnosis-section">
                        <h4>Assessment</h4>
                        <p>
                          {vehicle.diagnostic_summary}
                        </p>
                      </div>

                      <div className="diagnosis-section">
                        <h4>Detected Evidence</h4>

                        {vehicle.evidence?.length === 0 ? (
                          <p className="diagnosis-muted">
                            No significant indicators detected.
                          </p>
                        ) : (
                          <ul className="diagnosis-list">
                            {(vehicle.evidence || []).map(
                              (item, index) => (
                                <li key={index}>{item}</li>
                              )
                            )}
                          </ul>
                        )}
                      </div>

                      <div className="diagnosis-section">
                        <h4>Suggested Inspection</h4>

                        <ul className="recommendation-list">
                          {(vehicle.recommendations || []).map(
                            (item, index) => (
                              <li key={index}>{item}</li>
                            )
                          )}
                        </ul>
                      </div>

                      <div className="diagnosis-footer">
                        {vehicle.rule_warning_count} rule warning(s)
                        · Prototype assessment
                      </div>
                    </div>
                  ))}
                </section>
              )}

              <div className="alert-footer">
                Diagnostic assessments are based on simulated
                sensor data and experimental ML baselines.
                They are not confirmed mechanical diagnoses.
              </div>
            </section>
          )
        ) : activeMenu === "Agent Command" ? (
          /* ================= AGENT COMMAND ================= */
          loading ? (
            <LoadingPanel title="Initializing Master Orchestrator..." />
          ) : error ? (
            <ErrorPanel error={error} />
          ) : (
            <section className="diagnosis-page">
              <section className="welcome">
                <div>
                  <h2>Agent Command Center</h2>
                  <p>
                    Master Orchestrator coordinating fleet
                    diagnosis, risk evaluation and workflow routing.
                  </p>
                </div>

                <div className="welcome-tag">
                  ✳ MASTER ORCHESTRATOR
                </div>
              </section>

              <section className="metrics">
                <Metric
                  title="Vehicles Processed"
                  value={orchestratorResults.length}
                  icon="▣"
                  note="Orchestrator analysis"
                  color="blue"
                />

                <Metric
                  title="Urgent Priority"
                  value={urgentCount}
                  icon="!"
                  note="Priority service review"
                  color="red"
                />

                <Metric
                  title="Maintenance Review"
                  value={maintenanceCount}
                  icon="△"
                  note="Customer engagement"
                  color="orange"
                />

                <Metric
                  title="Monitoring"
                  value={monitoringCount + routineCount}
                  icon="◉"
                  note="Continuous monitoring"
                  color="green"
                />
              </section>

              {/* PRIORITY DISTRIBUTION */}
              <section className="panel">
                <div className="panel-header">
                  <div>
                    <h2>Workflow Priority Distribution</h2>
                    <p>
                      Current routing distribution across the fleet
                    </p>
                  </div>

                  <span className="live-badge">
                    ORCHESTRATOR LIVE
                  </span>
                </div>

                <div className="metrics">
                  <Metric
                    title="Urgent"
                    value={urgentCount}
                    icon="!"
                    note="Priority service review"
                    color="red"
                  />

                  <Metric
                    title="Medium"
                    value={maintenanceCount}
                    icon="△"
                    note="Maintenance review"
                    color="orange"
                  />

                  <Metric
                    title="Enhanced Monitoring"
                    value={monitoringCount}
                    icon="◉"
                    note="Anomaly observation"
                    color="blue"
                  />

                  <Metric
                    title="Routine"
                    value={routineCount}
                    icon="✓"
                    note="Normal monitoring"
                    color="green"
                  />
                </div>
              </section>

              {/* PIPELINE */}
              <section className="panel">
                <div className="panel-header">
                  <div>
                    <h2>Agent Coordination Pipeline</h2>
                    <p>
                      Decision and routing flow managed by the Master Agent
                    </p>
                  </div>
                </div>

                <WorkflowSteps
                  steps={[
                    "Telemetry Data",
                    "Data Analysis Agent",
                    "Diagnosis Agent",
                    "Master Orchestrator",
                    "Workflow Routing",
                  ]}
                />
              </section>

              {/* ROUTING RESULTS */}
              <section className="panel">
                <div className="panel-header">
                  <div>
                    <h2>Orchestrator Decisions</h2>
                    <p>
                      Vehicle-specific risk evaluation and agent routing
                    </p>
                  </div>
                </div>

                {orchestratorResults.length === 0 ? (
                  <div className="empty-diagnostics">
                    <p>No orchestrator results available.</p>
                  </div>
                ) : (
                  orchestratorResults.map((vehicle) => (
                    <div
                      className="vehicle-card"
                      key={vehicle.vehicle_id}
                    >
                      <div className="vehicle-card-header">
                        <div>
                          <h3>{vehicle.vehicle_model}</h3>
                          <p>{vehicle.vehicle_id}</p>
                        </div>

                        <span
                          className={`status-badge ${vehicle.priority.toLowerCase()}`}
                        >
                          {vehicle.priority}
                        </span>
                      </div>

                      <div className="diagnosis-grid">
                        <div>
                          <strong>Risk Level</strong>
                          <p>{vehicle.risk_level}</p>
                        </div>

                        <div>
                          <strong>Priority</strong>
                          <p>{vehicle.priority}</p>
                        </div>

                        <div>
                          <strong>Selected Action</strong>
                          <p>{vehicle.action}</p>
                        </div>

                        <div>
                          <strong>Next Agent</strong>
                          <p>{vehicle.next_agent}</p>
                        </div>
                      </div>

                      <div className="diagnosis-ml">
                        <span>ML Classification</span>

                        <span
                          className={`badge ${
                            vehicle.ml_status === "Anomaly"
                              ? "critical"
                              : "healthy"
                          }`}
                        >
                          {vehicle.ml_status}
                        </span>
                      </div>

                      <div className="diagnosis-section">
                        <h4>Orchestrator Decision</h4>
                        <p>{vehicle.reason}</p>
                      </div>

                      <div className="diagnosis-section">
                        <h4>Evidence</h4>

                        {vehicle.evidence?.length === 0 ? (
                          <p className="diagnosis-muted">
                            No significant indicators recorded.
                          </p>
                        ) : (
                          <ul className="diagnosis-list">
                            {(vehicle.evidence || []).map(
                              (item, index) => (
                                <li key={index}>{item}</li>
                              )
                            )}
                          </ul>
                        )}
                      </div>

                      <div className="workflow-trace">
                        <h4>Agent Workflow Trace</h4>

                        {(vehicle.workflow || []).map(
                          (step, index) => (
                            <div
                              className="workflow-step"
                              key={index}
                            >
                              <span className="workflow-number">
                                {index + 1}
                              </span>

                              <span>{step}</span>
                            </div>
                          )
                        )}
                      </div>

                      <div className="diagnosis-footer">
                        Orchestrator Status:{" "}
                        {vehicle.orchestrator_status}
                      </div>
                    </div>
                  ))
                )}
              </section>

              <div className="alert-footer">
                Orchestrator routing is based on prototype
                diagnostic assessments and simulated telemetry.
                These decisions are recommendations, not actual
                service bookings or confirmed fault diagnoses.
              </div>
            </section>
          )
        ) : activeMenu === "Service Scheduling" ? (
          /* ================= SERVICE SCHEDULING ================= */
          loading ? (
            <LoadingPanel title="Loading Service Scheduling Agent..." />
          ) : error ? (
            <ErrorPanel error={error} />
          ) : (
            <section className="diagnosis-page">
              {/* HEADER */}
              <section className="welcome">
                <div>
                  <h2>Autonomous Service Scheduling</h2>
                  <p>
                    Maintenance planning and appointment proposals
                    generated from the fleet's diagnostic and
                    orchestrator decisions.
                  </p>
                </div>

                <div className="welcome-tag">
                  ◈ SERVICE SCHEDULING AGENT
                </div>
              </section>

              {/* METRICS */}
              <section className="metrics">
                <Metric
                  title="Proposed Appointments"
                  value={serviceSchedules.length}
                  icon="▤"
                  note="Service proposals"
                  color="blue"
                />

                <Metric
                  title="Urgent"
                  value={scheduleUrgent}
                  icon="!"
                  note="Priority service"
                  color="red"
                />

                <Metric
                  title="Medium Priority"
                  value={scheduleMedium}
                  icon="△"
                  note="Maintenance review"
                  color="orange"
                />

                <Metric
                  title="Centers Proposed"
                  value={
                    new Set(
                      serviceSchedules
                        .map((s) => s.service_center_id)
                        .filter(Boolean)
                    ).size
                  }
                  icon="▣"
                  note="Assigned centers"
                  color="green"
                />
              </section>

              {/* SCHEDULING PIPELINE */}
              {/* SERVICE CENTER CAPACITY */}
<section className="panel">
  <div className="panel-header">
    <div>
      <h2>Service Center Utilization</h2>
      <p>
        Capacity allocation based on current proposed appointments
      </p>
    </div>

    <span className="live-badge">
      CAPACITY MONITOR
    </span>
  </div>

  {centerUtilization.length === 0 ? (
    <div className="empty-diagnostics">
      <p>No service centers available.</p>
    </div>
  ) : (
    <div className="service-center-grid">
      {centerUtilization.map((center) => (
        <div
          className="panel diagnosis-card"
          key={center.id}
        >
          <div className="vehicle-card-header">
            <div>
              <h3>{center.name}</h3>
              <p>{center.location}</p>
            </div>

            <span className="status-badge medium">
              {center.utilization}% Utilized
            </span>
          </div>

          <div className="service-center-stats">
            <div>
              <strong>Center ID</strong>
              <p>{center.id}</p>
            </div>

            <div>
              <strong>Capacity / Slot</strong>
              <p>{center.capacity_per_slot} vehicles</p>
            </div>

            <div>
              <strong>Allocated</strong>
              <p>{center.allocated} proposals</p>
            </div>

            <div>
              <strong>Occupied Slots</strong>
              <p>{center.occupiedSlots}</p>
            </div>

            <div>
              <strong>Tracked Capacity</strong>
              <p>{center.totalCapacity}</p>
            </div>
          </div>

          <div className="diagnosis-health">
            <div>
              <span>Proposal Utilization</span>
              <strong>{center.utilization}%</strong>
            </div>

            <div className="health-bar">
              <div
                className={`health-fill ${
                  center.utilization >= 80
                    ? "low"
                    : center.utilization >= 50
                    ? "mid"
                    : ""
                }`}
                style={{
                  width: `${center.utilization}%`,
                }}
              />
            </div>
          </div>

          <div className="diagnosis-section">
            <h4>Capacity Status</h4>

            <p>
              {center.allocated === 0
                ? "No appointment proposals allocated to this center."
                : `${center.allocated} proposed appointment(s) across ${center.occupiedSlots} occupied slot(s).`}
            </p>
          </div>
        </div>
      ))}
    </div>
  )}

  <div className="alert-footer">
    Utilization reflects current simulated proposals.
    It is not real service-center occupancy.
  </div>
</section>
              <section className="panel">
                <div className="panel-header">
                  <div>
                    <h2>Scheduling Workflow</h2>
                    <p>
                      Service planning based on the agent
                      coordination pipeline
                    </p>
                  </div>
                </div>

                <WorkflowSteps
                  steps={[
                    "Telemetry",
                    "Diagnosis Agent",
                    "Master Orchestrator",
                    "Service Scheduling Agent",
                    "Appointment Proposal",
                  ]}
                />
              </section>

              {/* APPOINTMENTS */}
              <section className="panel">
                <div className="panel-header">
                  <div>
                    <h2>Service Proposals</h2>
                    <p>
                      Vehicles routed for maintenance planning
                    </p>
                  </div>

                  <span className="live-badge">
                    SCHEDULING LIVE
                  </span>
                </div>

                {serviceSchedules.length === 0 ? (
                  <div className="empty-diagnostics">
                    <p>
                      No vehicles currently require a service
                      proposal based on the prototype routing rules.
                    </p>
                  </div>
                ) : (
                  <section className="diagnosis-grid">
                    {serviceSchedules.map((schedule, index) => (
                      <div
                        className="panel diagnosis-card"
                        key={schedule.vehicle_id || index}
                      >
                        {/* CARD HEADER */}
                        <div className="vehicle-card-header">
                          <div>
                            <h3>{schedule.vehicle_model}</h3>
                            <p>{schedule.vehicle_id}</p>
                          </div>

                          <span
                            className={`status-badge ${schedule.priority.toLowerCase()}`}
                          >
                            {schedule.priority}
                          </span>
                        </div>

                        {/* DETAILS */}
                        <div className="diagnosis-grid">
                          <div>
                            <strong>Service Type</strong>
                            <p>{schedule.service_type}</p>
                          </div>

                          <div>
                            <strong>Booking Status</strong>
                            <p>{schedule.booking_status}</p>
                          </div>

                          <div>
                            <strong>Service Center</strong>
                            <p>
                              {schedule.service_center ||
                                "Not Assigned"}
                            </p>
                          </div>

                          <div>
                            <strong>Center ID</strong>
                            <p>
                              {schedule.service_center_id ||
                                "Not Assigned"}
                            </p>
                          </div>

                          <div>
                            <strong>Location</strong>
                            <p>
                              {schedule.service_location ||
                                "Not Assigned"}
                            </p>
                          </div>

                          <div>
                            <strong>Proposed Slot</strong>
                            <p>
                              {schedule.proposed_slot ||
                                "Not Proposed"}
                            </p>
                          </div>
                        </div>

                        {/* REASON */}
                        <div className="diagnosis-section">
                          <h4>Scheduling Agent Reason</h4>
                          <p>{schedule.reason}</p>
                        </div>

                        {/* WORKFLOW */}
                        <div className="workflow-trace">
                          <h4>Scheduling Workflow</h4>

                          {[
                            "Diagnostic assessment reviewed",
                            "Maintenance priority evaluated",
                            "Service type selected",
                            "Appointment proposal generated",
                          ].map((step, stepIndex) => (
                            <div
                              className="workflow-step"
                              key={stepIndex}
                            >
                              <span className="workflow-number">
                                {stepIndex + 1}
                              </span>

                              <span>{step}</span>
                            </div>
                          ))}
                        </div>

                        <div className="diagnosis-footer">
                          Agent:{" "}
                          {schedule.agent ||
                            "Service Scheduling Agent"}
                        </div>
                      </div>
                    ))}
                  </section>
                )}
              </section>

              {/* DISCLAIMER */}
              <div className="alert-footer">
                These are simulated service appointment proposals.
                They are not confirmed bookings. Center availability,
                customer consent and booking confirmation are not
                yet implemented.
              </div>
            </section>
          )
        ) : activeMenu === "Customer Engagement" ? (
  /* ================= CUSTOMER ENGAGEMENT ================= */
  loading ? (
    <LoadingPanel title="Loading Customer Engagement Agent..." />
  ) : error ? (
    <ErrorPanel error={error} />
  ) : (
    <section className="diagnosis-page">

      {/* HEADER */}
      <section className="welcome">
        <div>
          <h2>Customer Engagement Center</h2>
          <p>
            Personalized maintenance notifications generated
            from vehicle diagnosis and service proposals.
          </p>
        </div>

        <div className="welcome-tag">
          ✉ CUSTOMER ENGAGEMENT AGENT
        </div>
      </section>

      {/* METRICS */}
      <section className="metrics">
        <Metric
          title="Messages Generated"
          value={customerMessages.length}
          icon="✉"
          note="Notification drafts"
          color="blue"
        />

        <Metric
          title="Urgent"
          value={
            customerMessages.filter(
              (m) => m.urgency === "Urgent"
            ).length
          }
          icon="!"
          note="Priority communication"
          color="red"
        />

        <Metric
          title="Medium Priority"
          value={
            customerMessages.filter(
              (m) => m.urgency === "Medium"
            ).length
          }
          icon="△"
          note="Maintenance review"
          color="orange"
        />

        <Metric
          title="Monitoring"
          value={
            customerMessages.filter(
              (m) => m.urgency === "Monitoring"
            ).length
          }
          icon="◉"
          note="Informational alerts"
          color="green"
        />
      </section>

      {/* PIPELINE */}
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Customer Communication Pipeline</h2>
            <p>
              Automated notification preparation workflow
            </p>
          </div>
        </div>

        <WorkflowSteps
          steps={[
            "Vehicle Telemetry",
            "Diagnosis Agent",
            "Master Orchestrator",
            "Service Scheduling Agent",
            "Customer Engagement Agent",
            "Notification Draft",
          ]}
        />
      </section>

      {/* MESSAGES */}
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Generated Customer Notifications</h2>
            <p>
              Maintenance communication drafts for
              vehicles requiring attention.
            </p>
          </div>

          <span className="live-badge">
            AGENT ACTIVE
          </span>
        </div>

        {customerMessages.length === 0 ? (
          <div className="empty-diagnostics">
            <p>
              No actionable customer notification drafts
              are currently generated.
            </p>
          </div>
        ) : (
          <section className="diagnosis-grid">

            {customerMessages.map((message) => (
              <div
                className="panel diagnosis-card"
                key={message.vehicle_id}
              >

                {/* MESSAGE HEADER */}
                <div className="vehicle-card-header">
                  <div>
                    <h3>{message.vehicle_model}</h3>
                    <p>{message.vehicle_id}</p>
                  </div>

                  <span
                    className={`status-badge ${
                      message.urgency.toLowerCase()
                    }`}
                  >
                    {message.urgency}
                  </span>
                </div>

                {/* MESSAGE DETAILS */}
                <div className="diagnosis-grid">

                  <div>
                    <strong>Agent</strong>
                    <p>{message.agent}</p>
                  </div>

                  <div>
                    <strong>Channel</strong>
                    <p>{message.channel}</p>
                  </div>

                  <div>
                    <strong>Delivery Status</strong>
                    <p>{message.delivery_status}</p>
                  </div>

                </div>

                {/* SUBJECT */}
                <div className="diagnosis-section">
                  <h4>Notification Subject</h4>
                  <p>{message.subject}</p>
                </div>

                {/* MESSAGE */}
                <div className="diagnosis-section">
                  <h4>Message Preview</h4>

                  <div className="message-preview">
                    {message.message}
                  </div>
                </div>

                {/* EVIDENCE */}
                <div className="diagnosis-section">
                  <h4>Supporting Indicators</h4>

                  {message.evidence?.length === 0 ? (
                    <p className="diagnosis-muted">
                      No evidence recorded.
                    </p>
                  ) : (
                    <ul className="diagnosis-list">
                      {(message.evidence || []).map(
                        (item, index) => (
                          <li key={index}>{item}</li>
                        )
                      )}
                    </ul>
                  )}
                </div>

                {/* SERVICE PROPOSAL */}
                {message.service_proposal && (
                  <div className="diagnosis-section">
                    <h4>Service Proposal</h4>

                    <div className="diagnosis-grid">

                      <div>
                        <strong>Service Center</strong>
                        <p>
                          {message.service_proposal.service_center ||
                            "Not Assigned"}
                        </p>
                      </div>

                      <div>
                        <strong>Proposed Slot</strong>
                        <p>
                          {message.service_proposal.proposed_slot ||
                            "Not Proposed"}
                        </p>
                      </div>

                      <div>
                        <strong>Service Type</strong>
                        <p>
                          {message.service_proposal.service_type ||
                            "General Inspection"}
                        </p>
                      </div>

                      <div>
                        <strong>Priority</strong>
                        <p>
                          {message.service_proposal.priority ||
                            message.urgency}
                        </p>
                      </div>

                    </div>
                  </div>
                )}

                {/* STATUS */}
                <div className="diagnosis-footer">
                  Status: {message.delivery_status}
                  {" · "}
                  Simulated communication
                </div>

              </div>
            ))}

          </section>
        )}
      </section>

      {/* DISCLAIMER */}
      <div className="alert-footer">
        Messages are generated automatically by the
        prototype Customer Engagement Agent.
        No real customer communication is sent.
      </div>

    </section>
  )
) : activeMenu === "Vehicle Fleet" ? (
          /* ================= VEHICLE FLEET ================= */
          loading ? (
            <LoadingPanel title="Loading Vehicle Fleet..." />
          ) : error ? (
            <ErrorPanel error={error} />
          ) : (
            <section className="diagnosis-page">
              <section className="welcome">
                <div>
                  <h2>Fleet Management</h2>
                  <p>
                    Live sensor readings and health status
                    of monitored vehicles.
                  </p>
                </div>
              </section>

              <section className="metrics">
                <Metric
                  title="Fleet Size"
                  value={vehicles.length}
                  icon="▣"
                  note="Vehicles monitored"
                  color="blue"
                />

                <Metric
                  title="Healthy"
                  value={healthy}
                  icon="✓"
                  note="Normal"
                  color="green"
                />

                <Metric
                  title="Warning"
                  value={warning}
                  icon="△"
                  note="Review"
                  color="orange"
                />

                <Metric
                  title="Critical"
                  value={critical}
                  icon="!"
                  note="Priority"
                  color="red"
                />
              </section>

              <section className="panel fleet-panel">
                <div className="panel-header">
                  <div>
                    <h2>Live Vehicle Telemetry</h2>
                    <p>Sensor and health monitoring</p>
                  </div>
                </div>

                <VehicleTable vehicles={vehicles} />
              </section>
            </section>
          )
        ) : activeMenu === "Vehicle Registration" ? (
          <VehicleRegistration
            onOpenMonitoring={() => setActiveMenu("Live Monitoring")}
            onOpenRequests={() => setActiveMenu("Service Requests")}
          />
        ) : activeMenu === "Service Requests" ? (
          <ServiceRequests />
        ) : activeMenu === "Email Notifications" ? (
          <section className="panel email-notifications-panel" style={{padding:24}}>
            <h2>Dual Email Service Notification</h2>
            <p>Send a separate service request email to the service centre and a customer-friendly notice to the vehicle owner. This uses the current simulated fleet and a proposed slot. It does not confirm a booking.</p>
            <form onSubmit={dispatchEmails} className="email-dispatch-form">
              <label>Vehicle<select required value={emailForm.vehicle_id} onChange={e=>setEmailForm({...emailForm,vehicle_id:e.target.value})}>
                <option value="">Select vehicle</option>{vehicles.map(v=><option key={v.id} value={v.id}>{v.id} · {v.model}</option>)}
              </select></label>
              <label>Vehicle owner email<input required type="email" value={emailForm.owner_email} onChange={e=>setEmailForm({...emailForm,owner_email:e.target.value})} placeholder="owner@example.com"/></label>
              <label>Service centre email<input required type="email" value={emailForm.service_center_email} onChange={e=>setEmailForm({...emailForm,service_center_email:e.target.value})} placeholder="service@example.com"/></label>
              <button type="submit" className="outline-button">Send Separate Emails</button>
            </form>
            {emailDispatchNotice && <div className="notice-box" role="status">{emailDispatchNotice}</div>}
            <p className="email-config-note">SMTP must be configured in the backend .env file. Without credentials, the system records “Not configured” and sends nothing.</p>
            <h3>Notification history</h3>
            {emailRecords.length ? <div className="table-wrap"><table><thead><tr><th>Vehicle</th><th>Recipient type</th><th>Email</th><th>Appointment</th><th>Status</th><th>Details</th><th>Time</th></tr></thead><tbody>{emailRecords.map(r=><tr key={r.id}><td>{r.vehicle_id}</td><td>{r.recipient_type}</td><td>{r.recipient_email}</td><td>{r.appointment_slot}</td><td>{r.status}</td><td>{r.detail}</td><td>{r.created_at}</td></tr>)}</tbody></table></div>:<div className="empty-state"><strong>No notification attempts yet</strong><p>Dispatch a service email pair to create history.</p></div>}
          </section>
        ) : activeMenu === "Repair & Feedback" ? (
          <section className="panel" style={{padding:24}}>
            <h2>Repair & Technician Feedback</h2><p>Submit repair outcomes to the persistent repair history.</p>
            <form onSubmit={submitRepair} style={{display:"grid",gap:12,maxWidth:760}}>
              <label>Vehicle<select required value={repairForm.vehicle_id} onChange={e=>setRepairForm({...repairForm,vehicle_id:e.target.value})}><option value="">Select vehicle</option>{vehicles.map(v=><option key={v.id} value={v.id}>{v.id} — {v.model}</option>)}</select></label>
              <label>Technician observation<textarea required value={repairForm.technician_observation} onChange={e=>setRepairForm({...repairForm,technician_observation:e.target.value})}/></label>
              <label>Components replaced (comma-separated)<input value={repairForm.replaced_components} onChange={e=>setRepairForm({...repairForm,replaced_components:e.target.value})}/></label>
              <label>Repair action<textarea required value={repairForm.repair_action} onChange={e=>setRepairForm({...repairForm,repair_action:e.target.value})}/></label>
              <label>Status<select value={repairForm.repair_status} onChange={e=>setRepairForm({...repairForm,repair_status:e.target.value})}><option>Completed</option><option>Pending</option><option>In Progress</option></select></label>
              <label>Outcome<select value={repairForm.repair_outcome} onChange={e=>setRepairForm({...repairForm,repair_outcome:e.target.value})}><option>Resolved</option><option>Partially Resolved</option><option>Unresolved</option><option>Follow-up Required</option></select></label>
              <label>Service centre<input value={repairForm.service_center} onChange={e=>setRepairForm({...repairForm,service_center:e.target.value})}/></label><label>Service type<input value={repairForm.service_type} onChange={e=>setRepairForm({...repairForm,service_type:e.target.value})}/></label>
              <button type="submit" className="outline-button">Save Repair Feedback</button>{formNotice&&<p>{formNotice}</p>}
            </form><hr/><h3>Saved repair history ({repairRecords.length})</h3>
            <div style={{overflowX:"auto"}}><table><thead><tr><th>Repair ID</th><th>Vehicle</th><th>Components</th><th>Action</th><th>Status</th><th>Outcome</th></tr></thead><tbody>{repairRecords.map(r=><tr key={r.repair_id}><td>{r.repair_id}</td><td>{r.vehicle_id}</td><td>{r.replaced_components}</td><td>{r.repair_action}</td><td>{r.repair_status}</td><td>{r.repair_outcome}</td></tr>)}</tbody></table></div>
          </section>
        ) : activeMenu === "Manufacturing Intelligence" ? (
          <section className="panel" style={{padding:24}}><h2>Manufacturing Quality Intelligence</h2><p>Observed trends from submitted repair feedback only.</p>{manufacturingInsights? <><p>Records analyzed: {manufacturingInsights.repair_records_analyzed} · Completed: {manufacturingInsights.completed_repairs}</p><h3>Replacement component patterns</h3><ul>{manufacturingInsights.component_replacement_patterns?.map(x=><li key={x.component}>{x.component}: {x.count}</li>)}</ul><h3>Repair outcomes</h3><ul>{Object.entries(manufacturingInsights.repair_outcomes||{}).map(([k,v])=><li key={k}>{k}: {v}</li>)}</ul><h3>Repeat-repair vehicles</h3><ul>{manufacturingInsights.repeat_repair_vehicles?.map(x=><li key={x.vehicle_id}>{x.vehicle_id}: {x.repair_count} records</li>)}</ul><p>{manufacturingInsights.note}</p></>:<p>No repair records yet.</p>}</section>
        ) : activeMenu === "Trust & Security" ? (
          <section className="panel" style={{padding:24}}><h2>Trust & Security — Prototype Audit Trail</h2><p>Recent recorded application events; this is not full UEBA or cybersecurity monitoring.</p><div className="audit-list">{auditEvents.length ? auditEvents.map(e=><article className="audit-event" key={e.id}><strong>{e.event}</strong><time>{e.created_at}</time><p>{e.detail}</p></article>) : <div className="empty-state"><strong>No audit events recorded yet</strong><p>Events will appear here as repair and CAPA operations are recorded.</p></div>}</div></section>
        ) : activeMenu === "CAPA Verification" ? (
          <section className="panel" style={{padding:24}}><h2>RCA / CAPA Records</h2><form onSubmit={submitCapa} style={{display:"grid",gap:10,maxWidth:760}}><label>Component<input required value={capaForm.component} onChange={e=>setCapaForm({...capaForm,component:e.target.value})}/></label><label>Issue pattern<input required value={capaForm.issue_pattern} onChange={e=>setCapaForm({...capaForm,issue_pattern:e.target.value})}/></label><label>Root cause<textarea value={capaForm.root_cause} onChange={e=>setCapaForm({...capaForm,root_cause:e.target.value})}/></label><label>Corrective action<textarea required value={capaForm.corrective_action} onChange={e=>setCapaForm({...capaForm,corrective_action:e.target.value})}/></label><label>Preventive action<textarea required value={capaForm.preventive_action} onChange={e=>setCapaForm({...capaForm,preventive_action:e.target.value})}/></label><button className="outline-button" type="submit">Create CAPA</button>{formNotice&&<p>{formNotice}</p>}</form><h3>CAPA tracking</h3>{capaRecords.map(c=><article key={c.capa_id} style={{padding:12,border:"1px solid #334155",margin:8,borderRadius:8}}><strong>{c.capa_id} — {c.component}</strong><p>{c.issue_pattern}</p><p>Root cause: {c.root_cause||"Not yet established"}</p><p>Corrective: {c.corrective_action}</p><p>Preventive: {c.preventive_action}</p><p>Status: {c.status} · {c.verification_note}</p>{c.status!=="Verified"&&<div style={{display:"flex",gap:8}}><button className="outline-button" onClick={()=>updateCapaStatus(c.capa_id,"In Progress")}>Mark In Progress</button><button className="outline-button" onClick={()=>updateCapaStatus(c.capa_id,"Verified")}>Mark Verified</button><button className="outline-button" onClick={()=>updateCapaStatus(c.capa_id,"Rejected")}>Reject</button></div>}</article>)}</section>
        ) : (
          /* ================= OTHER MODULES ================= */
          <section className="placeholder-panel">
            <div className="placeholder-icon">✳</div>
            <h2>{activeMenu}</h2>

            <p>
              This module is part of the AutoGuard architecture.
              We will implement its functionality in upcoming
              development phases.
            </p>

            <button
              className="outline-button"
              onClick={() => setActiveMenu("Live Monitoring")}
            >
              ← Back to Live Monitoring
            </button>
          </section>
        )}
      </main>
    </div>
  );
}

// ================= VEHICLE TABLE =================

function VehicleTable({ vehicles }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>VEHICLE</th>
            <th>LOCATION</th>
            <th>TEMP.</th>
            <th>VIBRATION</th>
            <th>RPM</th>
            <th>VOLTAGE</th>
            <th>HEALTH</th>
            <th>STATUS</th>
          </tr>
        </thead>

        <tbody>
          {vehicles.map((v) => (
            <tr key={v.id}>
              <td>
                <div className="vehicle-name">{v.model}</div>
                <div className="vehicle-id">
                  {v.id}
                  {v.registration_number ? ` · ${v.registration_number}` : ""}
                </div>
              </td>

              <td>{v.location}</td>
              <td>{v.temp.toFixed(1)}°C</td>
              <td>{v.vibration.toFixed(2)} mm/s</td>
              <td>{v.rpm}</td>
              <td>{v.voltage.toFixed(2)} V</td>

              <td>
                <div className="health-cell">
                  <div className="health-bar">
                    <div
                      className={`health-fill ${
                        v.health < 40
                          ? "low"
                          : v.health < 75
                          ? "mid"
                          : ""
                      }`}
                      style={{
                        width: `${v.health}%`,
                      }}
                    />
                  </div>

                  <span>{v.health}%</span>
                </div>
              </td>

              <td>
                <span
                  className={`badge ${v.status.toLowerCase()}`}
                >
                  {v.status}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ================= WORKFLOW =================

function WorkflowSteps({ steps }) {
  return (
    <div className="workflow-trace">
      {steps.map((step, index) => (
        <div className="workflow-step" key={index}>
          <span className="workflow-number">
            {index + 1}
          </span>

          <span>{step}</span>
        </div>
      ))}
    </div>
  );
}

// ================= LOADING =================

function LoadingPanel({ title }) {
  return (
    <section className="placeholder-panel">
      <h2>{title}</h2>
      <p>Retrieving data from AutoGuard backend.</p>
    </section>
  );
}

// ================= ERROR =================

function ErrorPanel({ error }) {
  return (
    <section className="placeholder-panel">
      <h2>Backend Connection Failed</h2>
      <p>{error}</p>

      <button
        className="outline-button"
        onClick={() => window.location.reload()}
      >
        Retry Connection
      </button>
    </section>
  );
}

// ================= METRIC CARD =================

function Metric({ title, value, icon, note, color }) {
  return (
    <div className="metric-card">
      <div className="metric-top">
        <span>{title}</span>

        <div className={`metric-icon ${color}`}>
          {icon}
        </div>
      </div>

      <div className="metric-value">{value}</div>
      <div className="metric-note">{note}</div>
    </div>
  );
}

export default App;