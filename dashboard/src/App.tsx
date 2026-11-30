import type { IncidentStatus, Role, SourceType } from './contracts/types';

const DEFAULT_ROLE: Role = 'COMMANDER';
const SUPPORTED_SOURCES: readonly SourceType[] = ['USB', 'PHONE', 'RTSP', 'SIMULATED'];
const INCIDENT_STATES: readonly IncidentStatus[] = [
  'Created',
  'Notified',
  'Acknowledged',
  'Assigned',
  'Resolved',
];

export function App() {
  return (
    <main>
      <h1>Aegis Crowd Safety — Command Dashboard</h1>
      <p>Phase 1 scaffold initialized (Role: {DEFAULT_ROLE}).</p>
      <p>Supported sources: {SUPPORTED_SOURCES.join(', ')}</p>
      <p>Incident lifecycle: {INCIDENT_STATES.join(' → ')}</p>
    </main>
  );
}

export default App;
